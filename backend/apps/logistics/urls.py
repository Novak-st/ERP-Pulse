from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.logistics.views import LogisticsTagViewSet, LogisticsTaskViewSet

router = DefaultRouter()
router.register("tasks", LogisticsTaskViewSet, basename="logistics-task")
router.register("tags", LogisticsTagViewSet, basename="logistics-tag")

urlpatterns = [
    path("", include(router.urls)),
]
