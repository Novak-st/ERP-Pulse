from decimal import Decimal

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.generics import CreateAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ReadOnlyModelViewSet

from apps.accounts.access import ModuleAccessViewSetMixin
from apps.accounts.models import ModuleAccessRule
from apps.catalog.models import Item
from apps.common.filters import build_cyrillic_search_query
from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.inventory.serializers import (
    InventoryMovementSerializer,
    BalanceAdjustmentSerializer,
    BalanceReceiptSerializer,
    GroupedStockBalanceSerializer,
    StockBalanceSerializer,
    StockReceiptSerializer,
    StockReservationSerializer,
    unit_price_for_item,
)
from apps.inventory.services import adjust_stock, receive_stock


class StockBalanceViewSet(ModuleAccessViewSetMixin, ReadOnlyModelViewSet):
    queryset = StockBalance.objects.select_related("warehouse", "item", "item__category", "item__base_unit").order_by(
        "warehouse__code", "item__sku"
    )
    serializer_class = StockBalanceSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.INVENTORY
    filterset_fields = ["warehouse", "item", "item__item_type", "item__category"]
    search_fields = ["warehouse__code", "warehouse__name", "item__sku", "item__name"]
    ordering_fields = [
        "warehouse__code",
        "item__sku",
        "item__name",
        "quantity_on_hand",
        "quantity_reserved",
    ]

    def _bool_query_param(self, name):
        return str(self.request.query_params.get(name, "")).lower() in {"1", "true", "yes", "on"}

    def _bool_query_param_default_true(self, name):
        return str(self.request.query_params.get(name, "true")).lower() not in {"0", "false", "no", "off"}

    def _filtered_balance_queryset(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(build_cyrillic_search_query(search, self.search_fields))
        return queryset.distinct()

    @action(detail=False, methods=["get"], url_path="grouped")
    def grouped(self, request, *args, **kwargs):
        if not self.can_view_module():
            page = self.paginate_queryset([])
            serializer = GroupedStockBalanceSerializer(page, many=True, context=self.get_serializer_context())
            return self.get_paginated_response(serializer.data)

        item_queryset = Item.objects.select_related("category", "base_unit").order_by("sku")
        item_type = request.query_params.get("item__item_type")
        if item_type:
            item_queryset = item_queryset.filter(item_type=item_type)
        if request.query_params.get("produced_in_microelectronics") is not None:
            item_queryset = item_queryset.filter(
                produced_in_microelectronics=self._bool_query_param("produced_in_microelectronics")
            )
        category = request.query_params.get("item__category")
        if category:
            item_queryset = item_queryset.filter(category_id=category)
        search = request.query_params.get("search", "").strip()
        if search:
            item_queryset = item_queryset.filter(
                build_cyrillic_search_query(search, ["sku", "name"])
            )
        item_queryset = item_queryset.distinct()
        include_prices = self._bool_query_param_default_true("include_prices")

        balances = list(
            self._filtered_balance_queryset(request)
            .select_related("warehouse", "item", "item__category", "item__base_unit")
            .order_by("item__sku", "warehouse__code")
        )
        if request.query_params.get("produced_in_microelectronics") is not None:
            produced_in_microelectronics = self._bool_query_param("produced_in_microelectronics")
            balances = [
                balance
                for balance in balances
                if balance.item.produced_in_microelectronics == produced_in_microelectronics
            ]
        balances_by_item = {}
        for balance in balances:
            balances_by_item.setdefault(balance.item_id, []).append(balance)

        groups = {}
        for item in item_queryset:
            group = {
                "item": item.id,
                "item_sku": item.sku,
                "item_name": item.name,
                "item_type": item.item_type,
                "produced_in_microelectronics": item.produced_in_microelectronics,
                "category": item.category_id,
                "category_name": item.category.name,
                "base_unit": item.base_unit_id,
                "base_unit_symbol": item.base_unit.symbol,
                "purchase_price": item.purchase_price,
                "notes": item.notes,
                "quantity_on_hand": Decimal("0.000"),
                "quantity_reserved": Decimal("0.000"),
                "quantity_available": Decimal("0.000"),
                "minimum_stock_quantity": item.minimum_stock_quantity,
                "minimum_production_quantity": item.minimum_production_quantity,
                "unit_price": unit_price_for_item(item) if include_prices else Decimal("0.000"),
                "inventory_value": Decimal("0.000"),
                "warehouses": [],
            }
            for balance in balances_by_item.get(item.id, []):
                group["quantity_on_hand"] += balance.quantity_on_hand
                group["quantity_reserved"] += balance.quantity_reserved
                group["quantity_available"] += balance.quantity_available
                group["warehouses"].append(balance)
            groups[item.id] = group

        for balance in balances:
            if balance.item_id in groups:
                continue
            group = {
                "item": balance.item_id,
                "item_sku": balance.item.sku,
                "item_name": balance.item.name,
                "item_type": balance.item.item_type,
                "produced_in_microelectronics": balance.item.produced_in_microelectronics,
                "category": balance.item.category_id,
                "category_name": balance.item.category.name,
                "base_unit": balance.item.base_unit_id,
                "base_unit_symbol": balance.item.base_unit.symbol,
                "purchase_price": balance.item.purchase_price,
                "notes": balance.item.notes,
                "quantity_on_hand": Decimal("0.000"),
                "quantity_reserved": Decimal("0.000"),
                "quantity_available": Decimal("0.000"),
                "minimum_stock_quantity": balance.item.minimum_stock_quantity,
                "minimum_production_quantity": balance.item.minimum_production_quantity,
                "unit_price": unit_price_for_item(balance.item) if include_prices else Decimal("0.000"),
                "inventory_value": Decimal("0.000"),
                "warehouses": [],
            }
            group["quantity_on_hand"] += balance.quantity_on_hand
            group["quantity_reserved"] += balance.quantity_reserved
            group["quantity_available"] += balance.quantity_available
            group["warehouses"].append(balance)
            groups[balance.item_id] = group

        rows = list(groups.values())
        if include_prices:
            for row in rows:
                row["inventory_value"] = (
                    row["quantity_on_hand"] * row["unit_price"]
                ).quantize(Decimal("0.001"))
        if self._bool_query_param("nonzero"):
            rows = [
                row
                for row in rows
                if row["quantity_on_hand"] != Decimal("0.000")
                or row["quantity_reserved"] != Decimal("0.000")
            ]
        if self._bool_query_param("below_minimum"):
            rows = [
                row
                for row in rows
                if row["quantity_available"] < row["minimum_stock_quantity"]
            ]

        ordering = request.query_params.get("ordering") or "item__sku"
        reverse = ordering.startswith("-")
        ordering_key = ordering[1:] if reverse else ordering
        key_map = {
            "item__sku": "item_sku",
            "item__name": "item_name",
            "quantity_on_hand": "quantity_on_hand",
            "quantity_reserved": "quantity_reserved",
        }
        rows.sort(key=lambda row: row.get(key_map.get(ordering_key, "item_sku")), reverse=reverse)

        page = self.paginate_queryset(rows)
        serializer = GroupedStockBalanceSerializer(page, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)

    @action(detail=True, methods=["post"], url_path="receipt")
    def receipt(self, request, *args, **kwargs):
        balance = self.get_object()
        serializer = BalanceReceiptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated_balance = receive_stock(
            warehouse=balance.warehouse,
            item=balance.item,
            quantity=serializer.validated_data["quantity"],
            comment=serializer.validated_data.get("comment", ""),
            user=request.user,
        )
        return Response(
            StockBalanceSerializer(updated_balance, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="adjust")
    def adjust(self, request, *args, **kwargs):
        balance = self.get_object()
        serializer = BalanceAdjustmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated_balance = adjust_stock(
            balance=balance,
            actual_quantity=serializer.validated_data["actual_quantity"],
            comment=serializer.validated_data["comment"],
            user=request.user,
        )
        return Response(
            StockBalanceSerializer(updated_balance, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["get"], url_path="movements")
    def movements(self, request, *args, **kwargs):
        balance = self.get_object()
        queryset = InventoryMovement.objects.select_related("warehouse", "item", "created_by", "production_order").filter(
            warehouse=balance.warehouse,
            item=balance.item,
        ).order_by("-created_at")
        paginator = PageNumberPagination()
        paginator.page_size = int(request.query_params.get("page_size", 20))
        page = paginator.paginate_queryset(queryset, request)
        serializer = InventoryMovementSerializer(page, many=True, context=self.get_serializer_context())
        return paginator.get_paginated_response(serializer.data)

    @action(detail=False, methods=["get"], url_path="item-movements")
    def item_movements(self, request, *args, **kwargs):
        item_id = request.query_params.get("item")
        queryset = InventoryMovement.objects.select_related(
            "warehouse",
            "item",
            "created_by",
            "production_order",
        ).order_by("-created_at")
        if not self.can_view_module():
            queryset = queryset.none()
        if item_id:
            queryset = queryset.filter(item_id=item_id)
        if request.query_params.get("warehouse"):
            queryset = queryset.filter(warehouse_id=request.query_params["warehouse"])
        page = self.paginate_queryset(queryset)
        serializer = InventoryMovementSerializer(page, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)


class InventoryMovementViewSet(ModuleAccessViewSetMixin, ReadOnlyModelViewSet):
    queryset = InventoryMovement.objects.select_related(
        "warehouse",
        "item",
        "production_order",
        "production_order_line",
    ).order_by("-created_at")
    serializer_class = InventoryMovementSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.INVENTORY
    filterset_fields = ["warehouse", "item", "movement_type", "production_order"]
    search_fields = ["warehouse__code", "item__sku", "item__name"]
    ordering_fields = ["created_at", "quantity"]


class StockReservationViewSet(ModuleAccessViewSetMixin, ReadOnlyModelViewSet):
    queryset = StockReservation.objects.select_related("warehouse", "item", "production_order").order_by(
        "-created_at"
    )
    serializer_class = StockReservationSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.INVENTORY
    filterset_fields = ["warehouse", "item"]
    search_fields = ["warehouse__code", "item__sku", "item__name"]
    ordering_fields = ["created_at", "quantity"]


class StockReceiptCreateView(ModuleAccessViewSetMixin, CreateAPIView):
    serializer_class = StockReceiptSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.RECEIPTS

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        balance = receive_stock(**serializer.validated_data)
        return Response(
            StockBalanceSerializer(balance, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )
