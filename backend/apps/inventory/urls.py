from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.inventory.views import (
    InventoryMovementViewSet,
    StockBalanceViewSet,
    StockReceiptCreateView,
    StockReservationViewSet,
)

router = DefaultRouter()
router.register("balances", StockBalanceViewSet, basename="inventory-balance")
router.register("movements", InventoryMovementViewSet, basename="inventory-movement")
router.register("reservations", StockReservationViewSet, basename="inventory-reservation")

urlpatterns = [
    path("", include(router.urls)),
    path("receipts/", StockReceiptCreateView.as_view(), name="inventory-receipt-create"),
]
