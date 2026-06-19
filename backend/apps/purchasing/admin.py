from django.contrib import admin

from apps.purchasing.models import PurchaseRequest, PurchaseRequestLine, PurchaseTag


class PurchaseRequestLineInline(admin.TabularInline):
    model = PurchaseRequestLine
    extra = 0


@admin.register(PurchaseRequest)
class PurchaseRequestAdmin(admin.ModelAdmin):
    list_display = ("title", "number", "status", "created_by", "due_date", "created_at")
    list_filter = ("status", "due_date", "tags")
    search_fields = ("title", "number", "notes")
    exclude = ("supplier_text", "pickup_address_text", "contact_text")
    filter_horizontal = ("assignees", "tags")
    inlines = (PurchaseRequestLineInline,)


@admin.register(PurchaseTag)
class PurchaseTagAdmin(admin.ModelAdmin):
    list_display = ("name", "color", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("sort_order", "name")
