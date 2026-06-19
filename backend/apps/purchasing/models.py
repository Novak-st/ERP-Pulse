from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.contrib.contenttypes.fields import GenericRelation
from django.db import models

from apps.catalog.models import Item
from apps.common.models import FileAttachment, TimestampedModel
from apps.warehouses.models import Warehouse


class PurchaseTag(TimestampedModel):
    name = models.CharField(max_length=100, unique=True)
    color = models.CharField(max_length=32, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class PurchaseRequest(TimestampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        PROCESSING = "processing", "Processing"
        IN_WORK = "in_work", "In work"
        DELIVERY = "delivery", "Delivery"
        PICKUP = "pickup", "Pickup"
        RECEIVED = "received", "Received"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=32, unique=True, blank=True)
    title = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_purchase_requests",
    )
    assignees = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="assigned_purchase_requests",
        blank=True,
    )
    tags = models.ManyToManyField(PurchaseTag, related_name="purchase_requests", blank=True)
    due_date = models.DateField(null=True, blank=True)
    supplier_text = models.CharField(max_length=255, blank=True)
    pickup_address_text = models.TextField(blank=True)
    contact_text = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    cancellation_reason = models.TextField(blank=True)
    attachments = GenericRelation(
        FileAttachment,
        content_type_field="target_content_type",
        object_id_field="object_id",
        related_query_name="purchase_requests",
    )

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_fully_received(self):
        lines = list(self.lines.order_by("id"))
        return bool(lines) and all(line.is_fully_received for line in lines)

    def refresh_receipt_status(self):
        if self.status == self.Status.CANCELLED:
            return
        self._prefetched_objects_cache = {}
        if self.is_fully_received:
            self.status = self.Status.CLOSED
        elif self.lines.filter(received_quantity__gt=Decimal("0.000")).exists():
            self.status = self.Status.RECEIVED
        self.save(update_fields=["status", "updated_at"])

    def save(self, *args, **kwargs):
        if self.pk or self.number:
            return super().save(*args, **kwargs)
        super().save(*args, **kwargs)
        self.number = f"PR-{self.pk:06d}"
        return super().save(update_fields=["number", "updated_at"])

    def __str__(self):
        return self.title or self.number or f"Purchase request {self.pk}"


class PurchaseRequestLine(TimestampedModel):
    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="purchase_lines")
    warehouse = models.ForeignKey(
        Warehouse,
        on_delete=models.PROTECT,
        related_name="purchase_lines",
    )
    ordered_quantity = models.DecimalField(max_digits=14, decimal_places=3)
    received_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["id"]

    @property
    def remaining_quantity(self):
        return self.ordered_quantity - self.received_quantity

    @property
    def is_fully_received(self):
        return self.received_quantity >= self.ordered_quantity

    def clean(self):
        super().clean()
        if self.ordered_quantity <= 0:
            raise ValidationError({"ordered_quantity": "Ordered quantity must be positive."})
        if self.received_quantity < 0:
            raise ValidationError({"received_quantity": "Received quantity cannot be negative."})
        if self.received_quantity > self.ordered_quantity:
            raise ValidationError(
                {"received_quantity": "Received quantity cannot exceed ordered quantity."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.purchase_request} - {self.item}"


class PurchaseRequestEvent(TimestampedModel):
    class EventType(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        STATUS_CHANGED = "status_changed", "Status changed"
        RECEIPT_CONFIRMED = "receipt_confirmed", "Receipt confirmed"
        LOGISTICS_TASK_CREATED = "logistics_task_created", "Logistics task created"
        LOGISTICS_STATUS_CHANGED = "logistics_status_changed", "Logistics status changed"

    purchase_request = models.ForeignKey(
        PurchaseRequest,
        on_delete=models.CASCADE,
        related_name="events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_request_events",
    )
    actor_username = models.CharField(max_length=150, blank=True)
    event_type = models.CharField(max_length=40, choices=EventType.choices)
    summary = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.purchase_request} event {self.event_type}"
