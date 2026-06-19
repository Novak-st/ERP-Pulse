from django.contrib import admin

from apps.tasks.models import ProductionTask, SoftwareDevelopmentTask, TaskExecution


@admin.register(ProductionTask)
class ProductionTaskAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "order_line",
        "operation",
        "assignee",
        "department",
        "status",
        "priority",
        "planned_quantity",
        "actual_quantity",
    )
    list_filter = ("status", "department", "operation", "assignee")
    search_fields = (
        "order__number",
        "operation__code",
        "operation__name",
        "assignee__username",
        "department",
    )
    autocomplete_fields = (
        "order",
        "order_line",
        "routing_step",
        "operation",
        "assignee",
    )
    ordering = ("priority", "planned_start_at", "id")


@admin.register(TaskExecution)
class TaskExecutionAdmin(admin.ModelAdmin):
    list_display = (
        "task",
        "employee",
        "started_at",
        "finished_at",
        "quantity_done",
        "result",
    )
    list_filter = ("employee", "started_at", "finished_at")
    search_fields = ("task__order__number", "employee__username", "result")
    autocomplete_fields = ("task", "employee")
    ordering = ("-started_at",)


@admin.register(SoftwareDevelopmentTask)
class SoftwareDevelopmentTaskAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "order_line",
        "assignee",
        "status",
        "due_date",
        "software_version",
    )
    list_filter = ("status", "assignee", "due_date")
    search_fields = (
        "order__number",
        "order_line__item__sku",
        "order_line__item__name",
        "assignee__username",
        "assignee__full_name",
        "software_version",
    )
    autocomplete_fields = ("order", "order_line", "assignee", "created_by")
    ordering = ("status", "due_date", "id")
