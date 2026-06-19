from django.contrib import admin

from apps.catalog.models import Item, ItemCategory, UnitOfMeasure


@admin.register(UnitOfMeasure)
class UnitOfMeasureAdmin(admin.ModelAdmin):
    list_display = ("symbol", "name", "created_at")
    search_fields = ("symbol", "name")
    ordering = ("symbol",)


@admin.register(ItemCategory)
class ItemCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = (
        "sku",
        "name",
        "item_type",
        "produced_in_microelectronics",
        "category",
        "base_unit",
        "minimum_stock_quantity",
    )
    list_filter = ("item_type", "produced_in_microelectronics", "category", "base_unit")
    search_fields = ("sku", "name", "category__name")
    ordering = ("sku",)
