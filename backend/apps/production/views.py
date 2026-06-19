from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from django.db.models import Exists, F, OuterRef, Q
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.accounts.access import action_scope, can_delete_in_module, view_scope
from apps.accounts.models import ModuleAccessRule
from apps.common.models import FileAttachment
from apps.purchasing.serializers import FileAttachmentSerializer
from apps.production.models import MicroelectronicsTag, ProductionOrder, ProductionOrderLine
from apps.production.serializers import (
    MicroelectronicsTagSerializer,
    MicroelectronicsReceiptSerializer,
    MicroelectronicsScrapSerializer,
    MicroelectronicsStartSerializer,
    MicroelectronicsTransferSerializer,
    MicroelectronicsWipMovementSerializer,
    ProductionOrderCreateWithLinesSerializer,
    ProductionOrderLineSerializer,
    ProductionOrderLineReadySerializer,
    ProductionOrderLineShipmentSerializer,
    ProductionOrderLineStatusSerializer,
    ProductionOrderListSerializer,
    ProductionOrderReadySerializer,
    ProductionOrderSerializer,
    ProductionOrderStatusSerializer,
    ProductionShipmentSerializer,
    SubProductionCreateSerializer,
)
from apps.production.microelectronics import (
    microelectronics_defect_report_rows,
    receive_microelectronics_ready_quantity,
    record_microelectronics_final_scrap,
    start_microelectronics_batch,
    transfer_microelectronics_wip,
)
from apps.production.services import (
    analyze_order_availability,
    availability_status_from_report,
    cancel_order_line_reserve,
    create_stock_production_from_shortage,
    create_tasks_for_order_line,
    create_tasks_for_order,
    delete_production_order,
    complete_order_line_status,
    preview_order_line_cancel_reserve_transition,
    preview_order_line_ready_transition,
    preview_order_line_reserve_transition,
    preview_order_line_reverse_ready_transition,
    preview_order_status_transition,
    reserve_order_line,
    reverse_order_line_ready,
    ship_order_line,
    update_order_line_status,
    update_order_status,
)


def reject_standard_ready_for_microelectronics_order(order):
    if order.production_area == ProductionOrder.ProductionArea.MICROELECTRONICS:
        raise ValueError("Use microelectronics WIP receipt for microelectronics orders.")


def reject_standard_ready_for_microelectronics_line(order_line):
    reject_standard_ready_for_microelectronics_order(order_line.order)


def _module_for_production_area(production_area):
    if production_area == ProductionOrder.ProductionArea.MICROELECTRONICS:
        return ModuleAccessRule.Module.MICROELECTRONICS
    return ModuleAccessRule.Module.PRODUCTION


def _module_for_order(order):
    return _module_for_production_area(order.production_area)


class ProductionOrderViewSet(ModelViewSet):
    queryset = ProductionOrder.objects.all()
    serializer_class = ProductionOrderSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filterset_fields = ["author"]
    search_fields = ["number", "customer_order_number", "customer_name"]
    ordering_fields = ["number", "status", "planned_start_at", "planned_finish_at", "created_at"]

    def get_serializer_class(self):
        if self.action == "list":
            return ProductionOrderListSerializer
        return super().get_serializer_class()

    def check_permissions(self, request):
        super().check_permissions(request)

    def get_queryset(self):
        queryset = ProductionOrder.objects.select_related(
            "author",
            "source_order",
            "source_order_line",
            "source_component",
        ).order_by("-created_at")
        queryset = self._filter_queryset_by_module_view(queryset)
        if self.action == "list":
            statuses = self._status_filters()
            if statuses:
                queryset = queryset.filter(status__in=statuses)
            production_types = self._production_type_filters()
            if production_types:
                queryset = queryset.filter(production_type__in=production_types)
            production_areas = self._production_area_filters()
            if production_areas:
                queryset = queryset.filter(production_area__in=production_areas)
        if self.action == "list":
            return queryset.prefetch_related(
                "lines",
                "lines__item",
                "lines__item__base_unit",
                "lines__unit",
                "tasks",
                "microelectronics_tags",
                "microelectronics_stage_assignments__assignees",
            )
        return queryset.prefetch_related(
            "lines",
            "lines__item",
            "lines__item__base_unit",
            "lines__specification",
            "lines__specification__lines",
            "lines__specification__lines__component",
            "lines__warehouse",
            "lines__unit",
            "tasks",
            "microelectronics_tags",
            "microelectronics_stage_assignments__assignees",
        )

    def _filter_queryset_by_module_view(self, queryset):
        user = self.request.user
        production_scope = view_scope(user, ModuleAccessRule.Module.PRODUCTION)
        micro_scope = view_scope(user, ModuleAccessRule.Module.MICROELECTRONICS)
        visibility = Q(pk__in=[])
        if production_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(production_area=ProductionOrder.ProductionArea.GENERAL)
        elif production_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(production_area=ProductionOrder.ProductionArea.GENERAL)
                & (Q(author=user) | Q(tasks__assignee=user))
            )
        if micro_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
        elif micro_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
                & (
                    Q(author=user)
                    | Q(tasks__assignee=user)
                    | Q(
                        microelectronics_stage_assignments__status="active",
                        microelectronics_stage_assignments__assignees=user,
                    )
                )
            )
        return queryset.filter(visibility).distinct()

    def _module_from_request_data(self, request):
        return _module_for_production_area(
            request.data.get(
                "production_area",
                ProductionOrder.ProductionArea.GENERAL,
            )
        )

    def _ensure_module_action_all(self, module, message="You cannot modify this production order."):
        if action_scope(self.request.user, module) != ModuleAccessRule.Scope.ALL:
            raise PermissionDenied(message)

    def _ensure_can_mutate_order(self, order):
        self._ensure_module_action_all(_module_for_order(order))

    def _ensure_can_create_order(self, request):
        self._ensure_module_action_all(self._module_from_request_data(request))

    def _ensure_can_delete_order(self, order):
        module = _module_for_order(order)
        self._ensure_module_action_all(module)
        if not can_delete_in_module(self.request.user, module):
            raise PermissionDenied("You cannot delete this production order.")

    def _ensure_can_delete_missing_lines(self, order, lines_data):
        existing_line_numbers = set(order.lines.values_list("line_no", flat=True))
        next_line_numbers = {line_data["line_no"] for line_data in lines_data}
        if existing_line_numbers.issubset(next_line_numbers):
            return
        if not can_delete_in_module(self.request.user, _module_for_order(order)):
            raise PermissionDenied("You cannot delete production order lines.")

    def create(self, request, *args, **kwargs):
        self._ensure_can_create_order(request)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        order = self.get_object()
        self._ensure_can_mutate_order(order)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        order = self.get_object()
        self._ensure_can_mutate_order(order)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        order = self.get_object()
        self._ensure_can_delete_order(order)
        delete_production_order(order=order)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _status_filters(self):
        statuses = []
        for value in self.request.query_params.getlist("status"):
            statuses.extend(part.strip() for part in value.split(","))
        return [
            status
            for status in statuses
            if status and status != "all"
        ]

    def _production_area_filters(self):
        production_areas = []
        for value in self.request.query_params.getlist("production_area"):
            production_areas.extend(part.strip() for part in value.split(","))
        return [
            production_area
            for production_area in production_areas
            if production_area and production_area != "all"
        ]

    def _production_type_filters(self):
        production_types = []
        for value in self.request.query_params.getlist("production_type"):
            production_types.extend(part.strip() for part in value.split(","))
        return [
            production_type
            for production_type in production_types
            if production_type and production_type != "all"
        ]

    @action(detail=False, methods=["get"], url_path="kpis")
    def kpis(self, request):
        base_queryset = self._filter_queryset_by_module_view(
            ProductionOrder.objects.filter(production_area=ProductionOrder.ProductionArea.GENERAL)
        )
        ready_line_statuses = [
            ProductionOrderLine.Status.DONE,
            ProductionOrderLine.Status.PARTIALLY_SHIPPED,
            ProductionOrderLine.Status.SHIPPED,
        ]
        order_lines = ProductionOrderLine.objects.filter(order=OuterRef("pk"))
        unready_lines = order_lines.exclude(status__in=ready_line_statuses)
        overdue_queryset = base_queryset.annotate(
            has_lines=Exists(order_lines),
            has_unready_lines=Exists(unready_lines),
        ).filter(
            has_lines=True,
            has_unready_lines=True,
            planned_finish_at__date__lt=timezone.localdate(),
        )

        return Response(
            {
                "in_work": base_queryset.filter(status=ProductionOrder.Status.IN_WORK).count(),
                "company_io_technology": base_queryset.filter(company__iexact="ИО Технолоджи").count(),
                "company_io_solar": base_queryset.filter(company__iexact="ИО Солар").count(),
                "overdue": overdue_queryset.count(),
                "ready": base_queryset.filter(status=ProductionOrder.Status.READY).count(),
                "shipped": base_queryset.filter(status=ProductionOrder.Status.SHIPPED).count(),
                "shipped_late": base_queryset.filter(
                    status=ProductionOrder.Status.SHIPPED,
                    planned_finish_at__isnull=False,
                    actual_shipped_at__isnull=False,
                    actual_shipped_at__gt=F("planned_finish_at"),
                ).count(),
            }
        )

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

    def _uploaded_files(self, request):
        return request.FILES.getlist("files") or request.FILES.getlist("file")

    def _target_content_type(self, target):
        return ContentType.objects.get_for_model(target, for_concrete_model=False)

    def _attachments_for(self, target):
        return FileAttachment.objects.filter(
            target_content_type=self._target_content_type(target),
            object_id=target.pk,
        )

    def _create_attachment(self, target, uploaded_file, user):
        return FileAttachment.objects.create(
            target_content_type=self._target_content_type(target),
            object_id=target.pk,
            uploaded_by=user,
            file=uploaded_file,
            original_name=uploaded_file.name,
            mime_type=getattr(uploaded_file, "content_type", "") or "",
            size=uploaded_file.size,
        )

    def _delete_attachment(self, target, attachment_id):
        attachment = self._attachments_for(target).get(pk=attachment_id)
        if attachment.file:
            attachment.file.delete(save=False)
        attachment.delete()

    def _fresh_order_response(self, order):
        fresh_order = self.get_queryset().get(pk=order.pk)
        return Response(self.get_serializer(fresh_order).data, status=status.HTTP_200_OK)

    def _single_order_line(self, order):
        lines = list(order.lines.all())
        if len(lines) != 1:
            raise ValueError("Microelectronics WIP MVP supports exactly one order line.")
        return lines[0]

    @action(detail=False, methods=["post"], url_path="create_with_lines")
    def create_with_lines(self, request):
        self._ensure_can_create_order(request)
        serializer = ProductionOrderCreateWithLinesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save(author=request.user)
        return Response(
            self.get_serializer(order).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["put"], url_path="update_with_lines")
    def update_with_lines(self, request, pk=None):
        order = self.get_object()
        self._ensure_can_mutate_order(order)
        serializer = ProductionOrderCreateWithLinesSerializer(order, data=request.data)
        serializer.is_valid(raise_exception=True)
        self._ensure_can_delete_missing_lines(order, serializer.validated_data["lines"])
        updated_order = serializer.save(author=order.author)
        if getattr(updated_order, "_production_lines_changed", True):
            updated_order.availability_status = ProductionOrder.AvailabilityStatus.NOT_CHECKED
            updated_order.availability_checked_at = None
            updated_order.save(update_fields=["availability_status", "availability_checked_at", "updated_at"])
        return Response(self.get_serializer(updated_order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get", "post"], url_path="files")
    def files(self, request, pk=None):
        order = self.get_object()
        if request.method == "GET":
            attachments = self._attachments_for(order).select_related(
                "uploaded_by",
                "target_content_type",
            )
            serializer = FileAttachmentSerializer(
                attachments,
                many=True,
                context=self.get_serializer_context(),
            )
            return Response(serializer.data)

        self._ensure_can_mutate_order(order)
        files = self._uploaded_files(request)
        if not files:
            return Response({"files": "This field is required."}, status=status.HTTP_400_BAD_REQUEST)
        attachments = [
            self._create_attachment(order, uploaded_file, request.user)
            for uploaded_file in files
        ]
        serializer = FileAttachmentSerializer(
            attachments,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"files/(?P<attachment_id>[^/.]+)")
    def file_detail(self, request, pk=None, attachment_id=None):
        order = self.get_object()
        self._ensure_can_mutate_order(order)
        try:
            self._delete_attachment(order, attachment_id)
        except FileAttachment.DoesNotExist:
            return Response({"detail": "File not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def analyze(self, request, pk=None):
        order = self.get_object()
        self._ensure_can_mutate_order(order)
        report = analyze_order_availability(order=order)
        order.availability_status = availability_status_from_report(report)
        order.availability_checked_at = timezone.now()
        order.save(update_fields=["availability_status", "availability_checked_at", "updated_at"])
        return Response(report)

    @action(detail=True, methods=["get"], url_path="material_requirements")
    def material_requirements(self, request, pk=None):
        return Response(analyze_order_availability(order=self.get_object()))

    @action(detail=True, methods=["post"], url_path="generate_tasks")
    def generate_tasks(self, request, pk=None):
        self._ensure_can_mutate_order(self.get_object())
        tasks = create_tasks_for_order(order=self.get_object())
        return Response({"created": len(tasks)})

    @action(detail=True, methods=["post"], url_path="create_sub_production")
    def create_sub_production(self, request, pk=None):
        source_order = self.get_object()
        self._ensure_can_mutate_order(source_order)
        serializer = SubProductionCreateSerializer(
            data=request.data,
            context={"source_order": source_order},
        )
        serializer.is_valid(raise_exception=True)
        try:
            child_order = create_stock_production_from_shortage(
                source_order=source_order,
                source_order_line=serializer.validated_data["source_order_line"],
                component=serializer.validated_data["component"],
                specification=serializer.validated_data["specification"],
                warehouse=serializer.validated_data["warehouse"],
                shortage_quantity=serializer.validated_data["shortage_quantity"],
                planned_quantity=serializer.validated_data["planned_quantity"],
                author=request.user,
                notes=serializer.validated_data.get("notes", ""),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            self.get_serializer(child_order).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], url_path="sub_productions")
    def sub_productions(self, request, pk=None):
        source_order = self.get_object()
        queryset = (
            ProductionOrder.objects.select_related(
                "author",
                "source_order",
                "source_order_line",
                "source_component",
            )
            .prefetch_related("lines", "tasks")
            .filter(source_order=source_order)
            .order_by("number", "created_at")
        )
        serializer = ProductionOrderListSerializer(
            queryset,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data)

    @action(detail=True, methods=["post"], url_path="microelectronics_start")
    def microelectronics_start(self, request, pk=None):
        order = self.get_object()
        self._ensure_module_action_all(ModuleAccessRule.Module.MICROELECTRONICS)
        serializer = MicroelectronicsStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            start_microelectronics_batch(
                order,
                target_stage=serializer.validated_data["target_stage"],
                actor=request.user,
                comment=serializer.validated_data.get("comment", ""),
                assignees=serializer.validated_data.get("assignees"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return self._fresh_order_response(order)

    @action(detail=True, methods=["post"], url_path="microelectronics_transfer")
    def microelectronics_transfer(self, request, pk=None):
        order = self.get_object()
        serializer = MicroelectronicsTransferSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self._ensure_can_transfer_microelectronics(
            order,
            serializer.validated_data["source_stage"],
        )
        try:
            transfer_microelectronics_wip(
                order,
                source_stage=serializer.validated_data["source_stage"],
                target_stage=serializer.validated_data["target_stage"],
                quantity=serializer.validated_data["quantity"],
                actor=request.user,
                comment=serializer.validated_data.get("comment", ""),
                assignees=serializer.validated_data.get("assignees"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return self._fresh_order_response(order)

    @action(detail=True, methods=["post"], url_path="microelectronics_receive")
    def microelectronics_receive(self, request, pk=None):
        order = self.get_object()
        self._ensure_module_action_all(ModuleAccessRule.Module.MICROELECTRONICS)
        serializer = MicroelectronicsReceiptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            receive_microelectronics_ready_quantity(
                self._single_order_line(order),
                quantity=serializer.validated_data["quantity"],
                actor=request.user,
                comment=serializer.validated_data.get("comment", ""),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return self._fresh_order_response(order)

    @action(detail=True, methods=["post"], url_path="microelectronics_scrap")
    def microelectronics_scrap(self, request, pk=None):
        order = self.get_object()
        self._ensure_module_action_all(ModuleAccessRule.Module.MICROELECTRONICS)
        serializer = MicroelectronicsScrapSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record_microelectronics_final_scrap(
                self._single_order_line(order),
                source_stage=serializer.validated_data["source_stage"],
                quantity=serializer.validated_data["quantity"],
                actor=request.user,
                reason=serializer.validated_data["reason"],
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return self._fresh_order_response(order)

    @action(detail=False, methods=["get"], url_path="microelectronics_defects")
    def microelectronics_defects(self, request):
        scope = view_scope(request.user, ModuleAccessRule.Module.MICROELECTRONICS)
        if scope == ModuleAccessRule.Scope.NONE:
            return Response([], status=status.HTTP_200_OK)
        rows = microelectronics_defect_report_rows()
        if scope == ModuleAccessRule.Scope.OWN:
            visible_order_ids = set(
                self._filter_queryset_by_module_view(
                    ProductionOrder.objects.filter(
                        production_area=ProductionOrder.ProductionArea.MICROELECTRONICS
                    )
                ).values_list("id", flat=True)
            )
            rows = [row for row in rows if row["order_id"] in visible_order_ids]
        return Response(rows, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="microelectronics_history")
    def microelectronics_history(self, request, pk=None):
        order = self.get_object()
        queryset = order.microelectronics_wip_movements.select_related(
            "actor",
            "order_line",
            "order_line__item",
        ).prefetch_related("stage_assignments__assignees").order_by("created_at", "id")
        serializer = MicroelectronicsWipMovementSerializer(
            queryset,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def reserve(self, request, pk=None):
        self._ensure_can_mutate_order(self.get_object())
        order = update_order_status(
            order=self.get_object(),
            status=ProductionOrder.Status.IN_WORK,
        )
        return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="mark_ready")
    def mark_ready(self, request, pk=None):
        serializer = ProductionOrderReadySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_order = self.get_object()
        self._ensure_can_mutate_order(target_order)
        try:
            reject_standard_ready_for_microelectronics_order(target_order)
            order = update_order_status(
                order=target_order,
                status=ProductionOrder.Status.READY,
                places_count=serializer.validated_data.get("places_count"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def ship(self, request, pk=None):
        self._ensure_can_mutate_order(self.get_object())
        order = update_order_status(
            order=self.get_object(),
            status=ProductionOrder.Status.SHIPPED,
        )
        return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        serializer = ProductionOrderStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_order = self.get_object()
        self._ensure_can_mutate_order(target_order)
        try:
            if serializer.validated_data["status"] == ProductionOrder.Status.READY:
                reject_standard_ready_for_microelectronics_order(target_order)
            order = update_order_status(
                order=target_order,
                status=serializer.validated_data["status"],
                places_count=serializer.validated_data.get("places_count"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="status_preview")
    def status_preview(self, request, pk=None):
        serializer = ProductionOrderStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_order = self.get_object()
        try:
            if serializer.validated_data["status"] == ProductionOrder.Status.READY:
                reject_standard_ready_for_microelectronics_order(target_order)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            preview_order_status_transition(
                order=target_order,
                status=serializer.validated_data["status"],
            )
        )

    def _ensure_can_transfer_microelectronics(self, order, source_stage):
        scope = action_scope(self.request.user, ModuleAccessRule.Module.MICROELECTRONICS)
        if scope == ModuleAccessRule.Scope.ALL:
            return
        if scope == ModuleAccessRule.Scope.OWN and order.microelectronics_stage_assignments.filter(
            stage=source_stage,
            status="active",
            assignees=self.request.user,
        ).exists():
            return
        raise PermissionDenied("You cannot transfer this microelectronics stage.")


class MicroelectronicsTagViewSet(ModelViewSet):
    queryset = MicroelectronicsTag.objects.order_by("sort_order", "name")
    serializer_class = MicroelectronicsTagSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active"]
    search_fields = ["name"]
    ordering_fields = ["sort_order", "name", "created_at"]

    def get_queryset(self):
        if (
            view_scope(self.request.user, ModuleAccessRule.Module.MICROELECTRONICS)
            == ModuleAccessRule.Scope.NONE
        ):
            return MicroelectronicsTag.objects.none()
        return super().get_queryset()

    def _ensure_can_mutate_tags(self):
        if (
            action_scope(self.request.user, ModuleAccessRule.Module.MICROELECTRONICS)
            != ModuleAccessRule.Scope.ALL
        ):
            raise PermissionDenied("You cannot modify microelectronics tags.")

    def create(self, request, *args, **kwargs):
        self._ensure_can_mutate_tags()
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self._ensure_can_mutate_tags()
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        self._ensure_can_mutate_tags()
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        self._ensure_can_mutate_tags()
        if not can_delete_in_module(self.request.user, ModuleAccessRule.Module.MICROELECTRONICS):
            raise PermissionDenied("You cannot delete microelectronics tags.")
        return super().destroy(request, *args, **kwargs)


class ProductionOrderLineViewSet(ModelViewSet):
    queryset = (
        ProductionOrderLine.objects.select_related(
            "order",
            "item",
            "specification",
            "warehouse",
            "unit",
        )
        .prefetch_related("specification__lines__component")
        .order_by("order__number", "line_no")
    )
    serializer_class = ProductionOrderLineSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["order", "status", "item", "warehouse"]
    search_fields = ["order__number", "item__sku", "item__name"]
    ordering_fields = ["order__number", "line_no", "status", "created_at"]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        production_scope = view_scope(user, ModuleAccessRule.Module.PRODUCTION)
        micro_scope = view_scope(user, ModuleAccessRule.Module.MICROELECTRONICS)
        visibility = Q(pk__in=[])
        if production_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
        elif production_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
                & (Q(order__author=user) | Q(order__tasks__assignee=user))
            )
        if micro_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
        elif micro_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
                & (
                    Q(order__author=user)
                    | Q(order__tasks__assignee=user)
                    | Q(
                        order__microelectronics_stage_assignments__status="active",
                        order__microelectronics_stage_assignments__assignees=user,
                    )
                )
            )
        return queryset.filter(visibility).distinct()

    def _ensure_can_mutate_line(self, order_line):
        if (
            action_scope(self.request.user, _module_for_order(order_line.order))
            != ModuleAccessRule.Scope.ALL
        ):
            raise PermissionDenied("You cannot modify this production order line.")

    def _ensure_can_delete_line(self, order_line):
        self._ensure_can_mutate_line(order_line)
        if not can_delete_in_module(self.request.user, _module_for_order(order_line.order)):
            raise PermissionDenied("You cannot delete this production order line.")

    def perform_create(self, serializer):
        order = serializer.validated_data["order"]
        if action_scope(self.request.user, _module_for_order(order)) != ModuleAccessRule.Scope.ALL:
            raise PermissionDenied("You cannot create production order lines.")
        serializer.save()

    def update(self, request, *args, **kwargs):
        order_line = self.get_object()
        self._ensure_can_mutate_line(order_line)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        order_line = self.get_object()
        self._ensure_can_mutate_line(order_line)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        order_line = self.get_object()
        self._ensure_can_delete_line(order_line)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        serializer = ProductionOrderLineStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self._ensure_can_mutate_line(self.get_object())
        order_line = update_order_line_status(
            order_line=self.get_object(),
            status=serializer.validated_data["status"],
        )
        return Response(
            ProductionOrderLineSerializer(order_line, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"])
    def reserve(self, request, pk=None):
        order_line = self.get_object()
        self._ensure_can_mutate_line(order_line)
        try:
            reserve_order_line(order_line=order_line)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        order_line.refresh_from_db()
        return Response(
            ProductionOrderLineSerializer(order_line, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="reserve_preview")
    def reserve_preview(self, request, pk=None):
        return Response(preview_order_line_reserve_transition(order_line=self.get_object()))

    @action(detail=True, methods=["post"], url_path="cancel_reserve")
    def cancel_reserve(self, request, pk=None):
        self._ensure_can_mutate_line(self.get_object())
        try:
            order_line = cancel_order_line_reserve(order_line=self.get_object())
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            ProductionOrderLineSerializer(order_line, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="cancel_reserve_preview")
    def cancel_reserve_preview(self, request, pk=None):
        try:
            preview = preview_order_line_cancel_reserve_transition(order_line=self.get_object())
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(preview)

    @action(detail=True, methods=["post"], url_path="mark_ready")
    def mark_ready(self, request, pk=None):
        serializer = ProductionOrderLineReadySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order_line = self.get_object()
        self._ensure_can_mutate_line(order_line)
        try:
            reject_standard_ready_for_microelectronics_line(order_line)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            order_line = complete_order_line_status(
                order_line=order_line,
                quantity=serializer.validated_data.get("quantity"),
                places_count=serializer.validated_data.get("places_count"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            ProductionOrderLineSerializer(order_line, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="mark_ready_preview")
    def mark_ready_preview(self, request, pk=None):
        serializer = ProductionOrderLineReadySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order_line = self.get_object()
        try:
            reject_standard_ready_for_microelectronics_line(order_line)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            preview = preview_order_line_ready_transition(
                order_line=order_line,
                quantity=serializer.validated_data.get("quantity"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(preview)

    @action(detail=True, methods=["post"], url_path="reverse_ready")
    def reverse_ready(self, request, pk=None):
        order_line = self.get_object()
        self._ensure_can_mutate_line(order_line)
        try:
            reject_standard_ready_for_microelectronics_line(order_line)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        try:
            order_line = reverse_order_line_ready(order_line=order_line)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            ProductionOrderLineSerializer(order_line, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="reverse_ready_preview")
    def reverse_ready_preview(self, request, pk=None):
        order_line = self.get_object()
        try:
            reject_standard_ready_for_microelectronics_line(order_line)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        try:
            preview = preview_order_line_reverse_ready_transition(order_line=order_line)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(preview)

    @action(detail=True, methods=["post"], url_path="generate_tasks")
    def generate_tasks(self, request, pk=None):
        self._ensure_can_mutate_line(self.get_object())
        tasks = create_tasks_for_order_line(order_line=self.get_object())
        return Response({"created": len(tasks)}, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def ship(self, request, pk=None):
        serializer = ProductionOrderLineShipmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self._ensure_can_mutate_line(self.get_object())
        try:
            shipment = ship_order_line(
                order_line=self.get_object(),
                quantity=serializer.validated_data.get("quantity"),
                notes=serializer.validated_data.get("notes", ""),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            ProductionShipmentSerializer(shipment).data,
            status=status.HTTP_201_CREATED,
        )
