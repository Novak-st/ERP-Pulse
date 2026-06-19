from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework import status as drf_status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from apps.accounts.access import action_scope, can_delete_in_module, view_scope
from apps.accounts.models import User
from apps.accounts.models import ModuleAccessRule
from apps.common.models import FileAttachment
from apps.purchasing.serializers import FileAttachmentSerializer
from apps.repairs.diagnostics_act import (
    DOCX_MIME_TYPE,
    build_diagnostics_act_docx,
    diagnostics_act_filename,
)
from apps.repairs.models import (
    RepairRequest,
    RepairRequestEvent,
    RepairRequestLine,
    RepairUnit,
    RepairTask,
)
from apps.repairs.serializers import (
    RepairDiagnosticsSerializer,
    RepairRequestEventSerializer,
    RepairRequestLineSerializer,
    RepairRequestSerializer,
    RepairSalesDecisionSerializer,
    RepairUnitSalesDecisionSerializer,
    RepairUnitSerializer,
    RepairTaskSerializer,
    RepairTaskStatusSerializer,
)
from apps.repairs.services import (
    create_repair_units_for_line,
    mark_repair_request_awaiting_customer_approval,
    mark_repair_request_shipped,
    record_line_diagnostics,
    record_repair_event,
    record_sales_decision,
    record_unit_sales_decision,
    send_repair_request_to_sales,
    sync_repair_line_status_from_units,
    sync_repair_request_status,
    update_repair_task_status,
)


def _is_admin_or_dispatcher(user):
    return user.is_staff or user.is_superuser or user.has_role(User.ROLE_DISPATCHER)


def _repair_action_scope(user):
    return action_scope(user, ModuleAccessRule.Module.REPAIRS)


def _repair_view_scope(user):
    return view_scope(user, ModuleAccessRule.Module.REPAIRS)


def _is_own_repair_request(repair_request, user):
    return (
        repair_request.created_by_id == user.id
        or repair_request.accepted_by_id == user.id
        or repair_request.sales_assignee_id == user.id
        or repair_request.lines.filter(tasks__assignee=user).exists()
    )


def _can_mutate_repair_request(user, repair_request):
    scope = _repair_action_scope(user)
    if scope == ModuleAccessRule.Scope.ALL:
        return True
    if scope == ModuleAccessRule.Scope.OWN:
        return _is_own_repair_request(repair_request, user)
    return False


def _ensure_repair_action_all(user, message="You cannot modify this repair request."):
    if _repair_action_scope(user) != ModuleAccessRule.Scope.ALL:
        raise PermissionDenied(message)


def _ensure_can_mutate_repair_request(user, repair_request):
    if not _can_mutate_repair_request(user, repair_request):
        raise PermissionDenied("You cannot modify this repair request.")


def _validation_error(exc):
    if hasattr(exc, "message_dict"):
        return ValidationError(exc.message_dict)
    return ValidationError(getattr(exc, "messages", [str(exc)]))


def _visible_repair_requests(user):
    queryset = (
        RepairRequest.objects.select_related("created_by", "accepted_by", "sales_assignee")
        .prefetch_related(
            "lines",
            "lines__item",
            "lines__units",
            "lines__tasks",
            "lines__tasks__assignee",
        )
        .order_by("-received_at", "-created_at")
    )
    scope = _repair_view_scope(user)
    if scope == ModuleAccessRule.Scope.ALL:
        return queryset.distinct()
    if scope == ModuleAccessRule.Scope.OWN:
        return queryset.filter(
            Q(created_by=user)
            | Q(accepted_by=user)
            | Q(sales_assignee=user)
            | Q(lines__tasks__assignee=user)
        ).distinct()
    return queryset.none()


def _can_record_diagnostics(user, line):
    scope = _repair_action_scope(user)
    if scope == ModuleAccessRule.Scope.ALL:
        return _is_admin_or_dispatcher(user)
    if scope == ModuleAccessRule.Scope.OWN:
        return user.has_role(User.ROLE_EMPLOYEE) and line.tasks.filter(assignee=user).exists()
    return False


def _can_record_unit_diagnostics(user, unit):
    return _can_record_diagnostics(user, unit.repair_line)


class RepairRequestViewSet(ModelViewSet):
    serializer_class = RepairRequestSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filterset_fields = ["status", "sales_assignee", "created_by", "accepted_by"]
    search_fields = [
        "display_number",
        "number",
        "client_name",
        "client_contact",
        "lines__equipment_name",
        "lines__serial_number",
        "lines__item__sku",
        "lines__item__name",
    ]
    ordering_fields = ["display_number", "number", "status", "received_at", "created_at"]

    def get_queryset(self):
        return _visible_repair_requests(self.request.user)

    def _uploaded_files(self, request):
        return request.FILES.getlist("files") or request.FILES.getlist("file")

    def _target_content_type(self, target):
        return ContentType.objects.get_for_model(target, for_concrete_model=False)

    def _attachments_for(self, target):
        return FileAttachment.objects.filter(
            target_content_type=self._target_content_type(target),
            object_id=target.pk,
        )

    def _create_attachment(self, target, uploaded_file):
        return FileAttachment.objects.create(
            target_content_type=self._target_content_type(target),
            object_id=target.pk,
            uploaded_by=self.request.user,
            file=uploaded_file,
            original_name=uploaded_file.name,
            mime_type=getattr(uploaded_file, "content_type", "") or "",
            size=uploaded_file.size,
        )

    def _create_generated_attachment(self, target, filename, content, mime_type):
        file_content = ContentFile(content)
        file_content.name = filename
        return FileAttachment.objects.create(
            target_content_type=self._target_content_type(target),
            object_id=target.pk,
            uploaded_by=self.request.user,
            file=file_content,
            original_name=filename,
            mime_type=mime_type,
            size=len(content),
        )

    def _delete_attachment(self, target, attachment_id):
        attachment = self._attachments_for(target).get(pk=attachment_id)
        if attachment.file:
            attachment.file.delete(save=False)
        attachment.delete()

    def perform_create(self, serializer):
        _ensure_repair_action_all(self.request.user, "Only full repair access can create repair requests.")
        if not _is_admin_or_dispatcher(self.request.user):
            raise PermissionDenied("Only dispatchers can create repair requests.")
        repair_request = serializer.save(
            created_by=self.request.user,
            accepted_by=self.request.user,
        )
        record_repair_event(
            repair_request,
            RepairRequestEvent.EventType.CREATED,
            actor=self.request.user,
            comment="Repair request created",
        )

    def perform_update(self, serializer):
        _ensure_repair_action_all(self.request.user)
        if not _is_admin_or_dispatcher(self.request.user):
            raise PermissionDenied("Only dispatchers can update repair requests.")
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        _ensure_repair_action_all(request.user, "Only full repair access can delete repair requests.")
        if not can_delete_in_module(request.user, ModuleAccessRule.Module.REPAIRS):
            raise PermissionDenied("You cannot delete repair requests.")
        if not _is_admin_or_dispatcher(request.user):
            raise PermissionDenied("Only dispatchers can delete repair requests.")
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["get"], url_path="events")
    def events(self, request, pk=None):
        repair_request = self.get_object()
        events = repair_request.events.select_related("actor").order_by("-created_at", "-id")
        return Response(RepairRequestEventSerializer(events, many=True).data)

    @action(detail=True, methods=["get", "post"], url_path="files")
    def files(self, request, pk=None):
        repair_request = self.get_object()
        if request.method == "GET":
            attachments = self._attachments_for(repair_request).select_related(
                "uploaded_by",
                "target_content_type",
            )
            serializer = FileAttachmentSerializer(
                attachments,
                many=True,
                context=self.get_serializer_context(),
            )
            return Response(serializer.data)

        _ensure_can_mutate_repair_request(request.user, repair_request)
        files = self._uploaded_files(request)
        if not files:
            return Response({"files": "This field is required."}, status=drf_status.HTTP_400_BAD_REQUEST)
        attachments = [self._create_attachment(repair_request, uploaded_file) for uploaded_file in files]
        serializer = FileAttachmentSerializer(
            attachments,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data, status=drf_status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"files/(?P<attachment_id>[^/.]+)")
    def file_detail(self, request, pk=None, attachment_id=None):
        repair_request = self.get_object()
        _ensure_can_mutate_repair_request(request.user, repair_request)
        try:
            self._delete_attachment(repair_request, attachment_id)
        except FileAttachment.DoesNotExist:
            return Response({"detail": "File not found."}, status=drf_status.HTTP_404_NOT_FOUND)
        return Response(status=drf_status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="diagnostics-act")
    def diagnostics_act(self, request, pk=None):
        repair_request = self.get_object()
        _ensure_repair_action_all(request.user, "Only full repair access can generate diagnostics acts.")
        if not _is_admin_or_dispatcher(request.user):
            raise PermissionDenied("Only dispatchers can generate diagnostics acts.")
        try:
            content = build_diagnostics_act_docx(repair_request)
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        attachment = self._create_generated_attachment(
            repair_request,
            diagnostics_act_filename(repair_request),
            content,
            DOCX_MIME_TYPE,
        )
        record_repair_event(
            repair_request,
            RepairRequestEvent.EventType.DIAGNOSTICS_ACT_GENERATED,
            actor=request.user,
            comment="Diagnostics act generated",
            payload={"attachment_id": attachment.id, "filename": attachment.original_name},
        )
        serializer = FileAttachmentSerializer(
            attachment,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data, status=drf_status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="send-to-sales")
    def send_to_sales(self, request, pk=None):
        repair_request = self.get_object()
        _ensure_repair_action_all(request.user, "Only full repair access can send repair requests to sales.")
        if not _is_admin_or_dispatcher(request.user):
            raise PermissionDenied("Only dispatchers can send repair requests to sales.")
        try:
            updated_request = send_repair_request_to_sales(
                repair_request,
                actor=request.user,
            )
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        return Response(self.get_serializer(updated_request).data)

    @action(detail=True, methods=["post"], url_path="awaiting-customer-approval")
    def awaiting_customer_approval(self, request, pk=None):
        repair_request = self.get_object()
        _ensure_can_mutate_repair_request(request.user, repair_request)
        if not _is_admin_or_dispatcher(request.user):
            if not request.user.has_role(User.ROLE_SALES):
                raise PermissionDenied("Only sales users can request customer approval.")
            if repair_request.sales_assignee_id not in {None, request.user.id}:
                raise PermissionDenied("This repair request is assigned to another sales user.")
        try:
            updated_request = mark_repair_request_awaiting_customer_approval(
                repair_request,
                actor=request.user,
            )
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        return Response(self.get_serializer(updated_request).data)

    @action(detail=True, methods=["post"], url_path="ship")
    def ship(self, request, pk=None):
        repair_request = self.get_object()
        _ensure_repair_action_all(request.user, "Only full repair access can ship repair requests.")
        if not _is_admin_or_dispatcher(request.user):
            raise PermissionDenied("Only dispatchers can ship repair requests.")
        try:
            updated_request = mark_repair_request_shipped(
                repair_request,
                actor=request.user,
            )
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        return Response(self.get_serializer(updated_request).data)


class RepairRequestLineViewSet(ModelViewSet):
    serializer_class = RepairRequestLineSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["repair_request", "status", "warranty_status", "customer_decision", "item"]
    search_fields = [
        "repair_request__display_number",
        "repair_request__number",
        "equipment_name",
        "model_text",
        "serial_number",
        "item__sku",
        "item__name",
    ]
    ordering_fields = ["line_no", "status", "created_at"]

    def get_queryset(self):
        request_ids = _visible_repair_requests(self.request.user).values("id")
        return (
            RepairRequestLine.objects.select_related("repair_request", "item")
            .prefetch_related("tasks", "tasks__assignee")
            .filter(repair_request_id__in=request_ids)
            .order_by("repair_request__number", "line_no", "id")
        )

    def perform_create(self, serializer):
        _ensure_repair_action_all(self.request.user, "Only full repair access can add repair lines.")
        if not _is_admin_or_dispatcher(self.request.user):
            raise PermissionDenied("Only dispatchers can add repair lines.")
        try:
            with transaction.atomic():
                line = serializer.save()
                create_repair_units_for_line(line)
        except DjangoValidationError as exc:
            raise _validation_error(exc)

    def perform_update(self, serializer):
        _ensure_repair_action_all(self.request.user, "Only full repair access can update repair lines.")
        if not _is_admin_or_dispatcher(self.request.user):
            raise PermissionDenied("Only dispatchers can update repair lines.")
        serializer.save()

    @action(detail=True, methods=["post"], url_path="diagnostics")
    def diagnostics(self, request, pk=None):
        line = self.get_object()
        if not _can_record_diagnostics(request.user, line):
            raise PermissionDenied("Only dispatchers or assigned repair employees can record diagnostics.")
        serializer = RepairDiagnosticsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated_line = record_line_diagnostics(
                line,
                actor=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        return Response(self.get_serializer(updated_line).data)

    @action(detail=True, methods=["post"], url_path="sales-decision")
    def sales_decision(self, request, pk=None):
        line = self.get_object()
        _ensure_can_mutate_repair_request(request.user, line.repair_request)
        if not _is_admin_or_dispatcher(request.user):
            if not request.user.has_role(User.ROLE_SALES):
                raise PermissionDenied("Only sales users can record sales decisions.")
            if line.repair_request.sales_assignee_id not in {None, request.user.id}:
                raise PermissionDenied("This repair request is assigned to another sales user.")
        serializer = RepairSalesDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated_line, task = record_sales_decision(
                line,
                actor=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        data = self.get_serializer(updated_line).data
        data["created_task"] = RepairTaskSerializer(task).data if task else None
        return Response(data)


class RepairUnitViewSet(ModelViewSet):
    serializer_class = RepairUnitSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["repair_line", "status", "warranty_status", "customer_decision"]
    search_fields = [
        "number",
        "repair_line__repair_request__display_number",
        "repair_line__repair_request__number",
        "repair_line__equipment_name",
        "repair_line__item__sku",
        "repair_line__item__name",
    ]
    ordering_fields = ["unit_no", "status", "created_at"]

    def get_queryset(self):
        request_ids = _visible_repair_requests(self.request.user).values("id")
        return (
            RepairUnit.objects.select_related(
                "repair_line",
                "repair_line__repair_request",
                "repair_line__item",
            )
            .filter(repair_line__repair_request_id__in=request_ids)
            .order_by("repair_line__repair_request__number", "unit_no", "id")
        )

    def perform_create(self, serializer):
        raise PermissionDenied("Repair units are created from repair request lines.")

    def perform_update(self, serializer):
        unit = self.get_object()
        if not _can_record_unit_diagnostics(self.request.user, unit):
            raise PermissionDenied("Only dispatchers or assigned repair employees can update unit diagnostics.")
        diagnostic_fields = {
            "defect_description",
            "failure_reason",
            "repair_recommendation",
            "warranty_status",
        }
        if diagnostic_fields & set(serializer.validated_data):
            if unit.status not in {
                RepairUnit.Status.RECEIVED,
                RepairUnit.Status.DIAGNOSTICS,
            }:
                raise PermissionDenied("Diagnostics cannot be changed after sales handoff.")
        updated_unit = serializer.save()
        if diagnostic_fields & set(serializer.validated_data):
            if updated_unit.status == RepairUnit.Status.RECEIVED:
                updated_unit.status = RepairUnit.Status.DIAGNOSTICS
                updated_unit.save(update_fields=["status", "updated_at"])
            line = sync_repair_line_status_from_units(updated_unit.repair_line)
            sync_repair_request_status(line.repair_request)

    def destroy(self, request, *args, **kwargs):
        raise PermissionDenied("Repair units cannot be deleted directly.")

    @action(detail=True, methods=["post"], url_path="sales-decision")
    def sales_decision(self, request, pk=None):
        unit = self.get_object()
        repair_request = unit.repair_line.repair_request
        _ensure_can_mutate_repair_request(request.user, repair_request)
        if not _is_admin_or_dispatcher(request.user):
            if not request.user.has_role(User.ROLE_SALES):
                raise PermissionDenied("Only sales users can record sales decisions.")
            if repair_request.sales_assignee_id not in {None, request.user.id}:
                raise PermissionDenied("This repair request is assigned to another sales user.")
        serializer = RepairUnitSalesDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated_unit, task = record_unit_sales_decision(
                unit,
                actor=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        data = self.get_serializer(updated_unit).data
        data["created_task"] = RepairTaskSerializer(task).data if task else None
        return Response(data)


class RepairTaskViewSet(ModelViewSet):
    serializer_class = RepairTaskSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "assignee", "repair_line"]
    search_fields = [
        "repair_line__repair_request__display_number",
        "repair_line__repair_request__number",
        "repair_line__equipment_name",
        "repair_line__serial_number",
        "repair_line__item__sku",
        "repair_line__item__name",
    ]
    ordering_fields = ["status", "planned_start_at", "created_at"]

    def get_queryset(self):
        queryset = (
            RepairTask.objects.select_related(
                "repair_line",
                "repair_line__repair_request",
                "repair_line__item",
                "assignee",
            )
            .prefetch_related("executions", "executions__employee")
            .order_by("created_at", "id")
        )
        user = self.request.user
        scope = _repair_view_scope(user)
        if scope == ModuleAccessRule.Scope.ALL:
            return queryset
        if scope == ModuleAccessRule.Scope.OWN:
            visible_requests = _visible_repair_requests(user)
            return queryset.filter(repair_line__repair_request_id__in=visible_requests.values("id"))
        return queryset.none()

    def perform_create(self, serializer):
        _ensure_repair_action_all(self.request.user, "Only full repair access can create repair tasks.")
        if not _is_admin_or_dispatcher(self.request.user):
            raise PermissionDenied("Only dispatchers can create repair tasks.")
        line_id = serializer.validated_data["repair_line"].id
        try:
            with transaction.atomic():
                line = (
                    RepairRequestLine.objects.select_for_update()
                    .select_related("repair_request")
                    .prefetch_related("units", "tasks")
                    .get(pk=line_id)
                )
                line = sync_repair_line_status_from_units(line)
                if line.tasks.exclude(
                    status__in=[RepairTask.Status.DONE, RepairTask.Status.CANCELLED]
                ).exists():
                    raise ValidationError(
                        {"repair_line": "Repair line already has an open repair task."}
                    )
                if line.status not in {
                    RepairRequestLine.Status.WARRANTY_REPAIR,
                    RepairRequestLine.Status.APPROVED_REPAIR,
                }:
                    raise ValidationError(
                        {"repair_line": "Repair line is not approved for repair."}
                    )
                task = serializer.save(
                    repair_line=line,
                    planned_quantity=line.quantity,
                    status=RepairTask.Status.ASSIGNED,
                )
                RepairUnit.objects.filter(
                    repair_line=line,
                    status=RepairUnit.Status.APPROVED_REPAIR,
                ).update(status=RepairUnit.Status.REPAIRING)
                RepairUnit.objects.filter(
                    repair_line=line,
                    status__in=[RepairUnit.Status.RECEIVED, RepairUnit.Status.DIAGNOSTICS],
                    warranty_status=RepairUnit.WarrantyStatus.WARRANTY,
                ).update(status=RepairUnit.Status.REPAIRING)
                line.status = RepairRequestLine.Status.REPAIRING
                line.save(update_fields=["status", "updated_at"])
                record_repair_event(
                    line.repair_request,
                    RepairRequestEvent.EventType.REPAIR_TASK_CREATED,
                    actor=self.request.user,
                    line=line,
                    task=task,
                    comment="Repair task created",
                    payload={"assignee": task.assignee_id},
                )
                sync_repair_request_status(line.repair_request)
        except DjangoValidationError as exc:
            raise _validation_error(exc)

    def perform_update(self, serializer):
        _ensure_repair_action_all(self.request.user, "Only full repair access can update repair tasks.")
        if not _is_admin_or_dispatcher(self.request.user):
            raise PermissionDenied("Only dispatchers can update repair tasks.")
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        _ensure_repair_action_all(request.user, "Only full repair access can delete repair tasks.")
        if not _is_admin_or_dispatcher(request.user):
            raise PermissionDenied("Only dispatchers can delete repair tasks.")
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, methods=["get"], url_path="my")
    def my(self, request):
        tasks = self.get_queryset().filter(assignee=request.user)
        page = self.paginate_queryset(tasks)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        return Response(self.get_serializer(tasks, many=True).data)

    @action(detail=True, methods=["post"], url_path="status")
    def status(self, request, pk=None):
        task = self.get_object()
        if _repair_action_scope(request.user) == ModuleAccessRule.Scope.NONE:
            raise PermissionDenied("You cannot update repair task status.")
        if not (_is_admin_or_dispatcher(request.user) or task.assignee_id == request.user.id):
            raise PermissionDenied("Only the assignee can update repair task status.")
        serializer = RepairTaskStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated_task = update_repair_task_status(
                task,
                actor=request.user,
                **serializer.validated_data,
            )
        except DjangoValidationError as exc:
            raise _validation_error(exc)
        return Response(self.get_serializer(updated_task).data, status=drf_status.HTTP_200_OK)


class RepairRequestEventViewSet(ReadOnlyModelViewSet):
    serializer_class = RepairRequestEventSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["repair_request", "repair_line", "repair_task", "event_type", "actor"]
    ordering_fields = ["created_at", "event_type"]

    def get_queryset(self):
        request_ids = _visible_repair_requests(self.request.user).values("id")
        return (
            RepairRequestEvent.objects.select_related("repair_request", "repair_line", "repair_task", "actor")
            .filter(repair_request_id__in=request_ids)
            .order_by("-created_at", "-id")
        )
