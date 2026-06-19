from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.core.exceptions import ValidationError
from django.db import models

from apps.accounts.models import User
from apps.common.models import FileAttachment
from apps.common.models import TimestampedModel
from apps.operations.models import Operation, RoutingStep
from apps.production.models import ProductionOrder, ProductionOrderLine


def is_production_participant(user):
    return user.has_role(User.ROLE_EMPLOYEE) or user.has_role(User.ROLE_DISPATCHER)


class ProductionTask(TimestampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        PAUSED = "paused", "Paused"
        DONE = "done", "Done"
        CANCELLED = "cancelled", "Cancelled"

    order = models.ForeignKey(
        ProductionOrder,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    order_line = models.ForeignKey(
        ProductionOrderLine,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    routing_step = models.ForeignKey(
        RoutingStep,
        on_delete=models.PROTECT,
        related_name="tasks",
    )
    operation = models.ForeignKey(
        Operation,
        on_delete=models.PROTECT,
        related_name="tasks",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="production_tasks",
        null=True,
        blank=True,
    )
    department = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
    )
    priority = models.PositiveIntegerField(default=100)
    planned_start_at = models.DateTimeField(null=True, blank=True)
    planned_finish_at = models.DateTimeField(null=True, blank=True)
    actual_start_at = models.DateTimeField(null=True, blank=True)
    actual_finish_at = models.DateTimeField(null=True, blank=True)
    planned_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    actual_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    notes = models.TextField(blank=True)

    def clean(self):
        super().clean()
        if self.assignee_id is not None and not is_production_participant(self.assignee):
            raise ValidationError(
                {"assignee": "Production task assignee must be an employee or dispatcher user."}
            )
        if (
            self.order_id is not None
            and self.order_line_id is not None
            and self.order_line.order_id != self.order_id
        ):
            raise ValidationError(
                {"order_line": "Order line must belong to the selected order."}
            )
        if (
            self.order_line_id is not None
            and self.routing_step_id is not None
            and self.order_line.specification_id != self.routing_step.specification_id
        ):
            raise ValidationError(
                {
                    "routing_step": (
                        "Routing step specification must match order line specification."
                    )
                }
            )
        if (
            self.operation_id is not None
            and self.routing_step_id is not None
            and self.routing_step.operation_id != self.operation_id
        ):
            raise ValidationError(
                {"operation": "Operation must match the selected routing step."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class TaskExecution(TimestampedModel):
    task = models.ForeignKey(
        ProductionTask,
        on_delete=models.CASCADE,
        related_name="executions",
    )
    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="task_executions",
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
        if self.employee_id is not None and not is_production_participant(self.employee):
            raise ValidationError(
                {"employee": "Task execution employee must be an employee or dispatcher user."}
            )
        if (
            self.finished_at is not None
            and self.started_at is not None
            and self.finished_at < self.started_at
        ):
            raise ValidationError(
                {"finished_at": "Finished time cannot be earlier than started time."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class SoftwareDevelopmentTask(TimestampedModel):
    class Status(models.TextChoices):
        NEW = "new", "New"
        IN_WORK = "in_work", "In work"
        DONE = "done", "Done"

    order = models.ForeignKey(
        ProductionOrder,
        on_delete=models.CASCADE,
        related_name="software_tasks",
    )
    order_line = models.ForeignKey(
        ProductionOrderLine,
        on_delete=models.SET_NULL,
        related_name="software_tasks",
        null=True,
        blank=True,
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_development_tasks",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_development_tasks_created",
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
    )
    due_date = models.DateField(null=True, blank=True)
    actual_start_at = models.DateTimeField(null=True, blank=True)
    actual_finish_at = models.DateTimeField(null=True, blank=True)
    power_supply = models.CharField(max_length=255, blank=True)
    battery_voltage = models.CharField(max_length=255, blank=True)
    battery_capacity = models.CharField(max_length=255, blank=True)
    controller = models.CharField(max_length=255, blank=True)
    channel_1 = models.CharField(max_length=255, blank=True)
    channel_1_pwm = models.CharField(max_length=255, blank=True)
    channel_2 = models.CharField(max_length=255, blank=True)
    channel_2_pwm = models.CharField(max_length=255, blank=True)
    expansion_module = models.CharField(max_length=255, blank=True)
    extra_channel_1 = models.CharField(max_length=255, blank=True)
    extra_channel_1_pwm = models.CharField(max_length=255, blank=True)
    extra_channel_2 = models.CharField(max_length=255, blank=True)
    extra_channel_2_pwm = models.CharField(max_length=255, blank=True)
    extra_channel_3 = models.CharField(max_length=255, blank=True)
    extra_channel_3_pwm = models.CharField(max_length=255, blank=True)
    has_rm = models.BooleanField(default=False)
    has_telemetry = models.BooleanField(default=False)
    request_comment = models.TextField(blank=True)
    software_version = models.CharField(max_length=120, blank=True)
    result_link = models.URLField(blank=True)
    result_comment = models.TextField(blank=True)
    attachments = GenericRelation(
        FileAttachment,
        content_type_field="target_content_type",
        object_id_field="object_id",
        related_query_name="software_development_task",
    )

    class Meta:
        ordering = ["status", "due_date", "created_at", "id"]

    def clean(self):
        super().clean()
        if self.assignee_id is not None and not is_production_participant(self.assignee):
            raise ValidationError(
                {"assignee": "Software task assignee must be an employee or dispatcher user."}
            )
        if (
            self.order_id is not None
            and self.order_line_id is not None
            and self.order_line.order_id != self.order_id
        ):
            raise ValidationError(
                {"order_line": "Order line must belong to the selected order."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
