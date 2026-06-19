from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.purchasing.views import (
    PurchaseRequestLineViewSet,
    PurchaseRequestViewSet,
    PurchaseTagViewSet,
)

router = DefaultRouter()
router.register("requests", PurchaseRequestViewSet, basename="purchase-request")
router.register("lines", PurchaseRequestLineViewSet, basename="purchase-request-line")
router.register("tags", PurchaseTagViewSet, basename="purchase-tag")

urlpatterns = [
    path("", include(router.urls)),
]
