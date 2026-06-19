from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.accounts.models import User
from apps.common.models import TimestampedModel


class LogisticsTag(TimestampedModel):
    name = models.CharField(max_length=100, unique=True)
    color = models.CharField(max_length=32, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class LogisticsTask(TimestampedModel):
    class Status(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        IN_WORK = "in_work", "In work"
        DELIVERED = "delivered", "Delivered"

    title = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ASSIGNED,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_logistics_tasks",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_logistics_tasks",
    )
    pickup_date = models.DateField()
    address_text = models.TextField(blank=True)
    contact_text = models.CharField(max_length=255, blank=True)
    tag = models.CharField(max_length=64, blank=True)
    notes = models.TextField(blank=True)
    purchase_request = models.OneToOneField(
        "purchasing.PurchaseRequest",
        on_delete=models.CASCADE,
        related_name="logistics_task",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["pickup_date", "created_at"]

    @property
    def is_overdue(self):
        return self.pickup_date < timezone.localdate() and self.status != self.Status.DELIVERED

    def clean(self):
        super().clean()
        if self.assignee_id is not None and not self.assignee.has_role(User.ROLE_LOGISTICS):
            raise ValidationError({"assignee": "Assignee must have the logistics role."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class LogisticsTaskEvent(TimestampedModel):
    class EventType(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        STATUS_CHANGED = "status_changed", "Status changed"

    logistics_task = models.ForeignKey(
        LogisticsTask,
        on_delete=models.CASCADE,
        related_name="events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logistics_task_events",
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    summary = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["created_at", "id"]

    @property
    def actor_username(self):
        return self.actor.username if self.actor_id else ""

    def __str__(self):
        return f"{self.logistics_task_id}: {self.event_type}"
