from decimal import Decimal
import uuid

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.bom.models import Specification
from apps.catalog.models import Item
from apps.inventory.services import (
    close_reservation,
    reserve_stock,
    ship_reserved_stock,
)
from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.operations.models import RoutingStep
from apps.production.models import (
    ProductionOrder,
    ProductionOrderLine,
    ProductionShipment,
    ProductionShipmentLine,
)
from apps.tasks.models import ProductionTask
from apps.warehouses.models import Warehouse


def suggest_sub_production_quantity(*, item: Item, shortage_quantity: Decimal) -> Decimal:
    minimum = item.minimum_production_quantity or Decimal("0.000")
    base_quantity = max(shortage_quantity, minimum)
    return (base_quantity * Decimal("1.20")).quantize(Decimal("0.001"))


def generate_production_order_number(*, prefix: str = "MO") -> str:
    stamp = timezone.now().strftime("%Y%m%d%H%M%S%f")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"{prefix}-{stamp}-{suffix}"


SUB_PRODUCTION_ORDER_PREFIX = "\u041f\u041f-"


def generate_sub_production_order_number(*, source_order: ProductionOrder) -> str:
    prefix = f"{SUB_PRODUCTION_ORDER_PREFIX}{source_order.number}-"
    next_number = 1
    for number in ProductionOrder.objects.filter(
        number__startswith=prefix,
    ).values_list("number", flat=True):
        suffix = number.removeprefix(prefix)
        if suffix.isdecimal():
            next_number = max(next_number, int(suffix) + 1)
    return f"{prefix}{next_number:02d}"


def generate_shipment_number() -> str:
    stamp = timezone.now().strftime("%Y%m%d%H%M%S%f")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"SHP-{stamp}-{suffix}"


def _is_material_line(*, order_line: ProductionOrderLine) -> bool:
    return order_line.item.item_type == Item.ItemType.MATERIAL


def _requires_microelectronics_stock(*, order_line: ProductionOrderLine) -> bool:
    return (
        order_line.item.produced_in_microelectronics
        and order_line.order.production_area != ProductionOrder.ProductionArea.MICROELECTRONICS
    )


def _finished_goods_warehouse_for_line(*, order_line: ProductionOrderLine) -> Warehouse:
    if order_line.order.production_area == ProductionOrder.ProductionArea.MICROELECTRONICS:
        return _microelectronics_stock_warehouse_for_line(order_line=order_line)
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_ORDER:
        return _gp_warehouse()
    return order_line.warehouse


def _create_production_order_with_unique_number(
    *,
    number_generator=generate_production_order_number,
    **kwargs,
) -> ProductionOrder:
    for _ in range(5):
        number = number_generator()
        if ProductionOrder.objects.filter(number=number).exists():
            continue
        try:
            with transaction.atomic():
                return ProductionOrder.objects.create(number=number, **kwargs)
        except IntegrityError:
            continue
    raise ValueError("Не удалось сформировать уникальный номер производственного заказа.")


def _production_shortage_for_source_component(
    *,
    source_order: ProductionOrder,
    source_order_line: ProductionOrderLine,
    component: Item,
) -> Decimal:
    availability = analyze_order_availability(order=source_order)
    for line in availability["lines"]:
        if line["line_id"] != source_order_line.id:
            continue
        for requirement in line["required"]:
            if requirement["item_id"] == component.id:
                return requirement["production_shortage_quantity"]
        break
    raise ValueError("Component shortage was not found for the source line.")


def _validate_stock_production_shortage(
    *,
    source_order: ProductionOrder,
    source_order_line: ProductionOrderLine,
    component: Item,
    specification: Specification,
    shortage_quantity: Decimal,
    planned_quantity: Decimal,
) -> None:
    if source_order_line.order_id != source_order.id:
        raise ValueError("Source line must belong to the source order.")
    if component.item_type == Item.ItemType.MATERIAL:
        raise ValueError("Only manufacturable items can start stock production.")
    if specification.product_id != component.id:
        raise ValueError("Specification product must match the component.")
    if not source_order_line.specification.lines.filter(component=component).exists():
        raise ValueError("Component must appear in the source line BOM.")
    if shortage_quantity <= Decimal("0.000"):
        raise ValueError("Shortage quantity must be positive.")
    if planned_quantity <= Decimal("0.000"):
        raise ValueError("Planned quantity must be positive.")
    production_shortage = _production_shortage_for_source_component(
        source_order=source_order,
        source_order_line=source_order_line,
        component=component,
    )
    if production_shortage <= Decimal("0.000"):
        raise ValueError("Component has no remaining physical shortage for the source line.")
    if shortage_quantity > production_shortage:
        raise ValueError("Shortage quantity cannot exceed the current physical shortage.")


@transaction.atomic
def create_stock_production_from_shortage(
    *,
    source_order: ProductionOrder,
    source_order_line: ProductionOrderLine,
    component: Item,
    specification: Specification,
    warehouse: Warehouse,
    shortage_quantity: Decimal,
    planned_quantity: Decimal,
    author,
    notes: str = "",
) -> ProductionOrder:
    _validate_stock_production_shortage(
        source_order=source_order,
        source_order_line=source_order_line,
        component=component,
        specification=specification,
        shortage_quantity=shortage_quantity,
        planned_quantity=planned_quantity,
    )
    production_area = (
        ProductionOrder.ProductionArea.MICROELECTRONICS
        if component.produced_in_microelectronics
        else ProductionOrder.ProductionArea.GENERAL
    )
    order = _create_production_order_with_unique_number(
        number_generator=lambda: generate_sub_production_order_number(source_order=source_order),
        production_type=ProductionOrder.ProductionType.TO_STOCK,
        production_area=production_area,
        author=author,
        source_order=source_order,
        source_order_line=source_order_line,
        source_component=component,
        source_shortage_quantity=shortage_quantity,
        notes=notes,
    )
    ProductionOrderLine.objects.create(
        order=order,
        line_no=10,
        item=component,
        specification=specification,
        warehouse=warehouse,
        planned_quantity=planned_quantity,
        notes=notes,
    )
    return order


def calculate_lines_readiness(*, order: ProductionOrder) -> dict:
    lines = list(order.lines.all())
    total_count = len(lines)
    done_statuses = {
        ProductionOrderLine.Status.PARTIALLY_READY,
        ProductionOrderLine.Status.DONE,
        ProductionOrderLine.Status.PARTIALLY_SHIPPED,
        ProductionOrderLine.Status.SHIPPED,
    }
    done_count = sum(1 for line in lines if line.status in done_statuses)
    statuses = {line.status for line in lines}

    if total_count == 0:
        readiness_status = "empty"
    elif done_count == total_count:
        readiness_status = "done"
    elif statuses & {
        ProductionOrderLine.Status.ASSIGNED,
        ProductionOrderLine.Status.IN_PROGRESS,
        ProductionOrderLine.Status.PARTIALLY_READY,
    }:
        readiness_status = "active"
    elif statuses == {ProductionOrderLine.Status.NEW}:
        readiness_status = "new"
    else:
        readiness_status = "mixed"

    return {
        "lines_done_count": done_count,
        "lines_total_count": total_count,
        "lines_readiness_status": readiness_status,
    }


def _fallback_warehouse_for_component(*, order_line: ProductionOrderLine, component_id: int):
    balance = (
        StockBalance.objects.filter(
            item_id=component_id,
            quantity_on_hand__gt=0,
        )
        .exclude(warehouse=order_line.warehouse)
        .select_related("warehouse")
        .order_by("-quantity_on_hand", "id")
        .first()
    )
    if balance:
        return balance.warehouse

    balance = (
        StockBalance.objects.filter(item_id=component_id)
        .select_related("warehouse")
        .order_by("-quantity_on_hand", "id")
        .first()
    )
    return balance.warehouse if balance else order_line.warehouse


def _warehouse_by_code_candidates(*codes: str) -> Warehouse | None:
    return Warehouse.objects.filter(code__in=codes).first()


def _microelectronics_stock_warehouse_for_line(*, order_line: ProductionOrderLine) -> Warehouse:
    return (
        _warehouse_by_code_candidates("ОСН", "РћРЎРќ", "Р С›Р РЋР Сњ", "РЅСЏРј")
        or order_line.warehouse
    )


def _finished_goods_reserve_warehouse_for_line(*, order_line: ProductionOrderLine) -> Warehouse:
    if (
        order_line.order.production_type == ProductionOrder.ProductionType.TO_ORDER
        and _requires_microelectronics_stock(order_line=order_line)
    ):
        return _microelectronics_stock_warehouse_for_line(order_line=order_line)
    return _finished_goods_warehouse_for_line(order_line=order_line)


def _gp_warehouse() -> Warehouse:
    warehouse = _warehouse_by_code_candidates("ГП", "Р“Рџ", "цо")
    if warehouse is None:
        raise ValueError("Для операций готовности и отгрузки нужен склад ГП.")
    return warehouse


def _supply_warehouse_for_component(*, order_line: ProductionOrderLine, component):
    if component.produced_in_microelectronics:
        return _microelectronics_stock_warehouse_for_line(order_line=order_line)
    warehouse = (
        _warehouse_by_code_candidates("ГП", "Р“Рџ", "цо")
        if component.item_type == Item.ItemType.PRODUCT
        else _warehouse_by_code_candidates("ОСН", "РћРЎРќ", "ням")
    )
    if warehouse:
        return warehouse
    return _fallback_warehouse_for_component(order_line=order_line, component_id=component.id)


def _available_quantity_at_warehouse(*, warehouse, item) -> Decimal:
    totals = StockBalance.objects.filter(warehouse=warehouse, item=item).aggregate(
        on_hand=Sum("quantity_on_hand"),
        reserved=Sum("quantity_reserved"),
    )
    return (totals["on_hand"] or Decimal("0.000")) - (
        totals["reserved"] or Decimal("0.000")
    )


def _balance_at_warehouse(*, warehouse, item):
    return StockBalance.objects.filter(warehouse=warehouse, item=item).first()


def _active_specification_for_item(item):
    if item.item_type == Item.ItemType.MATERIAL:
        return None
    return (
        Specification.objects.filter(product=item, is_active=True)
        .order_by("-created_at")
        .first()
    )


def _availability_requirement_for_item(
    *,
    order_line: ProductionOrderLine,
    item: Item,
    supply_warehouse: Warehouse,
    needed_quantity: Decimal,
    reservation_type: str,
) -> dict:
    active_specification = _active_specification_for_item(item)
    supply_balance = _balance_at_warehouse(
        warehouse=supply_warehouse,
        item=item,
    )
    on_hand_quantity = supply_balance.quantity_on_hand if supply_balance else Decimal("0.000")
    available_quantity = _available_quantity_at_warehouse(
        warehouse=supply_warehouse,
        item=item,
    )
    reserved_for_order_quantity = _open_reserved_quantity(
        order_line=order_line,
        item=item,
        reservation_type=reservation_type,
    )
    remaining_shortage_quantity = max(
        needed_quantity
        - reserved_for_order_quantity
        - max(available_quantity, Decimal("0.000")),
        Decimal("0.000"),
    )
    reserved_by_other_orders = max(
        (supply_balance.quantity_reserved if supply_balance else Decimal("0.000"))
        - reserved_for_order_quantity,
        Decimal("0.000"),
    )
    physically_coverable_quantity = max(
        (supply_balance.quantity_on_hand if supply_balance else Decimal("0.000"))
        - reserved_by_other_orders,
        Decimal("0.000"),
    )
    production_shortage_quantity = (
        max(
            needed_quantity - physically_coverable_quantity,
            Decimal("0.000"),
        )
        if item.item_type != Item.ItemType.MATERIAL
        else Decimal("0.000")
    )
    return {
        "item_id": item.id,
        "item_sku": item.sku,
        "item_name": item.name,
        "item_type": item.item_type,
        "supply_warehouse_id": supply_warehouse.id,
        "supply_warehouse_code": supply_warehouse.code,
        "supply_balance_id": supply_balance.id if supply_balance else None,
        "is_manufacturable": item.item_type != Item.ItemType.MATERIAL,
        "active_specification_id": active_specification.id if active_specification else None,
        "needed_quantity": needed_quantity,
        "on_hand_quantity": on_hand_quantity,
        "available_quantity": available_quantity,
        "reserved_for_order_quantity": reserved_for_order_quantity,
        "remaining_shortage_quantity": remaining_shortage_quantity,
        "shortage_quantity": remaining_shortage_quantity,
        "production_shortage_quantity": production_shortage_quantity,
        "suggested_production_quantity": (
            suggest_sub_production_quantity(
                item=item,
                shortage_quantity=production_shortage_quantity,
            )
            if item.item_type != Item.ItemType.MATERIAL
            and production_shortage_quantity > 0
            else Decimal("0.000")
        ),
        "supply_status": _component_supply_status(
            needed_quantity=needed_quantity,
            reserved_for_order_quantity=reserved_for_order_quantity,
            remaining_shortage_quantity=remaining_shortage_quantity,
        ),
    }


def analyze_order_availability(*, order: ProductionOrder) -> dict:
    report = {"lines": [], "missing_specifications": [], "missing_routing": []}

    for line in order.lines.select_related("item", "specification").all():
        finished_goods_warehouse = (
            line.warehouse
            if _is_material_line(order_line=line)
            else _finished_goods_reserve_warehouse_for_line(order_line=line)
        )
        finished_good_totals = StockBalance.objects.filter(
            warehouse=finished_goods_warehouse,
            item=line.item,
        ).aggregate(
            on_hand=Sum("quantity_on_hand"),
            reserved=Sum("quantity_reserved"),
        )
        finished_good_on_hand = finished_good_totals["on_hand"] or Decimal("0")
        finished_good_reserved = finished_good_totals["reserved"] or Decimal("0")
        finished_good_available = finished_good_on_hand - finished_good_reserved
        finished_good_reserved_for_line = _open_reserved_quantity(
            order_line=line,
            item=line.item,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        finished_good_needed = max(
            line.planned_quantity - line.shipped_quantity,
            Decimal("0.000"),
        )
        finished_good_shortage = max(
            finished_good_needed - finished_good_available - finished_good_reserved_for_line,
            Decimal("0.000"),
        )
        if _is_material_line(order_line=line):
            required = [
                _availability_requirement_for_item(
                    order_line=line,
                    item=line.item,
                    supply_warehouse=_reservation_warehouse_for_component(
                        order_line=line,
                        component=line.item,
                    ),
                    needed_quantity=line.planned_quantity,
                    reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
                )
            ]
            report["lines"].append(
                {
                    "line_id": line.id,
                    "planned_quantity": line.planned_quantity,
                    "finished_good_on_hand_quantity": finished_good_on_hand,
                    "finished_good_reserved_quantity": finished_good_reserved,
                    "finished_good_available_quantity": finished_good_available,
                    "finished_good_shortage_quantity": finished_good_shortage,
                    "required": required,
                }
            )
            continue
        if finished_good_shortage <= 0:
            report["lines"].append(
                {
                    "line_id": line.id,
                    "planned_quantity": line.planned_quantity,
                    "finished_good_on_hand_quantity": finished_good_on_hand,
                    "finished_good_reserved_quantity": finished_good_reserved,
                    "finished_good_available_quantity": finished_good_available,
                    "finished_good_shortage_quantity": finished_good_shortage,
                    "required": [],
                }
            )
            continue
        if _requires_microelectronics_stock(order_line=line):
            report["lines"].append(
                {
                    "line_id": line.id,
                    "planned_quantity": line.planned_quantity,
                    "finished_good_on_hand_quantity": finished_good_on_hand,
                    "finished_good_reserved_quantity": finished_good_reserved,
                    "finished_good_available_quantity": finished_good_available,
                    "finished_good_shortage_quantity": finished_good_shortage,
                    "required": [],
                }
            )
            continue
        if not line.specification_id:
            report["missing_specifications"].append(line.id)
            continue

        required = []
        for spec_line in line.specification.lines.select_related("component").all():
            component = spec_line.component
            supply_warehouse = _supply_warehouse_for_component(
                order_line=line,
                component=component,
            )
            needed_quantity = spec_line.quantity * finished_good_shortage
            required.append(
                _availability_requirement_for_item(
                    order_line=line,
                    item=component,
                    supply_warehouse=supply_warehouse,
                    needed_quantity=needed_quantity,
                    reservation_type=StockReservation.ReservationType.MATERIAL,
                )
            )

        if not line.specification.routing_steps.filter(is_active=True).exists():
            report["missing_routing"].append(line.id)

        report["lines"].append(
            {
                "line_id": line.id,
                "planned_quantity": line.planned_quantity,
                "finished_good_on_hand_quantity": finished_good_on_hand,
                "finished_good_reserved_quantity": finished_good_reserved,
                "finished_good_available_quantity": finished_good_available,
                "finished_good_shortage_quantity": finished_good_shortage,
                "required": required,
            }
        )

    return report


def availability_status_from_report(report: dict) -> str:
    if not report["lines"]:
        return ProductionOrder.AvailabilityStatus.NO_LINES
    if report["missing_specifications"]:
        return ProductionOrder.AvailabilityStatus.NOT_CHECKED
    if any(
        line["finished_good_available_quantity"] < Decimal("0.000")
        or any(
            requirement["available_quantity"] < Decimal("0.000")
            for requirement in line["required"]
        )
        for line in report["lines"]
    ):
        return ProductionOrder.AvailabilityStatus.SHORTAGE
    requirements = [
        requirement
        for line in report["lines"]
        for requirement in line["required"]
    ]
    if not requirements:
        if any(line["finished_good_shortage_quantity"] > Decimal("0.000") for line in report["lines"]):
            return ProductionOrder.AvailabilityStatus.NOT_CHECKED
        return ProductionOrder.AvailabilityStatus.AVAILABLE
    if any(requirement["shortage_quantity"] > Decimal("0.000") for requirement in requirements):
        return ProductionOrder.AvailabilityStatus.SHORTAGE
    return ProductionOrder.AvailabilityStatus.AVAILABLE


@transaction.atomic
def create_tasks_for_order(*, order: ProductionOrder) -> list[ProductionTask]:
    created_tasks = []

    for line in order.lines.select_related("item", "specification").all():
        created_tasks.extend(create_tasks_for_order_line(order_line=line))

    return created_tasks


def _can_create_tasks_for_order_line(*, order_line: ProductionOrderLine) -> bool:
    return order_line.status not in {
        ProductionOrderLine.Status.PARTIALLY_READY,
        ProductionOrderLine.Status.DONE,
        ProductionOrderLine.Status.PARTIALLY_SHIPPED,
        ProductionOrderLine.Status.SHIPPED,
    }


def create_tasks_for_order_line(*, order_line: ProductionOrderLine) -> list[ProductionTask]:
    if _is_material_line(order_line=order_line) or not _can_create_tasks_for_order_line(order_line=order_line):
        return []
    created_tasks = []
    has_tasks = False
    for step in (
        RoutingStep.objects.filter(specification=order_line.specification, is_active=True)
        .select_related("operation")
        .order_by("step_no")
    ):
        task, created = ProductionTask.objects.get_or_create(
            order=order_line.order,
            order_line=order_line,
            routing_step=step,
            defaults={
                "operation": step.operation,
                "department": step.operation.department,
                "priority": 100 + step.step_no,
                "planned_quantity": order_line.planned_quantity,
            },
        )
        has_tasks = True
        if created:
            created_tasks.append(task)
    if has_tasks:
        order_line.status = _line_status_after_open_work_change(order_line=order_line)
        order_line.save(update_fields=["status", "updated_at"])
        sync_order_status_from_lines(order=order_line.order)
    return created_tasks


def _reservation_warehouse_for_component(*, order_line: ProductionOrderLine, component):
    return _supply_warehouse_for_component(order_line=order_line, component=component)


def _open_reserved_quantity(*, order_line: ProductionOrderLine, item, reservation_type: str) -> Decimal:
    return (
        StockReservation.objects.filter(
            production_order=order_line.order,
            production_order_line=order_line,
            item=item,
            reservation_type=reservation_type,
            is_closed=False,
        ).aggregate(total=Sum("quantity"))["total"]
        or Decimal("0.000")
    )


def _ready_quantity_covered_by_finished_goods_reserve(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> Decimal:
    if order_line.order.production_type != ProductionOrder.ProductionType.TO_ORDER:
        return Decimal("0.000")
    if _is_material_line(order_line=order_line):
        return Decimal("0.000")
    open_finished_goods_reserve = _open_reserved_quantity(
        order_line=order_line,
        item=order_line.item,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
    )
    already_ready_not_shipped = max(
        order_line.produced_quantity - order_line.shipped_quantity,
        Decimal("0.000"),
    )
    unmarked_finished_goods_reserve = max(
        open_finished_goods_reserve - already_ready_not_shipped,
        Decimal("0.000"),
    )
    return min(quantity, unmarked_finished_goods_reserve)


def _production_quantity_for_ready(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> Decimal:
    return quantity - _ready_quantity_covered_by_finished_goods_reserve(
        order_line=order_line,
        quantity=quantity,
    )


def _component_supply_status(
    *,
    needed_quantity: Decimal,
    reserved_for_order_quantity: Decimal,
    remaining_shortage_quantity: Decimal,
) -> str:
    if needed_quantity <= 0:
        return "not_needed"
    if remaining_shortage_quantity <= 0 and reserved_for_order_quantity > 0:
        return "reserved"
    if remaining_shortage_quantity <= 0:
        return "available"
    if reserved_for_order_quantity > 0:
        return "partially_reserved"
    return "needs_supply"


def _reserve_finished_goods_for_line(*, order_line: ProductionOrderLine) -> Decimal:
    warehouse = _finished_goods_reserve_warehouse_for_line(order_line=order_line)
    needed = order_line.planned_quantity - _open_reserved_quantity(
        order_line=order_line,
        item=order_line.item,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
    )
    if needed <= 0:
        return Decimal("0.000")

    balance, _ = StockBalance.objects.select_for_update().get_or_create(
        warehouse=warehouse,
        item=order_line.item,
        defaults={"quantity_on_hand": Decimal("0.000"), "quantity_reserved": Decimal("0.000")},
    )
    available = balance.quantity_on_hand - balance.quantity_reserved
    quantity = min(available, needed)
    if quantity <= 0:
        return Decimal("0.000")
    reserve_stock(
        warehouse=warehouse,
        item=order_line.item,
        quantity=quantity,
        production_order=order_line.order,
        production_order_line=order_line,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
    )
    return quantity


def _material_shortage_quantity(*, order_line: ProductionOrderLine) -> Decimal:
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_STOCK:
        return order_line.planned_quantity
    finished_reserved = _open_reserved_quantity(
        order_line=order_line,
        item=order_line.item,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
    )
    return order_line.planned_quantity - finished_reserved


def _reserve_materials_for_line_shortage(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal | None = None,
) -> None:
    if _is_material_line(order_line=order_line):
        already_reserved = _open_reserved_quantity(
            order_line=order_line,
            item=order_line.item,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        target_quantity = quantity if quantity is not None else order_line.planned_quantity
        quantity_to_reserve = target_quantity - already_reserved
        if quantity_to_reserve > 0:
            reserve_stock(
                warehouse=_reservation_warehouse_for_component(
                    order_line=order_line,
                    component=order_line.item,
                ),
                item=order_line.item,
                quantity=quantity_to_reserve,
                production_order=order_line.order,
                production_order_line=order_line,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            )
        return

    if _requires_microelectronics_stock(order_line=order_line):
        return

    shortage = quantity if quantity is not None else _material_shortage_quantity(order_line=order_line)
    if shortage <= 0:
        return
    for spec_line in order_line.specification.lines.select_related("component").all():
        target_quantity = spec_line.quantity * shortage
        already_reserved = _open_reserved_quantity(
            order_line=order_line,
            item=spec_line.component,
            reservation_type=StockReservation.ReservationType.MATERIAL,
        )
        quantity = target_quantity - already_reserved
        if quantity <= 0:
            continue
        reserve_stock(
            warehouse=_reservation_warehouse_for_component(
                order_line=order_line,
                component=spec_line.component,
            ),
            item=spec_line.component,
            quantity=quantity,
            production_order=order_line.order,
            production_order_line=order_line,
            reservation_type=StockReservation.ReservationType.MATERIAL,
        )


def _stock_available(*, warehouse, item) -> Decimal:
    totals = StockBalance.objects.filter(warehouse=warehouse, item=item).aggregate(
        on_hand=Sum("quantity_on_hand"),
        reserved=Sum("quantity_reserved"),
    )
    return (totals["on_hand"] or Decimal("0.000")) - (
        totals["reserved"] or Decimal("0.000")
    )


def _on_hand_quantity_at_warehouse(*, warehouse, item) -> Decimal:
    return (
        StockBalance.objects.filter(warehouse=warehouse, item=item).aggregate(
            on_hand=Sum("quantity_on_hand"),
        )["on_hand"]
        or Decimal("0.000")
    )


def _preview_row(
    *,
    direction: str,
    operation: str,
    item,
    warehouse,
    quantity: Decimal,
) -> dict:
    if operation in {"reserve_finished_good", "reserve_material"}:
        quantity_before = _available_quantity_at_warehouse(warehouse=warehouse, item=item)
        quantity_after = quantity_before - quantity
    elif operation == "cancel_reserve":
        quantity_before = _available_quantity_at_warehouse(warehouse=warehouse, item=item)
        quantity_after = quantity_before + quantity
    elif direction == "in":
        quantity_before = _on_hand_quantity_at_warehouse(warehouse=warehouse, item=item)
        quantity_after = quantity_before + quantity
    else:
        quantity_before = _on_hand_quantity_at_warehouse(warehouse=warehouse, item=item)
        quantity_after = quantity_before - quantity

    return {
        "direction": direction,
        "operation": operation,
        "item_id": item.id,
        "item_name": item.name,
        "warehouse_code": warehouse.code,
        "quantity": quantity,
        "quantity_before": quantity_before,
        "quantity_after": quantity_after,
    }


def _line_finished_goods_reserve_preview_quantity(*, order_line: ProductionOrderLine) -> Decimal:
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_STOCK:
        return Decimal("0.000")
    needed = order_line.planned_quantity - _open_reserved_quantity(
        order_line=order_line,
        item=order_line.item,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
    )
    if needed <= 0:
        return Decimal("0.000")
    available = _stock_available(
        warehouse=_finished_goods_reserve_warehouse_for_line(order_line=order_line),
        item=order_line.item,
    )
    return min(max(available, Decimal("0.000")), needed)


def _line_completion_shortage(*, order_line: ProductionOrderLine) -> Decimal:
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_STOCK:
        return max(
            order_line.planned_quantity - order_line.produced_quantity,
            Decimal("0.000"),
        )
    finished_reserved = _open_reserved_quantity(
        order_line=order_line,
        item=order_line.item,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
    )
    finished_reserved += _line_finished_goods_reserve_preview_quantity(order_line=order_line)
    return max(order_line.planned_quantity - finished_reserved, Decimal("0.000"))


def _preview_material_transfer_to_gp(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal | None = None,
) -> list[dict]:
    gp = _gp_warehouse()
    rows = []
    remaining = quantity
    for reservation in StockReservation.objects.filter(
        production_order=order_line.order,
        production_order_line=order_line,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        is_closed=False,
    ).select_related("warehouse", "item"):
        transfer_quantity = reservation.quantity
        if remaining is not None:
            if remaining <= 0:
                break
            transfer_quantity = min(transfer_quantity, remaining)
        if reservation.warehouse_id == gp.id:
            if remaining is not None:
                remaining -= transfer_quantity
            continue
        rows.append(
            _preview_row(
                direction="out",
                operation="transfer_out",
                item=reservation.item,
                warehouse=reservation.warehouse,
                quantity=transfer_quantity,
            )
        )
        rows.append(
            _preview_row(
                direction="in",
                operation="transfer_in",
                item=reservation.item,
                warehouse=gp,
                quantity=transfer_quantity,
            )
        )
        if remaining is not None:
            remaining -= transfer_quantity
    return rows


def _preview_direct_material_line_reserve(
    *,
    order_line: ProductionOrderLine,
    finished_goods_quantity: Decimal,
    target_quantity: Decimal | None = None,
) -> list[dict]:
    already_reserved = _open_reserved_quantity(
        order_line=order_line,
        item=order_line.item,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
    )
    quantity = (target_quantity or order_line.planned_quantity) - already_reserved - finished_goods_quantity
    if quantity <= 0:
        return []
    return [
        _preview_row(
            direction="reserve",
            operation="reserve_material",
            item=order_line.item,
            warehouse=_reservation_warehouse_for_component(
                order_line=order_line,
                component=order_line.item,
            ),
            quantity=quantity,
        )
    ]


def _preview_line_completion(*, order_line: ProductionOrderLine) -> list[dict]:
    if _is_material_line(order_line=order_line):
        return _preview_material_transfer_to_gp(order_line=order_line)
    if _requires_microelectronics_stock(order_line=order_line):
        return _preview_material_transfer_to_gp(order_line=order_line)

    shortage = _line_completion_shortage(order_line=order_line)
    if shortage <= 0:
        return []

    rows = []
    for spec_line in order_line.specification.lines.select_related("component").all():
        rows.append(
            _preview_row(
                direction="out",
                operation="production_issue",
                item=spec_line.component,
                warehouse=_reservation_warehouse_for_component(
                    order_line=order_line,
                    component=spec_line.component,
                ),
                quantity=spec_line.quantity * shortage,
            )
        )
    rows.append(
        _preview_row(
            direction="in",
            operation="production_receipt",
            item=order_line.item,
            warehouse=_finished_goods_warehouse_for_line(order_line=order_line),
            quantity=shortage,
        )
    )
    return rows


def _preview_material_reserve_for_quantity(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> list[dict]:
    if (
        not order_line.specification_id
        or quantity <= 0
        or _requires_microelectronics_stock(order_line=order_line)
    ):
        return []
    rows = []
    for spec_line in order_line.specification.lines.select_related("component").all():
        target_quantity = spec_line.quantity * quantity
        already_reserved = _open_reserved_quantity(
            order_line=order_line,
            item=spec_line.component,
            reservation_type=StockReservation.ReservationType.MATERIAL,
        )
        reserve_quantity = target_quantity - already_reserved
        if reserve_quantity <= 0:
            continue
        rows.append(
            _preview_row(
                direction="reserve",
                operation="reserve_material",
                item=spec_line.component,
                warehouse=_reservation_warehouse_for_component(
                    order_line=order_line,
                    component=spec_line.component,
                ),
                quantity=reserve_quantity,
            )
        )
    return rows


def preview_order_line_reserve_transition(*, order_line: ProductionOrderLine) -> dict:
    order_line = (
        ProductionOrderLine.objects.select_related("order", "specification", "warehouse", "item")
        .get(pk=order_line.pk)
    )
    operations = []
    finished_goods_quantity = Decimal("0.000")
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_ORDER and not _is_material_line(order_line=order_line):
        finished_goods_quantity = _line_finished_goods_reserve_preview_quantity(order_line=order_line)
        if finished_goods_quantity > 0:
            operations.append(
                _preview_row(
                    direction="reserve",
                    operation="reserve_finished_good",
                    item=order_line.item,
                    warehouse=_finished_goods_reserve_warehouse_for_line(order_line=order_line),
                    quantity=finished_goods_quantity,
                )
            )
    if _is_material_line(order_line=order_line):
        operations.extend(
            _preview_direct_material_line_reserve(
                order_line=order_line,
                finished_goods_quantity=finished_goods_quantity,
            )
        )
    else:
        finished_reserved = _open_reserved_quantity(
            order_line=order_line,
            item=order_line.item,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        shortage = order_line.planned_quantity - finished_reserved - finished_goods_quantity
        operations.extend(
            _preview_material_reserve_for_quantity(
                order_line=order_line,
                quantity=shortage,
            )
        )
    return {"action": "reserve", "operations": operations}


def preview_order_line_cancel_reserve_transition(*, order_line: ProductionOrderLine) -> dict:
    order_line = ProductionOrderLine.objects.select_related("order").get(pk=order_line.pk)
    if order_line.produced_quantity > 0:
        raise ValueError("Нельзя отменить резерв, пока по строке есть выпуск.")
    if order_line.shipped_quantity > 0:
        raise ValueError("Нельзя отменить резерв, пока по строке есть отгрузка.")
    operations = [
        _preview_row(
            direction="out",
            operation="cancel_reserve",
            item=reservation.item,
            warehouse=reservation.warehouse,
            quantity=reservation.quantity,
        )
        for reservation in StockReservation.objects.filter(
            production_order=order_line.order,
            production_order_line=order_line,
            is_closed=False,
        ).select_related("warehouse", "item")
    ]
    return {"action": "cancel_reserve", "operations": operations}


def _line_movement_quantity(*, order_line: ProductionOrderLine, movement_type: str) -> Decimal:
    return (
        InventoryMovement.objects.filter(
            production_order=order_line.order,
            production_order_line=order_line,
            movement_type=movement_type,
        ).aggregate(total=Sum("quantity"))["total"]
        or Decimal("0.000")
    )


def _line_production_issue_rows(*, order_line: ProductionOrderLine) -> list[dict]:
    return [
        row
        for row in InventoryMovement.objects.filter(
            production_order=order_line.order,
            production_order_line=order_line,
            movement_type=InventoryMovement.MovementType.PRODUCTION_ISSUE,
        )
        .values("warehouse_id", "item_id")
        .annotate(quantity=Sum("quantity"))
        if row["quantity"] and row["quantity"] > 0
    ]


def _material_line_reverse_transfer_rows(*, order_line: ProductionOrderLine) -> list[dict]:
    remaining = max(order_line.produced_quantity, Decimal("0.000"))
    rows = []
    if remaining <= 0:
        return rows
    for movement in (
        InventoryMovement.objects.filter(
            production_order=order_line.order,
            production_order_line=order_line,
            item=order_line.item,
            movement_type=InventoryMovement.MovementType.TRANSFER_OUT,
            comment="Move reserved material to GP",
            quantity__gt=0,
        )
        .select_related("warehouse", "item")
        .order_by("id")
    ):
        if remaining <= 0:
            break
        quantity = min(movement.quantity, remaining)
        rows.append(
            {
                "warehouse": movement.warehouse,
                "item": movement.item,
                "quantity": quantity,
            }
        )
        remaining -= quantity
    if remaining > 0:
        raise ValueError("Не удалось найти исходное перемещение для отмены выпуска материала.")
    return rows


def preview_order_line_reverse_ready_transition(*, order_line: ProductionOrderLine) -> dict:
    order_line = (
        ProductionOrderLine.objects.select_related("order", "item", "warehouse")
        .get(pk=order_line.pk)
    )
    if order_line.shipped_quantity > 0:
        raise ValueError("Нельзя отменить выпуск, пока по строке есть отгрузка.")
    operations = []
    if _is_material_line(order_line=order_line):
        gp = _gp_warehouse()
        for row in _material_line_reverse_transfer_rows(order_line=order_line):
            operations.append(
                _preview_row(
                    direction="out",
                    operation="reverse_transfer_from_gp",
                    item=row["item"],
                    warehouse=gp,
                    quantity=row["quantity"],
                )
            )
            operations.append(
                _preview_row(
                    direction="in",
                    operation="reverse_transfer_to_source",
                    item=row["item"],
                    warehouse=row["warehouse"],
                    quantity=row["quantity"],
                )
            )
        return {"action": "reverse_ready", "operations": operations}
    receipt_quantity = min(
        max(order_line.produced_quantity, Decimal("0.000")),
        max(
            _line_movement_quantity(
                order_line=order_line,
                movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
            ),
            Decimal("0.000"),
        ),
    )
    for row in _line_production_issue_rows(order_line=order_line):
        operations.append(
            _preview_row(
                direction="in",
                operation="reverse_production_issue",
                item=Item.objects.get(pk=row["item_id"]),
                warehouse=Warehouse.objects.get(pk=row["warehouse_id"]),
                quantity=row["quantity"],
            )
        )
    if receipt_quantity > 0:
        operations.append(
            _preview_row(
                direction="out",
                operation="reverse_production_receipt",
                item=order_line.item,
                warehouse=_finished_goods_warehouse_for_line(order_line=order_line),
                quantity=receipt_quantity,
            )
        )
    return {"action": "reverse_ready", "operations": operations}


def preview_order_line_ready_transition(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal | None = None,
) -> dict:
    order_line = (
        ProductionOrderLine.objects.select_related("order", "specification", "warehouse", "item")
        .get(pk=order_line.pk)
    )
    completion_quantity = _line_completion_quantity(order_line=order_line, quantity=quantity)
    operations = []
    if completion_quantity <= 0:
        return {"action": "mark_ready", "operations": operations}
    if _is_material_line(order_line=order_line):
        operations.extend(
            _preview_direct_material_line_reserve(
                order_line=order_line,
                finished_goods_quantity=Decimal("0.000"),
                target_quantity=completion_quantity,
            )
        )
        operations.extend(
            _preview_material_transfer_to_gp(
                order_line=order_line,
                quantity=completion_quantity,
            )
        )
        return {"action": "mark_ready", "operations": operations}

    production_quantity = _production_quantity_for_ready(
        order_line=order_line,
        quantity=completion_quantity,
    )
    if _requires_microelectronics_stock(order_line=order_line):
        operations.extend(
            _preview_material_transfer_to_gp(
                order_line=order_line,
                quantity=completion_quantity,
            )
        )
        return {"action": "mark_ready", "operations": operations}
    if production_quantity <= 0:
        return {"action": "mark_ready", "operations": operations}
    operations.extend(
        _preview_material_reserve_for_quantity(
            order_line=order_line,
            quantity=production_quantity,
        )
    )
    for spec_line in order_line.specification.lines.select_related("component").all():
        operations.append(
            _preview_row(
                direction="out",
                operation="production_issue",
                item=spec_line.component,
                warehouse=_reservation_warehouse_for_component(
                    order_line=order_line,
                    component=spec_line.component,
                ),
                quantity=spec_line.quantity * production_quantity,
            )
        )
    operations.append(
        _preview_row(
            direction="in",
            operation="production_receipt",
            item=order_line.item,
            warehouse=_finished_goods_warehouse_for_line(order_line=order_line),
            quantity=production_quantity,
        )
    )
    return {"action": "mark_ready", "operations": operations}


def _preview_rollback_operations(*, order: ProductionOrder, target_status: str) -> list[dict]:
    operations = []
    current_rank = _ORDER_STATUS_RANK[order.status]
    target_rank = _ORDER_STATUS_RANK[target_status]

    if current_rank >= _ORDER_STATUS_RANK[ProductionOrder.Status.SHIPPED] and target_rank < _ORDER_STATUS_RANK[ProductionOrder.Status.SHIPPED]:
        for reservation in StockReservation.objects.filter(
            production_order=order,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=True,
        ).select_related("warehouse", "item"):
            operations.append(
                _preview_row(
                    direction="in",
                    operation="reverse_shipment",
                    item=reservation.item,
                    warehouse=reservation.warehouse,
                    quantity=reservation.quantity,
                )
            )

    if current_rank >= _ORDER_STATUS_RANK[ProductionOrder.Status.READY] and target_rank < _ORDER_STATUS_RANK[ProductionOrder.Status.READY]:
        for reservation in StockReservation.objects.filter(
            production_order=order,
            reservation_type=StockReservation.ReservationType.MATERIAL,
            is_closed=True,
        ).select_related("warehouse", "item"):
            operations.append(
                _preview_row(
                    direction="in",
                    operation="reverse_production_issue",
                    item=reservation.item,
                    warehouse=reservation.warehouse,
                    quantity=reservation.quantity,
                )
            )
        for line in order.lines.select_related("warehouse", "item").all():
            if line.produced_quantity <= 0:
                continue
            operations.append(
                _preview_row(
                    direction="out",
                        operation="reverse_production_receipt",
                        item=line.item,
                        warehouse=_finished_goods_warehouse_for_line(order_line=line),
                        quantity=line.produced_quantity,
                    )
                )

    if current_rank >= _ORDER_STATUS_RANK[ProductionOrder.Status.IN_WORK] and target_rank < _ORDER_STATUS_RANK[ProductionOrder.Status.IN_WORK]:
        for reservation in StockReservation.objects.filter(
            production_order=order,
            is_closed=False,
        ).select_related("warehouse", "item"):
            operations.append(
                _preview_row(
                    direction="out",
                    operation="cancel_reserve",
                    item=reservation.item,
                    warehouse=reservation.warehouse,
                    quantity=reservation.quantity,
                )
            )

    return operations


def preview_order_status_transition(*, order: ProductionOrder, status: str) -> dict:
    operations = []
    if _is_backward_transition(current_status=order.status, target_status=status):
        return {
            "status": status,
            "operations": _preview_rollback_operations(order=order, target_status=status),
        }
    lines = order.lines.select_related("specification", "warehouse", "item").all()
    if status == ProductionOrder.Status.IN_WORK:
        for line in lines:
            finished_goods_quantity = _line_finished_goods_reserve_preview_quantity(order_line=line)
            if finished_goods_quantity > 0:
                operations.append(
                    _preview_row(
                        direction="reserve",
                        operation="reserve_finished_good",
                        item=line.item,
                        warehouse=_finished_goods_warehouse_for_line(order_line=line),
                        quantity=finished_goods_quantity,
                    )
                )
            finished_reserved = _open_reserved_quantity(
                order_line=line,
                item=line.item,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            )
            if _is_material_line(order_line=line):
                operations.extend(
                    _preview_direct_material_line_reserve(
                        order_line=line,
                        finished_goods_quantity=finished_goods_quantity,
                    )
                )
                continue
            if _requires_microelectronics_stock(order_line=line):
                continue
            shortage = line.planned_quantity - finished_reserved - finished_goods_quantity
            if shortage <= 0:
                continue
            for spec_line in line.specification.lines.select_related("component").all():
                target_quantity = spec_line.quantity * shortage
                already_reserved = _open_reserved_quantity(
                    order_line=line,
                    item=spec_line.component,
                    reservation_type=StockReservation.ReservationType.MATERIAL,
                )
                quantity = target_quantity - already_reserved
                if quantity <= 0:
                    continue
                operations.append(
                    _preview_row(
                        direction="reserve",
                        operation="reserve_material",
                        item=spec_line.component,
                        warehouse=_reservation_warehouse_for_component(
                            order_line=line,
                            component=spec_line.component,
                        ),
                        quantity=quantity,
                    )
                )
    elif status == ProductionOrder.Status.READY:
        for line in lines:
            operations.extend(_preview_line_completion(order_line=line))
    elif status == ProductionOrder.Status.SHIPPED and order.status != ProductionOrder.Status.SHIPPED:
        for line in lines:
            if order.status != ProductionOrder.Status.READY:
                operations.extend(_preview_line_completion(order_line=line))
                shipment_warehouse = _finished_goods_warehouse_for_line(order_line=line)
                shipment_rows = [
                    {
                        "warehouse": shipment_warehouse,
                        "item": line.item,
                        "quantity": line.planned_quantity,
                    }
                ]
            else:
                shipment_rows = [
                    {
                        "warehouse": reservation.warehouse,
                        "item": reservation.item,
                        "quantity": reservation.quantity,
                    }
                    for reservation in StockReservation.objects.filter(
                        production_order=line.order,
                        production_order_line=line,
                        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
                        is_closed=False,
                    ).select_related("warehouse", "item")
                ]
            for shipment_row in shipment_rows:
                if shipment_row["quantity"] <= 0:
                    continue
                operations.append(
                    _preview_row(
                        direction="out",
                        operation="shipment",
                        item=shipment_row["item"],
                        warehouse=shipment_row["warehouse"],
                        quantity=shipment_row["quantity"],
                    )
                )
    return {"status": status, "operations": operations}


def sync_order_status_from_lines(*, order: ProductionOrder) -> ProductionOrder:
    lines = list(order.lines.all())
    if not lines:
        next_status = ProductionOrder.Status.NEW
    else:
        statuses = {line.status for line in lines}
        if statuses == {ProductionOrderLine.Status.SHIPPED}:
            next_status = ProductionOrder.Status.SHIPPED
        elif statuses & {
            ProductionOrderLine.Status.PARTIALLY_SHIPPED,
            ProductionOrderLine.Status.SHIPPED,
        }:
            next_status = ProductionOrder.Status.PARTIALLY_SHIPPED
        elif statuses & {ProductionOrderLine.Status.PARTIALLY_READY}:
            next_status = ProductionOrder.Status.IN_WORK
        elif statuses <= {ProductionOrderLine.Status.DONE}:
            next_status = ProductionOrder.Status.READY
        elif statuses == {ProductionOrderLine.Status.NEW}:
            next_status = ProductionOrder.Status.NEW
        else:
            next_status = ProductionOrder.Status.IN_WORK
    update_fields = []
    if order.status != next_status:
        order.status = next_status
        update_fields.append("status")
    if next_status == ProductionOrder.Status.SHIPPED and order.actual_shipped_at is None:
        order.actual_shipped_at = timezone.now()
        update_fields.append("actual_shipped_at")
    elif next_status != ProductionOrder.Status.SHIPPED and order.actual_shipped_at is not None:
        order.actual_shipped_at = None
        update_fields.append("actual_shipped_at")
    if update_fields:
        order.save(update_fields=[*update_fields, "updated_at"])
    return order


@transaction.atomic
def reserve_order_line(*, order_line: ProductionOrderLine):
    order_line = (
        ProductionOrderLine.objects.select_for_update()
        .select_related("order", "specification", "warehouse", "item")
        .get(pk=order_line.pk)
    )
    before_count = StockReservation.objects.filter(
        production_order_line=order_line,
        is_closed=False,
    ).count()
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_ORDER and not _is_material_line(order_line=order_line):
        _reserve_finished_goods_for_line(order_line=order_line)
    _reserve_materials_for_line_shortage(order_line=order_line)
    if order_line.status == ProductionOrderLine.Status.NEW:
        order_line.status = ProductionOrderLine.Status.ASSIGNED
        order_line.save(update_fields=["status", "updated_at"])
    sync_order_status_from_lines(order=order_line.order)
    after = StockReservation.objects.filter(production_order_line=order_line, is_closed=False)
    return list(after.order_by("id")[before_count:])


@transaction.atomic
def reserve_materials_for_order(*, order: ProductionOrder):
    reservations = []
    before_count = StockReservation.objects.filter(production_order=order, is_closed=False).count()
    for line in order.lines.select_related("specification", "warehouse", "item").all():
        if order.production_type == ProductionOrder.ProductionType.TO_ORDER:
            _reserve_finished_goods_for_line(order_line=line)
        _reserve_materials_for_line_shortage(order_line=line)
    after = StockReservation.objects.filter(production_order=order, is_closed=False)
    reservations = list(after.order_by("id")[before_count:])
    order.status = ProductionOrder.Status.IN_WORK
    order.save(update_fields=["status", "updated_at"])
    return reservations


def update_order_line_status(
    *,
    order_line: ProductionOrderLine,
    status: str,
) -> ProductionOrderLine:
    order_line.status = status
    order_line.save(update_fields=["status", "updated_at"])
    return order_line


def _line_status_after_open_work_change(*, order_line: ProductionOrderLine) -> str:
    active_tasks = order_line.tasks.exclude(status=ProductionTask.Status.CANCELLED)
    if active_tasks.filter(status=ProductionTask.Status.IN_PROGRESS).exists():
        return ProductionOrderLine.Status.IN_PROGRESS
    if active_tasks.exists():
        return ProductionOrderLine.Status.ASSIGNED
    if StockReservation.objects.filter(
        production_order=order_line.order,
        production_order_line=order_line,
        is_closed=False,
    ).exists():
        return ProductionOrderLine.Status.ASSIGNED
    return ProductionOrderLine.Status.NEW


@transaction.atomic
def cancel_order_line_reserve(*, order_line: ProductionOrderLine) -> ProductionOrderLine:
    order_line = (
        ProductionOrderLine.objects.select_for_update()
        .select_related("order")
        .get(pk=order_line.pk)
    )
    if order_line.produced_quantity > 0:
        raise ValueError("Нельзя отменить резерв, пока по строке есть выпуск.")
    if order_line.shipped_quantity > 0:
        raise ValueError("Нельзя отменить резерв, пока по строке есть отгрузка.")
    for reservation in StockReservation.objects.select_for_update().filter(
        production_order=order_line.order,
        production_order_line=order_line,
        is_closed=False,
    ).select_related("warehouse", "item"):
        close_reservation(reservation=reservation)
    order_line.status = _line_status_after_open_work_change(order_line=order_line)
    order_line.save(update_fields=["status", "updated_at"])
    sync_order_status_from_lines(order=order_line.order)
    return order_line


_ORDER_STATUS_RANK = {
    ProductionOrder.Status.NEW: 0,
    ProductionOrder.Status.IN_WORK: 1,
    ProductionOrder.Status.READY: 2,
    ProductionOrder.Status.PARTIALLY_SHIPPED: 3,
    ProductionOrder.Status.SHIPPED: 4,
}


def _is_backward_transition(*, current_status: str, target_status: str) -> bool:
    return _ORDER_STATUS_RANK.get(target_status, 0) < _ORDER_STATUS_RANK.get(current_status, 0)


def _cancel_open_order_reservations(*, order: ProductionOrder) -> None:
    for reservation in StockReservation.objects.filter(
        production_order=order,
        is_closed=False,
    ).select_related("warehouse", "item"):
        close_reservation(reservation=reservation)


@transaction.atomic
def delete_production_order(*, order: ProductionOrder) -> None:
    _cancel_open_order_reservations(order=order)
    order.delete()


def _rollback_in_work_to_new(*, order: ProductionOrder) -> None:
    _cancel_open_order_reservations(order=order)
    for line in order.lines.all():
        line.status = ProductionOrderLine.Status.NEW
        line.save(update_fields=["status", "updated_at"])
    order.status = ProductionOrder.Status.NEW
    order.save(update_fields=["status", "updated_at"])


def _rollback_ready_to_in_work(*, order: ProductionOrder) -> None:
    _cancel_open_order_reservations(order=order)

    for reservation in StockReservation.objects.filter(
        production_order=order,
        reservation_type=StockReservation.ReservationType.MATERIAL,
        is_closed=True,
    ).select_related("warehouse", "item"):
        balance = StockBalance.objects.select_for_update().get(
            warehouse=reservation.warehouse,
            item=reservation.item,
        )
        balance.quantity_on_hand += reservation.quantity
        balance.quantity_reserved += reservation.quantity
        balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
        reservation.is_closed = False
        reservation.save(update_fields=["is_closed", "updated_at"])

    for line in order.lines.select_related("warehouse", "item").all():
        quantity_to_reverse = line.produced_quantity
        if quantity_to_reverse > 0:
            balance = StockBalance.objects.select_for_update().get(
                warehouse=_finished_goods_warehouse_for_line(order_line=line),
                item=line.item,
            )
            balance.quantity_on_hand -= quantity_to_reverse
            balance.save(update_fields=["quantity_on_hand", "updated_at"])
        line.produced_quantity = Decimal("0.000")
        line.status = ProductionOrderLine.Status.NEW
        line.save(update_fields=["produced_quantity", "status", "updated_at"])

    order.status = ProductionOrder.Status.NEW
    order.save(update_fields=["status", "updated_at"])
    reserve_materials_for_order(order=order)


def _rollback_shipped_to_ready(*, order: ProductionOrder) -> None:
    for reservation in StockReservation.objects.filter(
        production_order=order,
        reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        is_closed=True,
    ).select_related("warehouse", "item"):
        balance = StockBalance.objects.select_for_update().get(
            warehouse=reservation.warehouse,
            item=reservation.item,
        )
        balance.quantity_on_hand += reservation.quantity
        balance.quantity_reserved += reservation.quantity
        balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
        reservation.is_closed = False
        reservation.save(update_fields=["is_closed", "updated_at"])

    order.status = ProductionOrder.Status.READY
    order.actual_shipped_at = None
    order.save(update_fields=["status", "actual_shipped_at", "updated_at"])


def _rollback_order_to_status(*, order: ProductionOrder, target_status: str) -> ProductionOrder:
    while _ORDER_STATUS_RANK[order.status] > _ORDER_STATUS_RANK[target_status]:
        if order.status == ProductionOrder.Status.SHIPPED:
            _rollback_shipped_to_ready(order=order)
        elif order.status == ProductionOrder.Status.READY:
            _rollback_ready_to_in_work(order=order)
        elif order.status == ProductionOrder.Status.IN_WORK:
            _rollback_in_work_to_new(order=order)
        order.refresh_from_db()
    return order


def _uses_ready_places_count(*, order: ProductionOrder) -> bool:
    return (
        order.production_type == ProductionOrder.ProductionType.TO_ORDER
        and order.production_area != ProductionOrder.ProductionArea.MICROELECTRONICS
    )


def _save_ready_places_count(*, order: ProductionOrder, places_count: int | None) -> None:
    if not _uses_ready_places_count(order=order):
        return
    if places_count is None:
        if order.places_count is None:
            raise ValueError("Укажите количество мест.")
        return
    if places_count <= 0:
        raise ValueError("Количество мест должно быть больше нуля.")
    if order.places_count != places_count:
        order.places_count = places_count
        order.save(update_fields=["places_count", "updated_at"])


@transaction.atomic
def update_order_status(
    *,
    order: ProductionOrder,
    status: str,
    places_count: int | None = None,
) -> ProductionOrder:
    if _is_backward_transition(current_status=order.status, target_status=status):
        return _rollback_order_to_status(order=order, target_status=status)
    if status == ProductionOrder.Status.IN_WORK:
        reserve_materials_for_order(order=order)
        return order
    if status == ProductionOrder.Status.READY:
        for line in order.lines.select_related("specification", "warehouse", "item").all():
            complete_order_line(order_line=line)
        order.status = ProductionOrder.Status.READY
        order.save(update_fields=["status", "updated_at"])
        _save_ready_places_count(order=order, places_count=places_count)
        return order
    if status == ProductionOrder.Status.SHIPPED:
        if order.production_type == ProductionOrder.ProductionType.TO_STOCK:
            raise ValueError("Заказы производства на склад нельзя отгружать клиенту.")
        if order.status != ProductionOrder.Status.SHIPPED:
            if order.status != ProductionOrder.Status.READY:
                for line in order.lines.select_related("specification", "warehouse", "item").all():
                    complete_order_line(order_line=line)
                order.status = ProductionOrder.Status.READY
                order.save(update_fields=["status", "updated_at"])
            for reservation in StockReservation.objects.filter(
                production_order=order,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
                is_closed=False,
            ).select_related(
                "warehouse",
                "item",
                "production_order_line__order",
                "production_order_line__item",
                "production_order_line__warehouse",
            ):
                expected_warehouse = _finished_goods_warehouse_for_line(
                    order_line=reservation.production_order_line,
                )
                if reservation.warehouse_id != expected_warehouse.id:
                    raise ValueError(
                        f"Для отгрузки нужен резерв готовой продукции на складе {expected_warehouse.code}."
                    )
                ship_reserved_stock(reservation=reservation)
        order.status = ProductionOrder.Status.SHIPPED
        update_fields = ["status", "updated_at"]
        if order.actual_shipped_at is None:
            order.actual_shipped_at = timezone.now()
            update_fields.insert(1, "actual_shipped_at")
        order.save(update_fields=update_fields)
        return order
    order.status = status
    order.save(update_fields=["status", "updated_at"])
    return order


@transaction.atomic
def complete_order_line_status(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal | None = None,
    places_count: int | None = None,
) -> ProductionOrderLine:
    completed = complete_order_line(order_line=order_line, quantity=quantity)
    order = sync_order_status_from_lines(order=completed.order)
    if order.status == ProductionOrder.Status.READY:
        _save_ready_places_count(order=order, places_count=places_count)
    return completed


def _increase_open_reservation(
    *,
    order_line: ProductionOrderLine,
    warehouse: Warehouse,
    item: Item,
    quantity: Decimal,
    reservation_type: str,
) -> None:
    if quantity <= 0:
        return
    reservation = (
        StockReservation.objects.select_for_update()
        .filter(
            production_order=order_line.order,
            production_order_line=order_line,
            warehouse=warehouse,
            item=item,
            reservation_type=reservation_type,
            is_closed=False,
        )
        .order_by("id")
        .first()
    )
    if reservation:
        reservation.quantity += quantity
        reservation.save(update_fields=["quantity", "updated_at"])
        return
    StockReservation.objects.create(
        warehouse=warehouse,
        item=item,
        quantity=quantity,
        production_order=order_line.order,
        production_order_line=order_line,
        reservation_type=reservation_type,
    )


def _restore_material_issue(
    *,
    order_line: ProductionOrderLine,
    warehouse: Warehouse,
    item: Item,
    quantity: Decimal,
) -> None:
    if quantity <= 0:
        return
    balance, _ = StockBalance.objects.select_for_update().get_or_create(
        warehouse=warehouse,
        item=item,
        defaults={"quantity_on_hand": Decimal("0.000"), "quantity_reserved": Decimal("0.000")},
    )
    quantity_before = balance.quantity_on_hand
    balance.quantity_on_hand += quantity
    balance.quantity_reserved += quantity
    balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
    _increase_open_reservation(
        order_line=order_line,
        warehouse=warehouse,
        item=item,
        quantity=quantity,
        reservation_type=StockReservation.ReservationType.MATERIAL,
    )
    InventoryMovement.objects.create(
        warehouse=warehouse,
        item=item,
        movement_type=InventoryMovement.MovementType.PRODUCTION_ISSUE,
        quantity=-quantity,
        quantity_before=quantity_before,
        quantity_after=balance.quantity_on_hand,
        comment="Reverse production issue",
        production_order=order_line.order,
        production_order_line=order_line,
    )


def _reduce_open_finished_good_reservations(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> None:
    remaining = quantity
    for reservation in (
        StockReservation.objects.select_for_update()
        .filter(
            production_order=order_line.order,
            production_order_line=order_line,
            item=order_line.item,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        .order_by("-id")
    ):
        if remaining <= 0:
            break
        reduce_quantity = min(reservation.quantity, remaining)
        if reduce_quantity == reservation.quantity:
            reservation.is_closed = True
            reservation.save(update_fields=["is_closed", "updated_at"])
        else:
            reservation.quantity -= reduce_quantity
            reservation.save(update_fields=["quantity", "updated_at"])
        remaining -= reduce_quantity
    if remaining > 0:
        raise ValueError("Недостаточно резерва готовой продукции для отмены выпуска.")


def _move_open_finished_good_reservation_from_gp_to_source(
    *,
    order_line: ProductionOrderLine,
    source_warehouse: Warehouse,
    quantity: Decimal,
) -> None:
    remaining = quantity
    gp = _gp_warehouse()
    for reservation in (
        StockReservation.objects.select_for_update()
        .filter(
            production_order=order_line.order,
            production_order_line=order_line,
            warehouse=gp,
            item=order_line.item,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        .order_by("-id")
    ):
        if remaining <= 0:
            break
        move_quantity = min(reservation.quantity, remaining)
        if move_quantity == reservation.quantity:
            reservation.is_closed = True
            reservation.save(update_fields=["is_closed", "updated_at"])
        else:
            reservation.quantity -= move_quantity
            reservation.save(update_fields=["quantity", "updated_at"])
        _increase_open_reservation(
            order_line=order_line,
            warehouse=source_warehouse,
            item=order_line.item,
            quantity=move_quantity,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        remaining -= move_quantity
    if remaining > 0:
        raise ValueError("Недостаточно резерва на ГП для отмены выпуска материала.")


def _reverse_material_line_ready_transfer(*, order_line: ProductionOrderLine) -> None:
    gp = _gp_warehouse()
    for row in _material_line_reverse_transfer_rows(order_line=order_line):
        source_warehouse = row["warehouse"]
        quantity = row["quantity"]
        gp_balance = StockBalance.objects.select_for_update().get(
            warehouse=gp,
            item=order_line.item,
        )
        source_balance, _ = StockBalance.objects.select_for_update().get_or_create(
            warehouse=source_warehouse,
            item=order_line.item,
            defaults={"quantity_on_hand": Decimal("0.000"), "quantity_reserved": Decimal("0.000")},
        )
        if gp_balance.quantity_on_hand < quantity:
            raise ValueError("Остаток на ГП меньше количества отмены выпуска материала.")
        gp_before = gp_balance.quantity_on_hand
        source_before = source_balance.quantity_on_hand
        gp_balance.quantity_on_hand -= quantity
        gp_balance.quantity_reserved -= min(gp_balance.quantity_reserved, quantity)
        source_balance.quantity_on_hand += quantity
        source_balance.quantity_reserved += quantity
        gp_balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
        source_balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
        _move_open_finished_good_reservation_from_gp_to_source(
            order_line=order_line,
            source_warehouse=source_warehouse,
            quantity=quantity,
        )
        InventoryMovement.objects.create(
            warehouse=gp,
            item=order_line.item,
            movement_type=InventoryMovement.MovementType.TRANSFER_OUT,
            quantity=quantity,
            quantity_before=gp_before,
            quantity_after=gp_balance.quantity_on_hand,
            comment="Reverse material line ready",
            production_order=order_line.order,
            production_order_line=order_line,
        )
        InventoryMovement.objects.create(
            warehouse=source_warehouse,
            item=order_line.item,
            movement_type=InventoryMovement.MovementType.TRANSFER_IN,
            quantity=quantity,
            quantity_before=source_before,
            quantity_after=source_balance.quantity_on_hand,
            comment="Reverse material line ready",
            production_order=order_line.order,
            production_order_line=order_line,
        )


def _reverse_finished_good_receipt(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> None:
    if quantity <= 0:
        return
    warehouse = _finished_goods_warehouse_for_line(order_line=order_line)
    balance = StockBalance.objects.select_for_update().get(warehouse=warehouse, item=order_line.item)
    if balance.quantity_on_hand < quantity:
        raise ValueError("Остаток готовой продукции меньше количества отмены выпуска.")
    quantity_before = balance.quantity_on_hand
    balance.quantity_on_hand -= quantity
    balance.quantity_reserved -= min(balance.quantity_reserved, quantity)
    balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
    _reduce_open_finished_good_reservations(order_line=order_line, quantity=quantity)
    InventoryMovement.objects.create(
        warehouse=warehouse,
        item=order_line.item,
        movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
        quantity=-quantity,
        quantity_before=quantity_before,
        quantity_after=balance.quantity_on_hand,
        comment="Reverse production receipt",
        production_order=order_line.order,
        production_order_line=order_line,
    )


@transaction.atomic
def reverse_order_line_ready(*, order_line: ProductionOrderLine) -> ProductionOrderLine:
    order_line = (
        ProductionOrderLine.objects.select_for_update()
        .select_related("order", "item", "warehouse")
        .get(pk=order_line.pk)
    )
    if order_line.shipped_quantity > 0:
        raise ValueError("Нельзя отменить выпуск, пока по строке есть отгрузка.")
    if order_line.produced_quantity <= 0:
        return order_line

    if _is_material_line(order_line=order_line):
        _reverse_material_line_ready_transfer(order_line=order_line)
    else:
        for row in _line_production_issue_rows(order_line=order_line):
            _restore_material_issue(
                order_line=order_line,
                warehouse=Warehouse.objects.get(pk=row["warehouse_id"]),
                item=Item.objects.get(pk=row["item_id"]),
                quantity=row["quantity"],
            )

        receipt_quantity = min(
            order_line.produced_quantity,
            max(
                _line_movement_quantity(
                    order_line=order_line,
                    movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
                ),
                Decimal("0.000"),
            ),
        )
        _reverse_finished_good_receipt(order_line=order_line, quantity=receipt_quantity)

    order_line.produced_quantity = Decimal("0.000")
    order_line.status = _line_status_after_open_work_change(order_line=order_line)
    order_line.save(update_fields=["produced_quantity", "status", "updated_at"])
    sync_order_status_from_lines(order=order_line.order)
    return order_line


def _create_shipment_with_unique_number(*, order: ProductionOrder, notes: str = "") -> ProductionShipment:
    for _ in range(5):
        number = generate_shipment_number()
        if ProductionShipment.objects.filter(number=number).exists():
            continue
        try:
            return ProductionShipment.objects.create(
                number=number,
                order=order,
                shipped_at=timezone.now(),
                notes=notes,
            )
        except IntegrityError:
            continue
    raise ValueError("Не удалось сформировать уникальный номер отгрузки.")


def _consume_finished_good_reservation_quantity(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> Warehouse:
    remaining = quantity
    shipment_warehouse = None
    expected_warehouse = _finished_goods_warehouse_for_line(order_line=order_line)
    reservations = (
        StockReservation.objects.select_for_update()
        .filter(
            production_order=order_line.order,
            production_order_line=order_line,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        .select_related("warehouse", "item")
        .order_by("id")
    )
    for reservation in reservations:
        if remaining <= 0:
            break
        if reservation.warehouse_id != expected_warehouse.id:
            raise ValueError(
                f"Для отгрузки нужен резерв готовой продукции на складе {expected_warehouse.code}."
            )
        consume_quantity = min(reservation.quantity, remaining)
        balance = StockBalance.objects.select_for_update().get(
            warehouse=reservation.warehouse,
            item=reservation.item,
        )
        if balance.quantity_on_hand < consume_quantity:
            raise ValueError(
                f"Остаток {reservation.item.name} на складе {reservation.warehouse.code} меньше количества отгрузки."
            )
        quantity_before = balance.quantity_on_hand
        balance.quantity_on_hand -= consume_quantity
        balance.quantity_reserved -= min(balance.quantity_reserved, consume_quantity)
        balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
        InventoryMovement.objects.create(
            warehouse=reservation.warehouse,
            item=reservation.item,
            movement_type=InventoryMovement.MovementType.SHIPMENT,
            quantity=consume_quantity,
            quantity_before=quantity_before,
            quantity_after=balance.quantity_on_hand,
            production_order=order_line.order,
            production_order_line=order_line,
        )
        shipment_warehouse = reservation.warehouse
        remaining -= consume_quantity
        if consume_quantity == reservation.quantity:
            reservation.is_closed = True
            reservation.save(update_fields=["is_closed", "updated_at"])
        else:
            reservation.quantity -= consume_quantity
            reservation.save(update_fields=["quantity", "updated_at"])
    if remaining > 0:
        raise ValueError("Количество отгрузки превышает резерв готовой продукции.")
    return shipment_warehouse or expected_warehouse


def _line_completion_quantity(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal | None,
) -> Decimal:
    remaining_quantity = order_line.planned_quantity - order_line.produced_quantity
    completion_quantity = quantity if quantity is not None else remaining_quantity
    if completion_quantity <= 0 and quantity is None:
        return Decimal("0.000")
    if completion_quantity <= 0:
        raise ValueError("Количество выпуска должно быть больше нуля.")
    if completion_quantity > remaining_quantity:
        raise ValueError("Количество выпуска превышает остаток по строке.")
    return completion_quantity


def _reduce_reservation_quantity(*, reservation: StockReservation, quantity: Decimal) -> None:
    if quantity == reservation.quantity:
        reservation.is_closed = True
        reservation.save(update_fields=["is_closed", "updated_at"])
    else:
        reservation.quantity -= quantity
        reservation.save(update_fields=["quantity", "updated_at"])


def _consume_material_reservations_for_production(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> None:
    if not order_line.specification_id:
        return
    for spec_line in order_line.specification.lines.select_related("component").all():
        remaining = spec_line.quantity * quantity
        reservations = (
            StockReservation.objects.select_for_update()
            .filter(
                production_order=order_line.order,
                production_order_line=order_line,
                item=spec_line.component,
                reservation_type=StockReservation.ReservationType.MATERIAL,
                is_closed=False,
            )
            .select_related("warehouse", "item")
            .order_by("id")
        )
        for reservation in reservations:
            if remaining <= 0:
                break
            consume_quantity = min(reservation.quantity, remaining)
            balance = StockBalance.objects.select_for_update().get(
                warehouse=reservation.warehouse,
                item=reservation.item,
            )
            balance.quantity_on_hand -= consume_quantity
            balance.quantity_reserved -= min(balance.quantity_reserved, consume_quantity)
            balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
            InventoryMovement.objects.create(
                warehouse=reservation.warehouse,
                item=reservation.item,
                movement_type=InventoryMovement.MovementType.PRODUCTION_ISSUE,
                quantity=consume_quantity,
                production_order=order_line.order,
                production_order_line=order_line,
            )
            _reduce_reservation_quantity(reservation=reservation, quantity=consume_quantity)
            remaining -= consume_quantity
        if remaining > 0:
            raise ValueError(f"Недостаточно зарезервированного материала {spec_line.component.name}.")


def _reserve_finished_goods_receipt(
    *,
    order_line: ProductionOrderLine,
    warehouse: Warehouse,
    quantity: Decimal,
) -> None:
    if quantity <= 0:
        return
    balance, _ = StockBalance.objects.select_for_update().get_or_create(
        warehouse=warehouse,
        item=order_line.item,
        defaults={"quantity_on_hand": Decimal("0.000"), "quantity_reserved": Decimal("0.000")},
    )
    balance.quantity_on_hand += quantity
    balance.save(update_fields=["quantity_on_hand", "updated_at"])
    InventoryMovement.objects.create(
        warehouse=warehouse,
        item=order_line.item,
        movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
        quantity=quantity,
        production_order=order_line.order,
        production_order_line=order_line,
    )
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_ORDER:
        reserve_stock(
            warehouse=warehouse,
            item=order_line.item,
            quantity=quantity,
            production_order=order_line.order,
            production_order_line=order_line,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )


def _transfer_finished_good_reservation_quantity_to_gp(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal,
) -> None:
    remaining = quantity
    gp = _gp_warehouse()
    reservations = (
        StockReservation.objects.select_for_update()
        .filter(
            production_order=order_line.order,
            production_order_line=order_line,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        .select_related("warehouse", "item")
        .order_by("id")
    )
    for reservation in reservations:
        if remaining <= 0:
            break
        transfer_quantity = min(reservation.quantity, remaining)
        if reservation.warehouse_id == gp.id:
            remaining -= transfer_quantity
            continue
        source_balance = StockBalance.objects.select_for_update().get(
            warehouse=reservation.warehouse,
            item=reservation.item,
        )
        target_balance, _ = StockBalance.objects.select_for_update().get_or_create(
            warehouse=gp,
            item=reservation.item,
            defaults={"quantity_on_hand": Decimal("0.000"), "quantity_reserved": Decimal("0.000")},
        )
        if source_balance.quantity_on_hand < transfer_quantity:
            raise ValueError("Остаток на складе меньше количества резерва.")
        source_before = source_balance.quantity_on_hand
        target_before = target_balance.quantity_on_hand
        source_balance.quantity_on_hand -= transfer_quantity
        source_balance.quantity_reserved -= min(source_balance.quantity_reserved, transfer_quantity)
        target_balance.quantity_on_hand += transfer_quantity
        target_balance.quantity_reserved += transfer_quantity
        source_balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
        target_balance.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])
        InventoryMovement.objects.create(
            warehouse=reservation.warehouse,
            item=reservation.item,
            movement_type=InventoryMovement.MovementType.TRANSFER_OUT,
            quantity=transfer_quantity,
            quantity_before=source_before,
            quantity_after=source_balance.quantity_on_hand,
            comment="Move reserved material to GP",
            production_order=order_line.order,
            production_order_line=order_line,
        )
        InventoryMovement.objects.create(
            warehouse=gp,
            item=reservation.item,
            movement_type=InventoryMovement.MovementType.TRANSFER_IN,
            quantity=transfer_quantity,
            quantity_before=target_before,
            quantity_after=target_balance.quantity_on_hand,
            comment="Move reserved material to GP",
            production_order=order_line.order,
            production_order_line=order_line,
        )
        if transfer_quantity == reservation.quantity:
            reservation.warehouse = gp
            reservation.save(update_fields=["warehouse", "updated_at"])
        else:
            StockReservation.objects.create(
                warehouse=gp,
                item=reservation.item,
                quantity=transfer_quantity,
                production_order=order_line.order,
                production_order_line=order_line,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            )
            _reduce_reservation_quantity(reservation=reservation, quantity=transfer_quantity)
        remaining -= transfer_quantity
    if remaining > 0:
        raise ValueError("Недостаточно зарезервированного материала для переноса на ГП.")


@transaction.atomic
def ship_order_line(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal | None = None,
    notes: str = "",
) -> ProductionShipment:
    order_line = (
        ProductionOrderLine.objects.select_for_update()
        .select_related("order", "item")
        .get(pk=order_line.pk)
    )
    if order_line.order.production_type == ProductionOrder.ProductionType.TO_STOCK:
        raise ValueError("Строки производства на склад нельзя отгружать клиенту.")
    remaining_quantity = order_line.planned_quantity - order_line.shipped_quantity
    produced_available_quantity = order_line.produced_quantity - order_line.shipped_quantity
    shipment_quantity = quantity if quantity is not None else remaining_quantity
    if shipment_quantity <= 0:
        raise ValueError("Количество отгрузки должно быть больше нуля.")
    if shipment_quantity > remaining_quantity:
        raise ValueError("Количество отгрузки превышает остаток по строке.")
    if shipment_quantity > produced_available_quantity:
        raise ValueError("Количество отгрузки превышает выпущенное количество по строке.")
    if order_line.status not in {
        ProductionOrderLine.Status.PARTIALLY_READY,
        ProductionOrderLine.Status.DONE,
        ProductionOrderLine.Status.PARTIALLY_SHIPPED,
    }:
        raise ValueError("Отгружать можно только готовые строки.")

    shipment_warehouse = _consume_finished_good_reservation_quantity(
        order_line=order_line,
        quantity=shipment_quantity,
    )
    shipment = _create_shipment_with_unique_number(order=order_line.order, notes=notes)
    ProductionShipmentLine.objects.create(
        shipment=shipment,
        order_line=order_line,
        item=order_line.item,
        warehouse=shipment_warehouse,
        quantity=shipment_quantity,
    )
    order_line.shipped_quantity += shipment_quantity
    if order_line.shipped_quantity >= order_line.planned_quantity:
        order_line.status = ProductionOrderLine.Status.SHIPPED
    else:
        order_line.status = ProductionOrderLine.Status.PARTIALLY_SHIPPED
    order_line.save(update_fields=["shipped_quantity", "status", "updated_at"])
    sync_order_status_from_lines(order=order_line.order)
    return shipment


@transaction.atomic
def complete_order_line(
    *,
    order_line: ProductionOrderLine,
    quantity: Decimal | None = None,
) -> ProductionOrderLine:
    completion_quantity = _line_completion_quantity(order_line=order_line, quantity=quantity)
    if completion_quantity <= 0:
        if order_line.status == ProductionOrderLine.Status.PARTIALLY_READY:
            order_line.status = ProductionOrderLine.Status.DONE
            order_line.save(update_fields=["status", "updated_at"])
        return order_line
    if _is_material_line(order_line=order_line):
        _reserve_materials_for_line_shortage(
            order_line=order_line,
            quantity=completion_quantity,
        )
        _transfer_finished_good_reservation_quantity_to_gp(
            order_line=order_line,
            quantity=completion_quantity,
        )
        order_line.produced_quantity += completion_quantity
        order_line.status = (
            ProductionOrderLine.Status.DONE
            if order_line.produced_quantity >= order_line.planned_quantity
            else ProductionOrderLine.Status.PARTIALLY_READY
        )
        order_line.save(update_fields=["produced_quantity", "status", "updated_at"])
        return order_line

    production_quantity = _production_quantity_for_ready(
        order_line=order_line,
        quantity=completion_quantity,
    )
    if production_quantity > 0:
        if _requires_microelectronics_stock(order_line=order_line):
            raise ValueError(
                "Microelectronics items must be produced through microelectronics WIP before they can be marked ready."
            )
        _reserve_materials_for_line_shortage(
            order_line=order_line,
            quantity=production_quantity,
        )
        _consume_material_reservations_for_production(
            order_line=order_line,
            quantity=production_quantity,
        )
        finished_goods_warehouse = _finished_goods_warehouse_for_line(order_line=order_line)
        _reserve_finished_goods_receipt(
            warehouse=finished_goods_warehouse,
            order_line=order_line,
            quantity=production_quantity,
        )
    elif _requires_microelectronics_stock(order_line=order_line):
        _transfer_finished_good_reservation_quantity_to_gp(
            order_line=order_line,
            quantity=completion_quantity,
        )

    order_line.produced_quantity += completion_quantity
    order_line.status = (
        ProductionOrderLine.Status.DONE
        if order_line.produced_quantity >= order_line.planned_quantity
        else ProductionOrderLine.Status.PARTIALLY_READY
    )
    order_line.save(update_fields=["produced_quantity", "status", "updated_at"])
    return order_line


def sync_order_line_from_task(*, task: ProductionTask) -> ProductionOrderLine:
    line = task.order_line
    active_tasks = line.tasks.exclude(status=ProductionTask.Status.CANCELLED)

    if active_tasks.exists() and not active_tasks.exclude(status=ProductionTask.Status.DONE).exists():
        next_status = ProductionOrderLine.Status.DONE
    elif active_tasks.filter(status=ProductionTask.Status.IN_PROGRESS).exists():
        next_status = ProductionOrderLine.Status.IN_PROGRESS
    elif active_tasks.filter(status__in=[ProductionTask.Status.ASSIGNED, ProductionTask.Status.PAUSED]).exists():
        next_status = ProductionOrderLine.Status.ASSIGNED
    else:
        next_status = ProductionOrderLine.Status.NEW

    if line.status != next_status:
        line.status = next_status
        line.save(update_fields=["status", "updated_at"])
    return line
