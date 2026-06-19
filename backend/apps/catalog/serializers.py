from rest_framework import serializers
from django.core.exceptions import ValidationError as DjangoValidationError

from apps.bom.models import SpecificationLine
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure


class UnitOfMeasureSerializer(serializers.ModelSerializer):
    class Meta:
        model = UnitOfMeasure
        fields = ["id", "name", "symbol", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class ItemCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemCategory
        fields = ["id", "name", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class ItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    base_unit_symbol = serializers.CharField(source="base_unit.symbol", read_only=True)

    class Meta:
        model = Item
        fields = [
            "id",
            "sku",
            "name",
            "item_type",
            "purchase_price",
            "minimum_stock_quantity",
            "minimum_production_quantity",
            "produced_in_microelectronics",
            "notes",
            "category",
            "category_name",
            "base_unit",
            "base_unit_symbol",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, attrs):
        item = self.instance or Item()
        for field, value in attrs.items():
            setattr(item, field, value)

        try:
            item.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc

        return attrs


class ItemWhereUsedSerializer(serializers.ModelSerializer):
    specification = serializers.IntegerField(source="specification.id", read_only=True)
    specification_code = serializers.CharField(source="specification.code", read_only=True)
    specification_version = serializers.CharField(source="specification.version", read_only=True)
    product = serializers.IntegerField(source="specification.product.id", read_only=True)
    product_sku = serializers.CharField(source="specification.product.sku", read_only=True)
    product_name = serializers.CharField(source="specification.product.name", read_only=True)
    product_unit_symbol = serializers.CharField(
        source="specification.product.base_unit.symbol",
        read_only=True,
    )
    product_quantity_on_hand = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        read_only=True,
    )
    unit_symbol = serializers.CharField(source="unit.symbol", read_only=True)

    class Meta:
        model = SpecificationLine
        fields = [
            "id",
            "specification",
            "specification_code",
            "specification_version",
            "product",
            "product_sku",
            "product_name",
            "product_unit_symbol",
            "product_quantity_on_hand",
            "line_no",
            "quantity",
            "unit",
            "unit_symbol",
            "note",
        ]
