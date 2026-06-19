from rest_framework import serializers

from apps.bom.models import Specification, SpecificationLine


class SpecificationLineSerializer(serializers.ModelSerializer):
    component_name = serializers.CharField(source="component.name", read_only=True)
    component_sku = serializers.CharField(source="component.sku", read_only=True)
    component_purchase_price = serializers.DecimalField(
        source="component.purchase_price",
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
            "line_no",
            "component",
            "component_sku",
            "component_name",
            "component_purchase_price",
            "quantity",
            "unit",
            "unit_symbol",
            "component_type",
            "note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class SpecificationSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    has_materials = serializers.SerializerMethodField()
    lines = SpecificationLineSerializer(many=True, read_only=True)

    class Meta:
        model = Specification
        fields = [
            "id",
            "code",
            "product",
            "product_sku",
            "product_name",
            "version",
            "is_active",
            "has_materials",
            "effective_from",
            "effective_to",
            "lines",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_has_materials(self, obj):
        return any(
            line.component_type == SpecificationLine.ComponentType.MATERIAL
            for line in obj.lines.all()
        )
