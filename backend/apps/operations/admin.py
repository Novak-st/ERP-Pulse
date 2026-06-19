from django.contrib import admin

from apps.operations.models import Operation, RoutingStep


@admin.register(Operation)
class OperationAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "department", "is_active")
    list_filter = ("is_active", "department")
    search_fields = ("code", "name", "department")
    ordering = ("code",)


@admin.register(RoutingStep)
class RoutingStepAdmin(admin.ModelAdmin):
    list_display = ("specification", "step_no", "operation", "planned_minutes", "is_active")
    list_filter = ("is_active", "operation__department")
    search_fields = (
        "specification__code",
        "operation__code",
        "operation__name",
    )
    autocomplete_fields = ("specification", "operation")
    ordering = ("specification__code", "step_no")
