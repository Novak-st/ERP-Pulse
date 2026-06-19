from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.catalog.views import ItemCategoryViewSet, ItemViewSet, UnitOfMeasureViewSet

router = DefaultRouter()
router.register("units", UnitOfMeasureViewSet, basename="catalog-unit")
router.register("categories", ItemCategoryViewSet, basename="catalog-category")
router.register("items", ItemViewSet, basename="catalog-item")

urlpatterns = [
    path("", include(router.urls)),
]
