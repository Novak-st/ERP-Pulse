from django.contrib import admin

from apps.bom.models import Specification, SpecificationLine


class SpecificationLineInline(admin.TabularInline):
    model = SpecificationLine
    extra = 0
    autocomplete_fields = ("component", "unit")
    fields = ("line_no", "component", "quantity", "unit", "component_type", "note")


@admin.register(Specification)
class SpecificationAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "product",
        "version",
        "is_active",
        "effective_from",
        "effective_to",
    )
    list_filter = ("is_active", "effective_from", "effective_to")
    search_fields = ("code", "product__sku", "product__name", "version")
    autocomplete_fields = ("product",)
    inlines = (SpecificationLineInline,)
    ordering = ("code",)


@admin.register(SpecificationLine)
class SpecificationLineAdmin(admin.ModelAdmin):
    list_display = (
        "specification",
        "line_no",
        "component",
        "quantity",
        "unit",
        "component_type",
    )
    list_filter = ("component_type",)
    search_fields = (
        "specification__code",
        "component__sku",
        "component__name",
    )
    autocomplete_fields = ("specification", "component", "unit")
    ordering = ("specification__code", "line_no")
