from django.contrib import admin

from apps.production.models import (
    MicroelectronicsStageAssignment,
    MicroelectronicsTag,
    MicroelectronicsWipMovement,
    ProductionOrder,
    ProductionOrderLine,
    ProductionShipment,
    ProductionShipmentLine,
)


class ProductionOrderLineInline(admin.TabularInline):
    model = ProductionOrderLine
    extra = 0
    autocomplete_fields = ("item", "specification", "warehouse", "unit")
    fields = (
        "line_no",
        "item",
        "specification",
        "warehouse",
        "planned_quantity",
        "sale_price",
        "produced_quantity",
        "shipped_quantity",
        "scrapped_quantity",
        "unit",
        "status",
    )


@admin.register(ProductionOrder)
class ProductionOrderAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "customer_order_number",
        "customer_name",
        "company",
        "delivery",
        "status",
        "production_area",
        "planned_start_at",
        "planned_finish_at",
    )
    list_filter = ("status", "production_area", "planned_start_at", "planned_finish_at")
    search_fields = ("number", "customer_order_number", "customer_name", "company", "delivery", "responsible")
    autocomplete_fields = ("author",)
    filter_horizontal = ("microelectronics_tags",)
    inlines = (ProductionOrderLineInline,)
    ordering = ("-created_at",)


@admin.register(ProductionOrderLine)
class ProductionOrderLineAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "line_no",
        "item",
        "warehouse",
        "planned_quantity",
        "sale_price",
        "produced_quantity",
        "shipped_quantity",
        "status",
    )
    list_filter = ("status", "warehouse", "item__item_type")
    search_fields = ("order__number", "item__sku", "item__name", "specification__code")
    autocomplete_fields = ("order", "item", "specification", "warehouse", "unit")
    ordering = ("order__number", "line_no")


class ProductionShipmentLineInline(admin.TabularInline):
    model = ProductionShipmentLine
    extra = 0
    autocomplete_fields = ("order_line", "item", "warehouse")


@admin.register(ProductionShipment)
class ProductionShipmentAdmin(admin.ModelAdmin):
    list_display = ("number", "order", "status", "shipped_at", "created_at")
    list_filter = ("status", "shipped_at")
    search_fields = ("number", "order__number", "lines__item__name", "lines__item__sku")
    autocomplete_fields = ("order",)
    inlines = (ProductionShipmentLineInline,)
    ordering = ("-created_at",)


@admin.register(MicroelectronicsTag)
class MicroelectronicsTagAdmin(admin.ModelAdmin):
    list_display = ("name", "color", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("sort_order", "name")


@admin.register(MicroelectronicsWipMovement)
class MicroelectronicsWipMovementAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "order_line",
        "source_stage",
        "target_stage",
        "quantity",
        "actor",
        "created_at",
    )
    list_filter = ("source_stage", "target_stage", "created_at")
    search_fields = (
        "order__number",
        "order_line__item__sku",
        "order_line__item__name",
        "actor__username",
        "actor__full_name",
        "comment",
        "defect_reason",
    )
    autocomplete_fields = ("order", "order_line", "actor")
    ordering = ("-created_at", "-id")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        if obj is not None and request.path.startswith("/admin/production/productionorder/"):
            return True
        return False


@admin.register(MicroelectronicsStageAssignment)
class MicroelectronicsStageAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "order_line",
        "stage",
        "quantity",
        "status",
        "created_at",
    )
    list_filter = ("stage", "status", "created_at")
    search_fields = (
        "order__number",
        "order_line__item__sku",
        "order_line__item__name",
        "assignees__username",
        "assignees__full_name",
    )
    autocomplete_fields = ("order", "order_line", "movement")
    filter_horizontal = ("assignees",)
    ordering = ("-created_at", "-id")
