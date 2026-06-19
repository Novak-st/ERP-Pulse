from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/catalog/", include("apps.catalog.urls")),
    path("api/warehouses/", include("apps.warehouses.urls")),
    path("api/inventory/", include("apps.inventory.urls")),
    path("api/bom/", include("apps.bom.urls")),
    path("api/operations/", include("apps.operations.urls")),
    path("api/production/", include("apps.production.urls")),
    path("api/tasks/", include("apps.tasks.urls")),
    path("api/purchasing/", include("apps.purchasing.urls")),
    path("api/logistics/", include("apps.logistics.urls")),
    path("api/repairs/", include("apps.repairs.urls")),
    path("api/messaging/", include("apps.messaging.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
