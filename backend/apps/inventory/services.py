from decimal import Decimal

from django.db import transaction

from apps.catalog.models import Item
from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.warehouses.models import Warehouse


def _validate_quantity(*, quantity: Decimal) -> None:
    if quantity <= 0:
        raise ValueError("Количество должно быть больше нуля.")


def _get_or_create_balance(*, warehouse: Warehouse, item: Item) -> StockBalance:
    balance, _ = StockBalance.objects.select_for_update().get_or_create(
        warehouse=warehouse,
        item=item,
        defaults={
            "quantity_on_hand": Decimal("0.000"),
            "quantity_reserved": Decimal("0.000"),
        },
    )
    return balance


@transaction.atomic
def receive_stock(
    *,
    warehouse: Warehouse,
    item: Item,
    quantity: Decimal,
    comment: str = "",
    user=None,
    production_order=None,
    production_order_line=None,
    purchase_request_line=None,
) -> StockBalance:
    _validate_quantity(quantity=quantity)
    balance = _get_or_create_balance(warehouse=warehouse, item=item)
    quantity_before = balance.quantity_on_hand
    balance.quantity_on_hand += quantity
    balance.save(update_fields=["quantity_on_hand", "updated_at"])

    InventoryMovement.objects.create(
        warehouse=warehouse,
        item=item,
        movement_type=InventoryMovement.MovementType.RECEIPT,
        quantity=quantity,
        quantity_before=quantity_before,
        quantity_after=balance.quantity_on_hand,
        comment=comment or "",
        created_by=user,
        production_order=production_order,
        production_order_line=production_order_line,
        purchase_request_line=purchase_request_line,
    )

    return balance


@transaction.atomic
def adjust_stock(*, balance: StockBalance, actual_quantity: Decimal, comment: str, user=None) -> StockBalance:
    if actual_quantity < 0:
        raise ValueError("Фактическое количество должно быть больше или равно нулю.")
    if not comment or not comment.strip():
        raise ValueError("Комментарий обязателен.")

    locked_balance = StockBalance.objects.select_for_update().get(pk=balance.pk)
    quantity_before = locked_balance.quantity_on_hand
    delta = actual_quantity - quantity_before
    locked_balance.quantity_on_hand = actual_quantity
    locked_balance.save(update_fields=["quantity_on_hand", "updated_at"])

    InventoryMovement.objects.create(
        warehouse=locked_balance.warehouse,
        item=locked_balance.item,
        movement_type=InventoryMovement.MovementType.ADJUSTMENT,
        quantity=delta,
        quantity_before=quantity_before,
        quantity_after=locked_balance.quantity_on_hand,
        comment=comment.strip(),
        created_by=user,
    )
    return locked_balance


@transaction.atomic
def reserve_stock(
    *,
    warehouse: Warehouse,
    item: Item,
    quantity: Decimal,
    production_order=None,
    production_order_line=None,
    reservation_type=StockReservation.ReservationType.MATERIAL,
) -> StockReservation:
    _validate_quantity(quantity=quantity)
    balance = _get_or_create_balance(warehouse=warehouse, item=item)
    balance.quantity_reserved += quantity
    balance.save(update_fields=["quantity_reserved", "updated_at"])

    reservation = StockReservation.objects.create(
        warehouse=warehouse,
        item=item,
        quantity=quantity,
        production_order=production_order,
        production_order_line=production_order_line,
        reservation_type=reservation_type,
    )
    InventoryMovement.objects.create(
        warehouse=warehouse,
        item=item,
        movement_type=InventoryMovement.MovementType.RESERVE,
        quantity=quantity,
        production_order=production_order,
        production_order_line=production_order_line,
    )

    return reservation


@transaction.atomic
def close_reservation(*, reservation: StockReservation) -> StockReservation:
    if reservation.is_closed:
        return reservation
    balance = _get_or_create_balance(warehouse=reservation.warehouse, item=reservation.item)
    balance.quantity_reserved -= min(balance.quantity_reserved, reservation.quantity)
    balance.save(update_fields=["quantity_reserved", "updated_at"])
    InventoryMovement.objects.create(
        warehouse=reservation.warehouse,
        item=reservation.item,
        movement_type=InventoryMovement.MovementType.CANCEL_RESERVE,
        quantity=reservation.quantity,
        production_order=reservation.production_order,
        production_order_line=reservation.production_order_line,
    )
    reservation.is_closed = True
    reservation.save(update_fields=["is_closed", "updated_at"])
    return reservation


@transaction.atomic
def ship_reserved_stock(*, reservation: StockReservation) -> StockReservation:
    if reservation.is_closed:
        return reservation
    balance = _get_or_create_balance(warehouse=reservation.warehouse, item=reservation.item)
    balance.quantity_on_hand -= reservation.quantity
    balance.quantity_reserved -= min(balance.quantity_reserved, reservation.quantity)
    balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
    InventoryMovement.objects.create(
        warehouse=reservation.warehouse,
        item=reservation.item,
        movement_type=InventoryMovement.MovementType.SHIPMENT,
        quantity=reservation.quantity,
        production_order=reservation.production_order,
        production_order_line=reservation.production_order_line,
    )
    reservation.is_closed = True
    reservation.save(update_fields=["is_closed", "updated_at"])
    return reservation


@transaction.atomic
def transfer_reserved_stock_to_warehouse(
    *,
    reservation: StockReservation,
    target_warehouse: Warehouse,
    comment: str = "",
) -> StockReservation:
    if reservation.is_closed:
        raise ValueError("Резерв уже закрыт.")
    if reservation.warehouse_id == target_warehouse.id:
        return reservation

    source_warehouse = reservation.warehouse
    source_balance = _get_or_create_balance(
        warehouse=source_warehouse,
        item=reservation.item,
    )
    target_balance = _get_or_create_balance(
        warehouse=target_warehouse,
        item=reservation.item,
    )
    if source_balance.quantity_reserved < reservation.quantity:
        raise ValueError("Зарезервированное количество меньше количества резерва.")
    if source_balance.quantity_on_hand < reservation.quantity:
        raise ValueError("Остаток на складе меньше количества резерва.")

    source_before = source_balance.quantity_on_hand
    target_before = target_balance.quantity_on_hand
    source_balance.quantity_on_hand -= reservation.quantity
    source_balance.quantity_reserved -= reservation.quantity
    target_balance.quantity_on_hand += reservation.quantity
    target_balance.quantity_reserved += reservation.quantity
    source_balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
    target_balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])

    InventoryMovement.objects.create(
        warehouse=source_warehouse,
        item=reservation.item,
        movement_type=InventoryMovement.MovementType.TRANSFER_OUT,
        quantity=reservation.quantity,
        quantity_before=source_before,
        quantity_after=source_balance.quantity_on_hand,
        comment=comment,
        production_order=reservation.production_order,
        production_order_line=reservation.production_order_line,
    )
    InventoryMovement.objects.create(
        warehouse=target_warehouse,
        item=reservation.item,
        movement_type=InventoryMovement.MovementType.TRANSFER_IN,
        quantity=reservation.quantity,
        quantity_before=target_before,
        quantity_after=target_balance.quantity_on_hand,
        comment=comment,
        production_order=reservation.production_order,
        production_order_line=reservation.production_order_line,
    )

    reservation.warehouse = target_warehouse
    reservation.save(update_fields=["warehouse", "updated_at"])
    return reservation
