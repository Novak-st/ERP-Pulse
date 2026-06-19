from decimal import Decimal

from rest_framework import serializers

from apps.bom.models import Specification
from apps.catalog.models import Item
from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.warehouses.models import Warehouse

MONEY_QUANT = Decimal("0.001")


def unit_price_for_item(item):
    if item.item_type != Item.ItemType.PRODUCT:
        return item.purchase_price.quantize(MONEY_QUANT)

    specification = (
        Specification.objects.filter(product=item, is_active=True)
        .prefetch_related("lines__component")
        .order_by("-created_at")
        .first()
    )
    if specification is None:
        return Decimal("0.000")

    return sum(
        (line.quantity * line.component.purchase_price for line in specification.lines.all()),
        Decimal("0.000"),
    ).quantize(MONEY_QUANT)


class StockBalanceSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    quantity_available = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        read_only=True,
    )
    item_type = serializers.CharField(source="item.item_type", read_only=True)
    unit_price = serializers.SerializerMethodField()
    inventory_value = serializers.SerializerMethodField()

    def get_unit_price(self, balance):
        return unit_price_for_item(balance.item)

    def get_inventory_value(self, balance):
        return (balance.quantity_on_hand * unit_price_for_item(balance.item)).quantize(MONEY_QUANT)

    class Meta:
        model = StockBalance
        fields = [
            "id",
            "warehouse",
            "warehouse_code",
            "warehouse_name",
            "item",
            "item_sku",
            "item_name",
            "item_type",
            "quantity_on_hand",
            "quantity_reserved",
            "quantity_available",
            "unit_price",
            "inventory_value",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class StockBalanceWarehouseSerializer(serializers.ModelSerializer):
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)
    quantity_available = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        read_only=True,
        coerce_to_string=False,
    )
    quantity_on_hand = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    quantity_reserved = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)

    class Meta:
        model = StockBalance
        fields = [
            "id",
            "warehouse",
            "warehouse_code",
            "warehouse_name",
            "quantity_on_hand",
            "quantity_reserved",
            "quantity_available",
        ]


class GroupedStockBalanceSerializer(serializers.Serializer):
    item = serializers.IntegerField()
    item_sku = serializers.CharField()
    item_name = serializers.CharField()
    item_type = serializers.CharField()
    produced_in_microelectronics = serializers.BooleanField()
    category = serializers.IntegerField()
    category_name = serializers.CharField()
    base_unit = serializers.IntegerField()
    base_unit_symbol = serializers.CharField()
    purchase_price = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    notes = serializers.CharField()
    quantity_on_hand = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    quantity_reserved = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    quantity_available = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    minimum_stock_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    minimum_production_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    inventory_value = serializers.DecimalField(max_digits=14, decimal_places=3, coerce_to_string=False)
    warehouses = StockBalanceWarehouseSerializer(many=True)


class InventoryMovementSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    created_by_full_name = serializers.CharField(source="created_by.full_name", read_only=True)
    production_order_number = serializers.CharField(source="production_order.number", read_only=True)
    production_order_line_no = serializers.IntegerField(
        source="production_order_line.line_no",
        read_only=True,
        allow_null=True,
    )
    purchase_request_number = serializers.CharField(
        source="purchase_request_line.purchase_request.number",
        read_only=True,
    )

    class Meta:
        model = InventoryMovement
        fields = [
            "id",
            "warehouse",
            "warehouse_code",
            "item",
            "item_sku",
            "item_name",
            "movement_type",
            "quantity",
            "quantity_before",
            "quantity_after",
            "comment",
            "created_by",
            "created_by_username",
            "created_by_full_name",
            "production_order",
            "production_order_number",
            "production_order_line",
            "production_order_line_no",
            "purchase_request_line",
            "purchase_request_number",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class StockReservationSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    production_order_number = serializers.CharField(source="production_order.number", read_only=True)

    class Meta:
        model = StockReservation
        fields = [
            "id",
            "warehouse",
            "warehouse_code",
            "item",
            "item_name",
            "quantity",
            "production_order",
            "production_order_number",
            "production_order_line",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class StockReceiptSerializer(serializers.Serializer):
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.all())
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class BalanceReceiptSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class BalanceAdjustmentSerializer(serializers.Serializer):
    actual_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.000"))
    comment = serializers.CharField(required=True, allow_blank=False, trim_whitespace=True)
