from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.operations.views import OperationViewSet, RoutingStepViewSet

router = DefaultRouter()
router.register("operations", OperationViewSet, basename="operation")
router.register("routing-steps", RoutingStepViewSet, basename="routing-step")

urlpatterns = [
    path("", include(router.urls)),
]
