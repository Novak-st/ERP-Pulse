from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db import transaction
from rest_framework import serializers

from apps.accounts.models import User
from apps.repairs.models import (
    RepairRequest,
    RepairRequestEvent,
    RepairRequestLine,
    RepairUnit,
    RepairTask,
    RepairTaskExecution,
)


class RepairTaskExecutionSerializer(serializers.ModelSerializer):
    employee_username = serializers.CharField(source="employee.username", read_only=True)
    employee_full_name = serializers.CharField(source="employee.full_name", read_only=True)

    class Meta:
        model = RepairTaskExecution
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
        read_only_fields = fields


class RepairTaskSerializer(serializers.ModelSerializer):
    repair_request = serializers.IntegerField(source="repair_line.repair_request_id", read_only=True)
    repair_request_number = serializers.CharField(source="repair_line.repair_request.number", read_only=True)
    repair_request_display_number = serializers.CharField(
        source="repair_line.repair_request.display_number",
        read_only=True,
    )
    line_no = serializers.IntegerField(source="repair_line.line_no", read_only=True)
    equipment_label = serializers.CharField(source="repair_line.equipment_label", read_only=True)
    assignee_username = serializers.CharField(source="assignee.username", read_only=True)
    assignee_full_name = serializers.CharField(source="assignee.full_name", read_only=True)
    executions = RepairTaskExecutionSerializer(many=True, read_only=True)

    class Meta:
        model = RepairTask
        fields = [
            "id",
            "repair_request",
            "repair_request_number",
            "repair_request_display_number",
            "repair_line",
            "line_no",
            "equipment_label",
            "assignee",
            "assignee_username",
            "assignee_full_name",
            "status",
            "planned_start_at",
            "planned_finish_at",
            "actual_start_at",
            "actual_finish_at",
            "planned_quantity",
            "actual_quantity",
            "result",
            "notes",
            "executions",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "status",
            "actual_start_at",
            "actual_finish_at",
            "actual_quantity",
            "executions",
            "created_at",
            "updated_at",
        ]


class RepairUnitSerializer(serializers.ModelSerializer):
    repair_request = serializers.IntegerField(source="repair_line.repair_request_id", read_only=True)
    repair_request_display_number = serializers.CharField(
        source="repair_line.repair_request.display_number",
        read_only=True,
    )
    repair_line_no = serializers.IntegerField(source="repair_line.line_no", read_only=True)
    equipment_label = serializers.CharField(source="repair_line.equipment_label", read_only=True)

    class Meta:
        model = RepairUnit
        fields = [
            "id",
            "repair_request",
            "repair_request_display_number",
            "repair_line",
            "repair_line_no",
            "equipment_label",
            "unit_no",
            "number",
            "status",
            "defect_description",
            "failure_reason",
            "repair_recommendation",
            "warranty_status",
            "customer_decision",
            "sales_decision_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "repair_request",
            "repair_request_display_number",
            "repair_line",
            "repair_line_no",
            "equipment_label",
            "unit_no",
            "number",
            "status",
            "customer_decision",
            "sales_decision_reason",
            "created_at",
            "updated_at",
        ]


class RepairRequestLineSerializer(serializers.ModelSerializer):
    repair_request = serializers.PrimaryKeyRelatedField(
        queryset=RepairRequest.objects.all(),
        required=False,
    )
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    equipment_label = serializers.CharField(read_only=True)
    units = RepairUnitSerializer(many=True, read_only=True)
    tasks = RepairTaskSerializer(many=True, read_only=True)

    class Meta:
        model = RepairRequestLine
        fields = [
            "id",
            "repair_request",
            "line_no",
            "item",
            "item_sku",
            "item_name",
            "equipment_name",
            "equipment_label",
            "units",
            "model_text",
            "serial_number",
            "quantity",
            "status",
            "warranty_status",
            "received_condition",
            "customer_issue",
            "diagnostics_result",
            "failure_reason",
            "customer_decision",
            "notes",
            "tasks",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "status",
            "warranty_status",
            "diagnostics_result",
            "failure_reason",
            "customer_decision",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {"line_no": {"required": False}}
        validators = []


class RepairRequestEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(read_only=True)
    actor_full_name = serializers.SerializerMethodField()

    class Meta:
        model = RepairRequestEvent
        fields = [
            "id",
            "repair_request",
            "repair_line",
            "repair_task",
            "actor",
            "actor_username",
            "actor_full_name",
            "event_type",
            "summary",
            "metadata",
            "created_at",
        ]
        read_only_fields = fields

    def get_actor_full_name(self, obj):
        return obj.actor.full_name if obj.actor_id else ""


class RepairRequestSerializer(serializers.ModelSerializer):
    lines = RepairRequestLineSerializer(many=True, required=False)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    created_by_full_name = serializers.CharField(source="created_by.full_name", read_only=True)
    accepted_by_username = serializers.CharField(source="accepted_by.username", read_only=True)
    accepted_by_full_name = serializers.CharField(source="accepted_by.full_name", read_only=True)
    sales_assignee_username = serializers.CharField(source="sales_assignee.username", read_only=True)
    sales_assignee_full_name = serializers.CharField(source="sales_assignee.full_name", read_only=True)

    class Meta:
        model = RepairRequest
        fields = [
            "id",
            "number",
            "display_number",
            "status",
            "created_by",
            "created_by_username",
            "created_by_full_name",
            "accepted_by",
            "accepted_by_username",
            "accepted_by_full_name",
            "received_at",
            "client_name",
            "client_contact",
            "sales_assignee",
            "sales_assignee_username",
            "sales_assignee_full_name",
            "notes",
            "cancellation_reason",
            "lines",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "number",
            "status",
            "created_by",
            "accepted_by",
            "created_at",
            "updated_at",
        ]

    def validate_lines(self, lines):
        seen_line_numbers = set()
        for index, line_data in enumerate(lines, start=1):
            line_no = line_data.get("line_no", index)
            if line_no in seen_line_numbers:
                raise serializers.ValidationError(
                    f"Duplicate repair line number {line_no}."
                )
            seen_line_numbers.add(line_no)
        return lines

    def create(self, validated_data):
        lines_data = validated_data.pop("lines", [])
        try:
            with transaction.atomic():
                repair_request = RepairRequest.objects.create(**validated_data)
                for index, line_data in enumerate(lines_data, start=1):
                    line_data.pop("repair_request", None)
                    line_no = line_data.pop("line_no", index)
                    line = RepairRequestLine.objects.create(
                        repair_request=repair_request,
                        line_no=line_no,
                        **line_data,
                    )
                    from apps.repairs.services import create_repair_units_for_line

                    create_repair_units_for_line(line)
            return repair_request
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict)
            raise serializers.ValidationError(exc.messages)
        except IntegrityError as exc:
            raise serializers.ValidationError({"lines": str(exc)})

    def update(self, instance, validated_data):
        if "lines" in validated_data:
            raise serializers.ValidationError(
                {"lines": "Updating lines through repair request is not supported."}
            )
        return super().update(instance, validated_data)


class RepairDiagnosticsSerializer(serializers.Serializer):
    is_warranty = serializers.BooleanField()
    failure_reason = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    photos = serializers.ListField(
        child=serializers.CharField(allow_blank=False),
        required=False,
        default=list,
    )


class RepairSalesDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=RepairRequestLine.CustomerDecision.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    assignee = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        required=False,
        allow_null=True,
    )

    def validate(self, attrs):
        return attrs


class RepairUnitSalesDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            RepairUnit.CustomerDecision.REPAIR,
            RepairUnit.CustomerDecision.RETURN_UNREPAIRED,
        ]
    )
    reason = serializers.CharField(required=False, allow_blank=True, default="")
    assignee = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        required=False,
        allow_null=True,
    )

    def validate(self, attrs):
        return attrs


class RepairTaskStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=RepairTask.Status.choices)
    quantity_done = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.000"),
        required=False,
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
