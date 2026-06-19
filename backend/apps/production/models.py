from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.bom.models import Specification
from apps.catalog.models import Item, UnitOfMeasure
from apps.common.models import TimestampedModel
from apps.warehouses.models import Warehouse


class MicroelectronicsTag(TimestampedModel):
    name = models.CharField(max_length=100, unique=True)
    color = models.CharField(max_length=32, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class ProductionOrder(TimestampedModel):
    class AvailabilityStatus(models.TextChoices):
        NOT_CHECKED = "not_checked", "Not checked"
        NO_LINES = "no_lines", "No lines"
        AVAILABLE = "available", "Available"
        SHORTAGE = "shortage", "Shortage"

    class ProductionType(models.TextChoices):
        TO_ORDER = "to_order", "To order"
        TO_STOCK = "to_stock", "To stock"

    class ProductionArea(models.TextChoices):
        GENERAL = "general", "General"
        MICROELECTRONICS = "microelectronics", "Microelectronics"

    class Status(models.TextChoices):
        NEW = "new", "New"
        IN_WORK = "in_work", "In work"
        READY = "ready", "Ready"
        PARTIALLY_SHIPPED = "partially_shipped", "Partially shipped"
        SHIPPED = "shipped", "Shipped"

    number = models.CharField(max_length=50, unique=True)
    customer_order_number = models.CharField(max_length=50, blank=True)
    customer_name = models.CharField(max_length=255, blank=True)
    company = models.CharField(max_length=100, blank=True)
    delivery = models.CharField(max_length=100, blank=True)
    responsible = models.CharField(max_length=100, blank=True)
    packaging = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
    )
    production_type = models.CharField(
        max_length=20,
        choices=ProductionType.choices,
        default=ProductionType.TO_ORDER,
    )
    production_area = models.CharField(
        max_length=32,
        choices=ProductionArea.choices,
        default=ProductionArea.GENERAL,
    )
    pcb_revision = models.CharField(max_length=80, blank=True)
    firmware_version = models.CharField(max_length=80, blank=True)
    defect_notes = models.TextField(blank=True)
    microelectronics_tags = models.ManyToManyField(
        MicroelectronicsTag,
        related_name="production_orders",
        blank=True,
    )
    planned_start_at = models.DateTimeField(null=True, blank=True)
    planned_finish_at = models.DateTimeField(null=True, blank=True)
    actual_start_at = models.DateTimeField(null=True, blank=True)
    actual_finish_at = models.DateTimeField(null=True, blank=True)
    actual_shipped_at = models.DateTimeField(null=True, blank=True)
    places_count = models.PositiveIntegerField(null=True, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="production_orders_authored",
        null=True,
        blank=True,
    )
    source_order = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        related_name="derived_stock_orders",
        null=True,
        blank=True,
    )
    source_order_line = models.ForeignKey(
        "production.ProductionOrderLine",
        on_delete=models.SET_NULL,
        related_name="derived_stock_orders",
        null=True,
        blank=True,
    )
    source_component = models.ForeignKey(
        Item,
        on_delete=models.SET_NULL,
        related_name="source_production_orders",
        null=True,
        blank=True,
    )
    source_shortage_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    availability_status = models.CharField(
        max_length=20,
        choices=AvailabilityStatus.choices,
        default=AvailabilityStatus.NOT_CHECKED,
    )
    availability_checked_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)

    def __str__(self):
        return self.number


class ProductionOrderLine(TimestampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        PARTIALLY_READY = "partially_ready", "Partially ready"
        DONE = "done", "Done"
        PARTIALLY_SHIPPED = "partially_shipped", "Partially shipped"
        SHIPPED = "shipped", "Shipped"

    order = models.ForeignKey(
        ProductionOrder,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    line_no = models.PositiveIntegerField()
    item = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name="production_order_lines",
    )
    specification = models.ForeignKey(
        Specification,
        on_delete=models.PROTECT,
        related_name="production_order_lines",
        null=True,
        blank=True,
    )
    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="production_order_lines",
    )
    planned_quantity = models.DecimalField(max_digits=14, decimal_places=3)
    sale_price = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    produced_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    scrapped_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    shipped_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    unit = models.ForeignKey(
        UnitOfMeasure,
        on_delete=models.PROTECT,
        related_name="production_order_lines",
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
    )
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "line_no"],
                name="production_orderline_unique_order_line_no",
            )
        ]

    def save(self, *args, **kwargs):
        if self.unit_id is None and self.item_id is not None:
            self.unit = self.item.base_unit
        return super().save(*args, **kwargs)


class MicroelectronicsWipMovement(TimestampedModel):
    class Stage(models.TextChoices):
        PLAN = "plan", "Plan"
        SMT = "smt", "SMT"
        MANUAL_ASSEMBLY = "manual_assembly", "Manual assembly"
        FLASHING = "flashing", "Flashing"
        QC = "qc", "QC"
        READY_FOR_STOCK = "ready_for_stock", "Ready for stock"
        REWORK = "rework", "Rework"
        SCRAP = "scrap", "Scrap"
        STOCK = "stock", "Stock"

    order = models.ForeignKey(
        ProductionOrder,
        on_delete=models.CASCADE,
        related_name="microelectronics_wip_movements",
    )
    order_line = models.ForeignKey(
        ProductionOrderLine,
        on_delete=models.CASCADE,
        related_name="microelectronics_wip_movements",
    )
    source_stage = models.CharField(max_length=32, choices=Stage.choices)
    target_stage = models.CharField(max_length=32, choices=Stage.choices)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="microelectronics_wip_movements",
        null=True,
        blank=True,
    )
    comment = models.TextField(blank=True)
    defect_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(quantity__gt=0),
                name="production_microelectronics_wip_quantity_positive",
            ),
            models.UniqueConstraint(
                fields=["order_line"],
                condition=models.Q(source_stage="plan"),
                name="production_microelectronics_wip_unique_start",
            ),
        ]


class MicroelectronicsStageAssignment(TimestampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CLOSED = "closed", "Closed"

    order = models.ForeignKey(
        ProductionOrder,
        on_delete=models.CASCADE,
        related_name="microelectronics_stage_assignments",
    )
    order_line = models.ForeignKey(
        ProductionOrderLine,
        on_delete=models.CASCADE,
        related_name="microelectronics_stage_assignments",
    )
    movement = models.ForeignKey(
        MicroelectronicsWipMovement,
        on_delete=models.CASCADE,
        related_name="stage_assignments",
        null=True,
        blank=True,
    )
    stage = models.CharField(max_length=32, choices=MicroelectronicsWipMovement.Stage.choices)
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    assignees = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="microelectronics_stage_assignments",
        blank=True,
    )
    comment = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(quantity__gte=0),
                name="production_microelectronics_assignment_quantity_nonnegative",
            ),
        ]


class ProductionShipment(TimestampedModel):
    class Status(models.TextChoices):
        POSTED = "posted", "Posted"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=50, unique=True)
    order = models.ForeignKey(
        ProductionOrder,
        on_delete=models.PROTECT,
        related_name="shipments",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.POSTED,
    )
    shipped_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    def __str__(self):
        return self.number


class ProductionShipmentLine(TimestampedModel):
    shipment = models.ForeignKey(
        ProductionShipment,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    order_line = models.ForeignKey(
        ProductionOrderLine,
        on_delete=models.PROTECT,
        related_name="shipment_lines",
    )
    item = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name="production_shipment_lines",
    )
    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="production_shipment_lines",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["shipment", "order_line"],
                name="production_shipmentline_unique_shipment_order_line",
            )
        ]
