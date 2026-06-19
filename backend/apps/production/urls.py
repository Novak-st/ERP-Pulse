from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.production.views import (
    MicroelectronicsTagViewSet,
    ProductionOrderLineViewSet,
    ProductionOrderViewSet,
)

router = DefaultRouter()
router.register("orders", ProductionOrderViewSet, basename="production-order")
router.register("order-lines", ProductionOrderLineViewSet, basename="production-order-line")
router.register(
    "microelectronics-tags",
    MicroelectronicsTagViewSet,
    basename="microelectronics-tag",
)

urlpatterns = [
    path("", include(router.urls)),
]
