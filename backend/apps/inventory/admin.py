from django.contrib import admin

from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.inventory.services import close_reservation


@admin.register(StockBalance)
class StockBalanceAdmin(admin.ModelAdmin):
    list_display = (
        "warehouse",
        "item",
        "quantity_on_hand",
        "quantity_reserved",
        "quantity_available",
        "updated_at",
    )
    list_filter = ("warehouse", "item__item_type")
    search_fields = ("warehouse__code", "warehouse__name", "item__sku", "item__name")
    autocomplete_fields = ("warehouse", "item")
    readonly_fields = ("quantity_available", "created_at", "updated_at")
    ordering = ("warehouse__code", "item__sku")


@admin.register(InventoryMovement)
class InventoryMovementAdmin(admin.ModelAdmin):
    list_display = ("created_at", "movement_type", "warehouse", "item", "quantity")
    list_filter = ("movement_type", "warehouse", "item__item_type")
    search_fields = ("warehouse__code", "item__sku", "item__name")
    autocomplete_fields = ("warehouse", "item")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)


@admin.register(StockReservation)
class StockReservationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "warehouse", "item", "quantity")
    list_filter = ("warehouse", "item__item_type")
    search_fields = ("warehouse__code", "item__sku", "item__name")
    autocomplete_fields = ("warehouse", "item")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)

    def delete_model(self, request, obj):
        close_reservation(reservation=obj)
        obj.delete()

    def delete_queryset(self, request, queryset):
        for reservation in queryset.select_related("warehouse", "item"):
            close_reservation(reservation=reservation)
            reservation.delete()
