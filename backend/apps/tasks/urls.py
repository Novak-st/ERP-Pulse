from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.tasks.views import (
    DispatcherWorkListView,
    MySoftwareDevelopmentTaskListView,
    MyTaskListView,
    ProductionTaskViewSet,
    SoftwareDevelopmentTaskViewSet,
    TaskExecutionViewSet,
    TaskStatusUpdateView,
)

router = DefaultRouter()
router.register("all", ProductionTaskViewSet, basename="production-task")
router.register("executions", TaskExecutionViewSet, basename="task-execution")
router.register("software", SoftwareDevelopmentTaskViewSet, basename="software-development-task")

urlpatterns = [
    path("dispatcher-works/", DispatcherWorkListView.as_view(), name="dispatcher-work-list"),
    path("software/my/", MySoftwareDevelopmentTaskListView.as_view(), name="my-software-task-list"),
    path("", include(router.urls)),
    path("my/", MyTaskListView.as_view(), name="my-task-list"),
    path("<int:pk>/status/", TaskStatusUpdateView.as_view(), name="task-status-update"),
]
