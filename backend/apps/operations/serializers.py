from rest_framework import serializers

from apps.operations.models import Operation, RoutingStep


class OperationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Operation
        fields = [
            "id",
            "code",
            "name",
            "department",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class RoutingStepSerializer(serializers.ModelSerializer):
    operation_code = serializers.CharField(source="operation.code", read_only=True)
    operation_name = serializers.CharField(source="operation.name", read_only=True)
    department = serializers.CharField(source="operation.department", read_only=True)

    class Meta:
        model = RoutingStep
        fields = [
            "id",
            "specification",
            "step_no",
            "operation",
            "operation_code",
            "operation_name",
            "department",
            "planned_minutes",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]
