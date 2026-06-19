from django.db import models

from apps.bom.models import Specification
from apps.common.models import TimestampedModel


class Operation(TimestampedModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    department = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.code} - {self.name}"


class RoutingStep(TimestampedModel):
    specification = models.ForeignKey(
        Specification,
        on_delete=models.CASCADE,
        related_name="routing_steps",
    )
    step_no = models.PositiveIntegerField()
    operation = models.ForeignKey(
        Operation,
        on_delete=models.PROTECT,
        related_name="routing_steps",
    )
    planned_minutes = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["specification", "step_no"],
                name="operations_routingstep_unique_specification_step_no",
            )
        ]
