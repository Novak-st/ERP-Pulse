from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.catalog.models import Item
from apps.common.models import TimestampedModel
from apps.warehouses.models import Warehouse


class StockBalance(TimestampedModel):
    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="stock_balances",
    )
    item = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name="stock_balances",
    )
    quantity_on_hand = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    quantity_reserved = models.DecimalField(max_digits=14, decimal_places=3, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "item"],
                name="inventory_stockbalance_unique_warehouse_item",
            )
        ]

    @property
    def quantity_available(self):
        return self.quantity_on_hand - self.quantity_reserved


class InventoryMovement(TimestampedModel):
    class MovementType(models.TextChoices):
        RECEIPT = "receipt", "Receipt"
        ADJUSTMENT = "adjustment", "Adjustment"
        RESERVE = "reserve", "Reserve"
        CANCEL_RESERVE = "cancel_reserve", "Cancel reserve"
        PRODUCTION_ISSUE = "production_issue", "Production issue"
        PRODUCTION_RECEIPT = "production_receipt", "Production receipt"
        SHIPMENT = "shipment", "Shipment"
        TRANSFER_OUT = "transfer_out", "Transfer out"
        TRANSFER_IN = "transfer_in", "Transfer in"

    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="inventory_movements",
    )
    item = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name="inventory_movements",
    )
    movement_type = models.CharField(max_length=32, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("0"))
    quantity_before = models.DecimalField(
        max_digits=14, decimal_places=3, null=True, blank=True
    )
    quantity_after = models.DecimalField(
        max_digits=14, decimal_places=3, null=True, blank=True
    )
    comment = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_movements",
    )
    production_order = models.ForeignKey(
        "production.ProductionOrder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_movements",
    )
    production_order_line = models.ForeignKey(
        "production.ProductionOrderLine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_movements",
    )
    purchase_request_line = models.ForeignKey(
        "purchasing.PurchaseRequestLine",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_movements",
    )


class StockReservation(TimestampedModel):
    class ReservationType(models.TextChoices):
        MATERIAL = "material", "Material"
        FINISHED_GOOD = "finished_good", "Finished good"

    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="stock_reservations",
    )
    item = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name="stock_reservations",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    production_order = models.ForeignKey(
        "production.ProductionOrder",
        on_delete=models.CASCADE,
        related_name="stock_reservations",
        null=True,
        blank=True,
    )
    production_order_line = models.ForeignKey(
        "production.ProductionOrderLine",
        on_delete=models.CASCADE,
        related_name="stock_reservations",
        null=True,
        blank=True,
    )
    reservation_type = models.CharField(
        max_length=20,
        choices=ReservationType.choices,
        default=ReservationType.MATERIAL,
    )
    is_closed = models.BooleanField(default=False)
