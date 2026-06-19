from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from apps.accounts.access import ModuleAccessViewSetMixin
from apps.accounts.models import ModuleAccessRule
from apps.warehouses.models import Warehouse
from apps.warehouses.serializers import WarehouseSerializer


class WarehouseViewSet(ModuleAccessViewSetMixin, ModelViewSet):
    queryset = Warehouse.objects.order_by("code")
    serializer_class = WarehouseSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.WAREHOUSES
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name", "created_at"]
