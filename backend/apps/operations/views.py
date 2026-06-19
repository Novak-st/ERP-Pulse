from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from apps.operations.models import Operation, RoutingStep
from apps.operations.serializers import OperationSerializer, RoutingStepSerializer


class OperationViewSet(ModelViewSet):
    queryset = Operation.objects.order_by("code")
    serializer_class = OperationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active", "department"]
    search_fields = ["code", "name", "department"]
    ordering_fields = ["code", "name", "department", "created_at"]


class RoutingStepViewSet(ModelViewSet):
    queryset = (
        RoutingStep.objects.select_related("specification", "operation")
        .order_by("specification__code", "step_no")
    )
    serializer_class = RoutingStepSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["specification", "operation", "is_active"]
    search_fields = ["specification__code", "operation__code", "operation__name"]
    ordering_fields = ["specification__code", "step_no", "created_at"]
