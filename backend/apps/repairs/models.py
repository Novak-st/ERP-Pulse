from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.accounts.models import User
from apps.common.models import FileAttachment, TimestampedModel


class RepairRequest(TimestampedModel):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        DIAGNOSTICS = "diagnostics", "Diagnostics"
        WAITING_SALES_DECISION = "waiting_sales_decision", "Waiting sales decision"
        AWAITING_CUSTOMER_APPROVAL = (
            "awaiting_customer_approval",
            "Awaiting customer approval",
        )
        REPAIR_APPROVED = "repair_approved", "Repair approved"
        IN_REPAIR = "in_repair", "In repair"
        READY_FOR_PICKUP = "ready_for_pickup", "Ready for pickup"
        COMPLETED = "completed", "Completed"
        SHIPPED = "shipped", "Shipped"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=32, unique=True, blank=True)
    display_number = models.CharField(max_length=64, blank=True, db_index=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.RECEIVED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_repair_requests",
    )
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="accepted_repair_requests",
    )
    received_at = models.DateTimeField(default=timezone.now)
    client_name = models.CharField(max_length=255)
    client_contact = models.CharField(max_length=255, blank=True)
    sales_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sales_repair_requests",
        null=True,
        blank=True,
    )
    notes = models.TextField(blank=True)
    cancellation_reason = models.TextField(blank=True)
    attachments = GenericRelation(
        FileAttachment,
        content_type_field="target_content_type",
        object_id_field="object_id",
        related_query_name="repair_requests",
    )

    class Meta:
        ordering = ["-received_at", "-created_at"]

    def clean(self):
        super().clean()
        if self.sales_assignee_id and not self.sales_assignee.has_role(User.ROLE_SALES):
            raise ValidationError(
                {"sales_assignee": "Sales assignee must have the sales role."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        if self.pk or self.number:
            return super().save(*args, **kwargs)
        super().save(*args, **kwargs)
        self.number = f"RR-{self.pk:06d}"
        return super().save(update_fields=["number", "updated_at"])

    def __str__(self):
        return self.number or f"Repair request {self.pk}"


class RepairRequestLine(TimestampedModel):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        DIAGNOSTICS = "diagnostics", "Diagnostics"
        WARRANTY_REPAIR = "warranty_repair", "Warranty repair"
        WAITING_SALES_DECISION = "waiting_sales_decision", "Waiting sales decision"
        APPROVED_REPAIR = "approved_repair", "Approved repair"
        REPAIRING = "repairing", "Repairing"
        REPAIRED = "repaired", "Repaired"
        RETURN_UNREPAIRED = "return_unrepaired", "Return unrepaired"
        RETURNED = "returned", "Returned"
        CANCELLED = "cancelled", "Cancelled"

    class WarrantyStatus(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        WARRANTY = "warranty", "Warranty"
        NON_WARRANTY = "non_warranty", "Non warranty"

    class CustomerDecision(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        REPAIR = "repair", "Repair"
        RETURN_UNREPAIRED = "return_unrepaired", "Return unrepaired"

    repair_request = models.ForeignKey(
        RepairRequest,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    line_no = models.PositiveIntegerField()
    item = models.ForeignKey(
        "catalog.Item",
        on_delete=models.PROTECT,
        related_name="repair_lines",
        null=True,
        blank=True,
    )
    equipment_name = models.CharField(max_length=255, blank=True)
    model_text = models.CharField(max_length=255, blank=True)
    serial_number = models.CharField(max_length=255, blank=True)
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=Decimal("1.000"))
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.RECEIVED)
    warranty_status = models.CharField(
        max_length=20,
        choices=WarrantyStatus.choices,
        default=WarrantyStatus.UNKNOWN,
    )
    received_condition = models.TextField(blank=True)
    customer_issue = models.TextField(blank=True)
    diagnostics_result = models.TextField(blank=True)
    failure_reason = models.TextField(blank=True)
    customer_decision = models.CharField(
        max_length=32,
        choices=CustomerDecision.choices,
        default=CustomerDecision.UNKNOWN,
    )
    notes = models.TextField(blank=True)
    attachments = GenericRelation(
        FileAttachment,
        content_type_field="target_content_type",
        object_id_field="object_id",
        related_query_name="repair_lines",
    )

    class Meta:
        ordering = ["line_no", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["repair_request", "line_no"],
                name="repair_line_unique_request_line_no",
            ),
            models.CheckConstraint(
                condition=models.Q(line_no__gt=0),
                name="repair_line_line_no_gt_0",
            ),
        ]

    @property
    def equipment_label(self):
        if self.item_id:
            return self.item.name
        return self.equipment_name

    def clean(self):
        super().clean()
        if self.line_no is not None and self.line_no <= 0:
            raise ValidationError({"line_no": "Line number must be positive."})
        if self.quantity is not None and self.quantity <= 0:
            raise ValidationError({"quantity": "Quantity must be positive."})
        if self.item_id is None and not self.equipment_name.strip():
            raise ValidationError(
                {"equipment_name": "Equipment name is required when item is empty."}
            )
        if (
            self.warranty_status == self.WarrantyStatus.NON_WARRANTY
            and self.status == self.Status.WAITING_SALES_DECISION
            and not self.failure_reason.strip()
        ):
            raise ValidationError(
                {"failure_reason": "Failure reason is required before sales handoff."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.repair_request} line {self.line_no}"


class RepairUnit(TimestampedModel):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        DIAGNOSTICS = "diagnostics", "Diagnostics"
        WAITING_SALES_DECISION = "waiting_sales_decision", "Waiting sales decision"
        APPROVED_REPAIR = "approved_repair", "Approved repair"
        REPAIRING = "repairing", "Repairing"
        REPAIRED = "repaired", "Repaired"
        RETURN_UNREPAIRED = "return_unrepaired", "Return unrepaired"
        RETURNED = "returned", "Returned"
        CANCELLED = "cancelled", "Cancelled"

    class WarrantyStatus(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        WARRANTY = "warranty", "Warranty"
        NON_WARRANTY = "non_warranty", "Non warranty"

    class CustomerDecision(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        REPAIR = "repair", "Repair"
        RETURN_UNREPAIRED = "return_unrepaired", "Return unrepaired"

    repair_line = models.ForeignKey(
        RepairRequestLine,
        on_delete=models.CASCADE,
        related_name="units",
    )
    unit_no = models.PositiveIntegerField()
    number = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.RECEIVED)
    defect_description = models.TextField(blank=True)
    failure_reason = models.TextField(blank=True)
    repair_recommendation = models.TextField(blank=True)
    warranty_status = models.CharField(
        max_length=20,
        choices=WarrantyStatus.choices,
        default=WarrantyStatus.UNKNOWN,
    )
    customer_decision = models.CharField(
        max_length=32,
        choices=CustomerDecision.choices,
        default=CustomerDecision.UNKNOWN,
    )
    sales_decision_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["unit_no", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["repair_line", "unit_no"],
                name="repair_unit_unique_line_unit_no",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_no__gt=0),
                name="repair_unit_unit_no_gt_0",
            ),
        ]

    @property
    def is_diagnostics_complete(self):
        return all(
            [
                self.defect_description.strip(),
                self.failure_reason.strip(),
                self.repair_recommendation.strip(),
                self.warranty_status != self.WarrantyStatus.UNKNOWN,
            ]
        )

    def clean(self):
        super().clean()
        if self.unit_no is not None and self.unit_no <= 0:
            raise ValidationError({"unit_no": "Unit number must be positive."})
        if not self.number.strip():
            raise ValidationError({"number": "Unit visible number is required."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.number


class RepairTask(TimestampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        PAUSED = "paused", "Paused"
        DONE = "done", "Done"
        CANCELLED = "cancelled", "Cancelled"

    repair_line = models.ForeignKey(
        RepairRequestLine,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="repair_tasks",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ASSIGNED)
    planned_start_at = models.DateTimeField(null=True, blank=True)
    planned_finish_at = models.DateTimeField(null=True, blank=True)
    actual_start_at = models.DateTimeField(null=True, blank=True)
    actual_finish_at = models.DateTimeField(null=True, blank=True)
    planned_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("1.000"),
    )
    actual_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    result = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at", "id"]

    def clean(self):
        super().clean()
        if self.assignee_id and not self.assignee.has_role(User.ROLE_EMPLOYEE):
            raise ValidationError(
                {"assignee": "Repair task assignee must be an employee user."}
            )
        if self.planned_quantity is not None and self.planned_quantity <= 0:
            raise ValidationError({"planned_quantity": "Planned quantity must be positive."})
        if self.actual_quantity is not None and self.actual_quantity < 0:
            raise ValidationError({"actual_quantity": "Actual quantity cannot be negative."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.repair_line} task {self.pk}"


class RepairTaskExecution(TimestampedModel):
    task = models.ForeignKey(RepairTask, on_delete=models.CASCADE, related_name="executions")
    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="repair_task_executions",
    )
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    result = models.CharField(max_length=255, blank=True)
    quantity_done = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    comment = models.TextField(blank=True)

    def clean(self):
        super().clean()
        if self.employee_id and not self.employee.has_role(User.ROLE_EMPLOYEE):
            raise ValidationError(
                {"employee": "Repair execution employee must be an employee user."}
            )
        if self.finished_at and self.started_at and self.finished_at < self.started_at:
            raise ValidationError(
                {"finished_at": "Finished time cannot be earlier than started time."}
            )
        if self.quantity_done is not None and self.quantity_done < 0:
            raise ValidationError({"quantity_done": "Quantity done cannot be negative."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class RepairRequestEvent(TimestampedModel):
    class EventType(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        STATUS_CHANGED = "status_changed", "Status changed"
        LINE_ADDED = "line_added", "Line added"
        LINE_UPDATED = "line_updated", "Line updated"
        DIAGNOSTICS_RECORDED = "diagnostics_recorded", "Diagnostics recorded"
        DIAGNOSTICS_ACT_GENERATED = (
            "diagnostics_act_generated",
            "Diagnostics act generated",
        )
        SENT_TO_SALES = "sent_to_sales", "Sent to sales"
        CUSTOMER_APPROVAL_REQUESTED = (
            "customer_approval_requested",
            "Customer approval requested",
        )
        SALES_DECISION_RECORDED = "sales_decision_recorded", "Sales decision recorded"
        REPAIR_TASK_CREATED = "repair_task_created", "Repair task created"
        REPAIR_TASK_STATUS_CHANGED = (
            "repair_task_status_changed",
            "Repair task status changed",
        )
        READY_FOR_PICKUP = "ready_for_pickup", "Ready for pickup"
        SHIPPED = "shipped", "Shipped"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    repair_request = models.ForeignKey(
        RepairRequest,
        on_delete=models.CASCADE,
        related_name="events",
    )
    repair_line = models.ForeignKey(
        RepairRequestLine,
        on_delete=models.CASCADE,
        related_name="events",
        null=True,
        blank=True,
    )
    repair_task = models.ForeignKey(
        RepairTask,
        on_delete=models.CASCADE,
        related_name="events",
        null=True,
        blank=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="repair_request_events",
    )
    actor_username = models.CharField(max_length=150, blank=True)
    event_type = models.CharField(max_length=40, choices=EventType.choices)
    summary = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def clean(self):
        super().clean()
        if (
            self.repair_line_id
            and self.repair_request_id
            and self.repair_line.repair_request_id != self.repair_request_id
        ):
            raise ValidationError(
                {"repair_line": "Repair line must belong to the repair request."}
            )
        if (
            self.repair_task_id
            and self.repair_request_id
            and self.repair_task.repair_line.repair_request_id != self.repair_request_id
        ):
            raise ValidationError(
                {"repair_task": "Repair task must belong to the repair request."}
            )
        if (
            self.repair_line_id
            and self.repair_task_id
            and self.repair_task.repair_line_id != self.repair_line_id
        ):
            raise ValidationError(
                {"repair_task": "Repair task must belong to the repair line."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.repair_request} event {self.event_type}"
