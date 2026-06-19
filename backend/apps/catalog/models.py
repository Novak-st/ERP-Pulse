from django.db import models
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.contrib.contenttypes.fields import GenericRelation

from apps.common.models import FileAttachment, TimestampedModel


class UnitOfMeasure(TimestampedModel):
    name = models.CharField(max_length=100, unique=True)
    symbol = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return self.symbol


class ItemCategory(TimestampedModel):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name


class Item(TimestampedModel):
    class ItemType(models.TextChoices):
        MATERIAL = "material", "Material"
        SEMI_FINISHED = "semi_finished", "Semi-finished"
        PRODUCT = "product", "Product"

    sku = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=255)
    item_type = models.CharField(
        max_length=20,
        choices=ItemType.choices,
        default=ItemType.MATERIAL,
    )
    purchase_price = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    minimum_stock_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    minimum_production_quantity = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0.000"),
    )
    produced_in_microelectronics = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")
    category = models.ForeignKey(
        ItemCategory,
        on_delete=models.PROTECT,
        related_name="items",
    )
    attachments = GenericRelation(
        FileAttachment,
        content_type_field="target_content_type",
        object_id_field="object_id",
        related_query_name="catalog_item",
    )
    base_unit = models.ForeignKey(
        UnitOfMeasure,
        on_delete=models.PROTECT,
        related_name="items",
    )

    def clean(self):
        super().clean()
        if self.item_type == self.ItemType.MATERIAL and self.produced_in_microelectronics:
            raise ValidationError(
                {
                    "produced_in_microelectronics": (
                        "Material items cannot be produced in microelectronics."
                    )
                }
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.sku} - {self.name}"
