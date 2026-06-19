from rest_framework import serializers

from apps.accounts.models import User
from apps.tasks.models import ProductionTask, SoftwareDevelopmentTask, TaskExecution


class ProductionTaskSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.number", read_only=True)
    order_line_no = serializers.IntegerField(source="order_line.line_no", read_only=True)
    item_name = serializers.CharField(source="order_line.item.name", read_only=True)
    operation_name = serializers.CharField(source="operation.name", read_only=True)
    operation_code = serializers.CharField(source="operation.code", read_only=True)
    assignee_username = serializers.CharField(source="assignee.username", read_only=True)
    assignee_full_name = serializers.CharField(source="assignee.full_name", read_only=True)
    executions = serializers.SerializerMethodField()
    actual_duration_minutes = serializers.SerializerMethodField()

    class Meta:
        model = ProductionTask
        fields = [
            "id",
            "order",
            "order_number",
            "order_line",
            "order_line_no",
            "item_name",
            "routing_step",
            "operation",
            "operation_code",
            "operation_name",
            "assignee",
            "assignee_username",
            "assignee_full_name",
            "department",
            "status",
            "priority",
            "planned_start_at",
            "planned_finish_at",
            "actual_start_at",
            "actual_finish_at",
            "planned_quantity",
            "actual_quantity",
            "executions",
            "actual_duration_minutes",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_executions(self, obj):
        return TaskExecutionSerializer(
            obj.executions.select_related("employee").order_by("-started_at"),
            many=True,
        ).data

    def get_actual_duration_minutes(self, obj):
        total_seconds = 0
        for execution in obj.executions.all():
            if execution.finished_at and execution.started_at:
                total_seconds += max(0, (execution.finished_at - execution.started_at).total_seconds())
        return int(total_seconds // 60)


class TaskExecutionSerializer(serializers.ModelSerializer):
    employee_username = serializers.CharField(source="employee.username", read_only=True)
    employee_full_name = serializers.CharField(source="employee.full_name", read_only=True)

    class Meta:
        model = TaskExecution
        fields = [
            "id",
            "task",
            "employee",
            "employee_username",
            "employee_full_name",
            "started_at",
            "finished_at",
            "result",
            "quantity_done",
            "comment",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class TaskStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ProductionTask.Status.choices)
    quantity_done = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        required=False,
    )


class SoftwareDevelopmentTaskSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.number", read_only=True)
    order_line_no = serializers.IntegerField(source="order_line.line_no", read_only=True)
    item_name = serializers.SerializerMethodField()
    assignee_username = serializers.CharField(source="assignee.username", read_only=True)
    assignee_full_name = serializers.CharField(source="assignee.full_name", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    created_by_full_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = SoftwareDevelopmentTask
        fields = [
            "id",
            "order",
            "order_number",
            "order_line",
            "order_line_no",
            "item_name",
            "assignee",
            "assignee_username",
            "assignee_full_name",
            "created_by",
            "created_by_username",
            "created_by_full_name",
            "status",
            "due_date",
            "actual_start_at",
            "actual_finish_at",
            "power_supply",
            "battery_voltage",
            "battery_capacity",
            "controller",
            "channel_1",
            "channel_1_pwm",
            "channel_2",
            "channel_2_pwm",
            "expansion_module",
            "extra_channel_1",
            "extra_channel_1_pwm",
            "extra_channel_2",
            "extra_channel_2_pwm",
            "extra_channel_3",
            "extra_channel_3_pwm",
            "has_rm",
            "has_telemetry",
            "request_comment",
            "software_version",
            "result_link",
            "result_comment",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "created_by",
            "created_at",
            "updated_at",
        ]

    def get_item_name(self, obj):
        if obj.order_line_id:
            return obj.order_line.item.name
        first_line = obj.order.lines.select_related("item").order_by("line_no").first()
        return first_line.item.name if first_line else ""

    def validate_assignee(self, value):
        if not value.has_role(User.ROLE_EMPLOYEE) and not value.has_role(User.ROLE_DISPATCHER):
            raise serializers.ValidationError("Assignee must be an employee or dispatcher user.")
        return value

    def validate(self, attrs):
        order = attrs.get("order", getattr(self.instance, "order", None))
        order_line = attrs.get("order_line", getattr(self.instance, "order_line", None))
        if order is not None and order_line is not None and order_line.order_id != order.id:
            raise serializers.ValidationError({"order_line": "Order line must belong to the selected order."})
        return attrs


class SoftwareDevelopmentTaskStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=SoftwareDevelopmentTask.Status.choices)
    software_version = serializers.CharField(required=False, allow_blank=True, max_length=120)
    result_link = serializers.URLField(required=False, allow_blank=True)
    result_comment = serializers.CharField(required=False, allow_blank=True)
