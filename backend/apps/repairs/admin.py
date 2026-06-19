from django.contrib import admin

from apps.repairs.models import (
    RepairRequest,
    RepairRequestEvent,
    RepairRequestLine,
    RepairUnit,
    RepairTask,
    RepairTaskExecution,
)


class RepairRequestLineInline(admin.TabularInline):
    model = RepairRequestLine
    extra = 0


class RepairUnitInline(admin.TabularInline):
    model = RepairUnit
    extra = 0


@admin.register(RepairRequest)
class RepairRequestAdmin(admin.ModelAdmin):
    list_display = ("display_number", "number", "status", "client_name", "received_at", "sales_assignee")
    list_filter = ("status", "received_at", "sales_assignee")
    search_fields = (
        "display_number",
        "number",
        "client_name",
        "client_contact",
        "lines__equipment_name",
        "lines__serial_number",
        "lines__item__sku",
        "lines__item__name",
    )
    inlines = [RepairRequestLineInline]


@admin.register(RepairRequestLine)
class RepairRequestLineAdmin(admin.ModelAdmin):
    list_display = ("repair_request", "line_no", "equipment_label", "quantity", "status")
    list_filter = ("status", "warranty_status", "customer_decision")
    search_fields = (
        "repair_request__display_number",
        "repair_request__number",
        "equipment_name",
        "item__sku",
        "item__name",
    )
    inlines = [RepairUnitInline]


@admin.register(RepairUnit)
class RepairUnitAdmin(admin.ModelAdmin):
    list_display = ("number", "repair_line", "status", "warranty_status", "customer_decision")
    list_filter = ("status", "warranty_status", "customer_decision")
    search_fields = (
        "number",
        "repair_line__repair_request__display_number",
        "repair_line__repair_request__number",
        "repair_line__equipment_name",
        "repair_line__item__sku",
        "repair_line__item__name",
    )


@admin.register(RepairTask)
class RepairTaskAdmin(admin.ModelAdmin):
    list_display = (
        "repair_line",
        "status",
        "assignee",
        "planned_finish_at",
        "actual_finish_at",
    )
    list_filter = ("status", "assignee")
    search_fields = (
        "repair_line__repair_request__display_number",
        "repair_line__repair_request__number",
        "repair_line__equipment_name",
        "repair_line__serial_number",
        "repair_line__item__sku",
        "repair_line__item__name",
    )


@admin.register(RepairTaskExecution)
class RepairTaskExecutionAdmin(admin.ModelAdmin):
    list_display = ("task", "employee", "started_at", "finished_at", "quantity_done")
    list_filter = ("employee", "started_at")


@admin.register(RepairRequestEvent)
class RepairRequestEventAdmin(admin.ModelAdmin):
    list_display = ("repair_request", "event_type", "actor_username", "created_at")
    list_filter = ("event_type", "created_at")
    search_fields = ("repair_request__display_number", "repair_request__number", "summary")
