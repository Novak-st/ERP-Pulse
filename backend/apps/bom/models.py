from decimal import Decimal

from django.db import models

from apps.catalog.models import Item, UnitOfMeasure
from apps.common.models import TimestampedModel


class Specification(TimestampedModel):
    code = models.CharField(max_length=50, unique=True)
    product = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name="specifications",
    )
    version = models.CharField(max_length=30)
    is_active = models.BooleanField(default=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product", "version"],
                name="bom_specification_unique_product_version",
            )
        ]

    def __str__(self):
        return self.code


class SpecificationLine(TimestampedModel):
    class ComponentType(models.TextChoices):
        MATERIAL = "material", "Material"
        SEMI_FINISHED = "semi_finished", "Semi-finished"
        PRODUCT = "product", "Product"

    specification = models.ForeignKey(
        Specification,
        on_delete=models.CASCADE,
        related_name="lines",
    )
    line_no = models.PositiveIntegerField()
    component = models.ForeignKey(
        Item,
        on_delete=models.PROTECT,
        related_name="specification_lines",
    )
    quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    unit = models.ForeignKey(
        UnitOfMeasure,
        on_delete=models.PROTECT,
        related_name="specification_lines",
        null=True,
        blank=True,
    )
    component_type = models.CharField(
        max_length=20,
        choices=ComponentType.choices,
        default=ComponentType.MATERIAL,
    )
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["specification", "line_no"],
                name="bom_specificationline_unique_specification_line_no",
            )
        ]

    def save(self, *args, **kwargs):
        if self.unit_id is None and self.component_id is not None:
            self.unit = self.component.base_unit
        return super().save(*args, **kwargs)
