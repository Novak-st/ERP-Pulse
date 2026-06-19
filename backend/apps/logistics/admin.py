from django.contrib import admin

from apps.logistics.models import LogisticsTag, LogisticsTask


@admin.register(LogisticsTask)
class LogisticsTaskAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "pickup_date", "assignee", "created_by", "is_overdue")
    list_filter = ("status", "pickup_date", "assignee", "tag")
    search_fields = ("title", "address_text", "contact_text", "purchase_request__number")


@admin.register(LogisticsTag)
class LogisticsTagAdmin(admin.ModelAdmin):
    list_display = ("name", "color", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("sort_order", "name")
