from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.messaging.views import ChatRoomViewSet, ObjectRoomView

router = DefaultRouter()
router.register("rooms", ChatRoomViewSet, basename="messaging-room")

urlpatterns = [
    path("", include(router.urls)),
    path("object-room/", ObjectRoomView.as_view(), name="messaging-object-room"),
]
