from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.bom.views import SpecificationLineViewSet, SpecificationViewSet

router = DefaultRouter()
router.register("specifications", SpecificationViewSet, basename="bom-specification")
router.register("specification-lines", SpecificationLineViewSet, basename="bom-specification-line")

urlpatterns = [
    path("", include(router.urls)),
]
