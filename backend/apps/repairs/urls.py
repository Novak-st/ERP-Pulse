from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.repairs.views import (
    RepairRequestEventViewSet,
    RepairRequestLineViewSet,
    RepairRequestViewSet,
    RepairUnitViewSet,
    RepairTaskViewSet,
)

router = DefaultRouter()
router.register("requests", RepairRequestViewSet, basename="repair-request")
router.register("lines", RepairRequestLineViewSet, basename="repair-line")
router.register("units", RepairUnitViewSet, basename="repair-unit")
router.register("tasks", RepairTaskViewSet, basename="repair-task")
router.register("events", RepairRequestEventViewSet, basename="repair-event")

urlpatterns = [
    path("", include(router.urls)),
]
