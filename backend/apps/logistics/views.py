from django.contrib.contenttypes.models import ContentType
from django.db.models import Case, IntegerField, Value, When
from django.db.models import Q
from django.utils import timezone
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.accounts.access import action_scope, can_delete_in_module, view_scope
from apps.accounts.models import ModuleAccessRule
from apps.common.models import FileAttachment
from apps.logistics.models import LogisticsTag, LogisticsTask, LogisticsTaskEvent
from apps.logistics.serializers import (
    LogisticsTagSerializer,
    LogisticsStatusSerializer,
    LogisticsTaskEventSerializer,
    LogisticsTaskSerializer,
)
from apps.purchasing.models import PurchaseRequestEvent
from apps.purchasing.serializers import FileAttachmentSerializer
from apps.purchasing.services import record_purchase_request_event


class LogisticsTagViewSet(ModelViewSet):
    queryset = LogisticsTag.objects.order_by("sort_order", "name")
    serializer_class = LogisticsTagSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active"]
    search_fields = ["name"]
    ordering_fields = ["sort_order", "name", "created_at"]
    module = ModuleAccessRule.Module.LOGISTICS

    def get_queryset(self):
        if view_scope(self.request.user, self.module) == ModuleAccessRule.Scope.NONE:
            return LogisticsTag.objects.none()
        return super().get_queryset()

    def _ensure_can_mutate_tags(self):
        if action_scope(self.request.user, self.module) == ModuleAccessRule.Scope.NONE:
            raise PermissionDenied("You cannot modify logistics tags.")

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
        if not can_delete_in_module(request.user, self.module):
            raise PermissionDenied("You cannot delete logistics tags.")
        return super().destroy(request, *args, **kwargs)


class LogisticsTaskViewSet(ModelViewSet):
    module = ModuleAccessRule.Module.LOGISTICS
    queryset = (
        LogisticsTask.objects.select_related("created_by", "assignee", "purchase_request")
        .order_by("pickup_date", "created_at")
    )
    serializer_class = LogisticsTaskSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filterset_fields = ["assignee", "pickup_date", "purchase_request", "tag"]
    search_fields = ["title", "address_text", "contact_text", "notes", "purchase_request__number"]
    ordering_fields = ["dispatcher_status_order", "pickup_date", "status", "created_at"]

    def get_queryset(self):
        queryset = super().get_queryset().annotate(
            dispatcher_status_order=Case(
                When(status=LogisticsTask.Status.IN_WORK, then=Value(0)),
                When(status=LogisticsTask.Status.ASSIGNED, then=Value(1)),
                When(status=LogisticsTask.Status.DELIVERED, then=Value(2)),
                default=Value(3),
                output_field=IntegerField(),
            ),
        )
        scope = view_scope(self.request.user, self.module)
        if scope == ModuleAccessRule.Scope.OWN:
            queryset = queryset.filter(
                Q(created_by=self.request.user) | Q(assignee=self.request.user)
            )
        elif scope == ModuleAccessRule.Scope.NONE:
            queryset = queryset.none()
        status_param = self.request.query_params.get("status", "")
        statuses = [status for status in status_param.split(",") if status]
        if statuses:
            queryset = queryset.filter(status__in=statuses)
        if self.request.query_params.get("overdue") in {"1", "true", "True"}:
            queryset = queryset.filter(pickup_date__lt=timezone.localdate()).exclude(
                status=LogisticsTask.Status.DELIVERED,
            )
        return queryset

    def _record_task_event(self, task, event_type, summary, metadata=None):
        LogisticsTaskEvent.objects.create(
            logistics_task=task,
            event_type=event_type,
            actor=self.request.user,
            summary=summary,
            metadata=metadata or {},
        )

    def _can_manage_task(self, user, task):
        scope = action_scope(user, self.module)
        if scope == ModuleAccessRule.Scope.ALL:
            return True
        if scope == ModuleAccessRule.Scope.OWN:
            return task.created_by_id == user.id or task.assignee_id == user.id
        return False

    def _ensure_can_create_task(self):
        if action_scope(self.request.user, self.module) == ModuleAccessRule.Scope.NONE:
            raise PermissionDenied("You cannot create logistics tasks.")

    def _ensure_can_mutate_task(self, task):
        if not self._can_manage_task(self.request.user, task):
            raise PermissionDenied("You cannot modify this logistics task.")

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

    def perform_create(self, serializer):
        task = serializer.save(created_by=self.request.user)
        self._record_task_event(
            task,
            LogisticsTaskEvent.EventType.CREATED,
            "Задача логистики создана",
            {"status": task.status},
        )
        if task.purchase_request_id:
            record_purchase_request_event(
                purchase_request=task.purchase_request,
                event_type=PurchaseRequestEvent.EventType.LOGISTICS_TASK_CREATED,
                actor=self.request.user,
                summary="Задача логистике создана",
                metadata={"task": task.id, "status": task.status},
            )

    def create(self, request, *args, **kwargs):
        self._ensure_can_create_task()
        return super().create(request, *args, **kwargs)

    def perform_update(self, serializer):
        task = serializer.instance
        self._ensure_can_mutate_task(task)
        previous_status = task.status
        updated_task = serializer.save()
        if previous_status != updated_task.status:
            self._record_task_event(
                updated_task,
                LogisticsTaskEvent.EventType.STATUS_CHANGED,
                "Статус задачи логистики изменен",
                {
                    "from": previous_status,
                    "to": updated_task.status,
                },
            )
        else:
            self._record_task_event(
                updated_task,
                LogisticsTaskEvent.EventType.UPDATED,
                "Задача логистики обновлена",
                {},
            )
        if updated_task.purchase_request_id and previous_status != updated_task.status:
            record_purchase_request_event(
                purchase_request=updated_task.purchase_request,
                event_type=PurchaseRequestEvent.EventType.LOGISTICS_STATUS_CHANGED,
                actor=self.request.user,
                summary="Статус задачи логистики изменен",
                metadata={
                    "task": updated_task.id,
                    "from": previous_status,
                    "to": updated_task.status,
                },
            )

    def update(self, request, *args, **kwargs):
        task = self.get_object()
        self._ensure_can_mutate_task(task)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        task = self.get_object()
        self._ensure_can_mutate_task(task)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        self._ensure_can_mutate_task(task)
        if not can_delete_in_module(request.user, self.module):
            raise PermissionDenied("You cannot delete this logistics task.")
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        task = self.get_object()
        self._ensure_can_mutate_task(task)
        serializer = LogisticsStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        previous_status = task.status
        task.status = serializer.validated_data["status"]
        task.save(update_fields=["status", "updated_at"])
        if previous_status != task.status:
            self._record_task_event(
                task,
                LogisticsTaskEvent.EventType.STATUS_CHANGED,
                "Статус задачи логистики изменен",
                {
                    "from": previous_status,
                    "to": task.status,
                },
            )
        if task.purchase_request_id and previous_status != task.status:
            record_purchase_request_event(
                purchase_request=task.purchase_request,
                event_type=PurchaseRequestEvent.EventType.LOGISTICS_STATUS_CHANGED,
                actor=request.user,
                summary="Статус задачи логистики изменен",
                metadata={
                    "task": task.id,
                    "from": previous_status,
                    "to": task.status,
                },
            )
        return Response(self.get_serializer(task).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        task = self.get_object()
        events = task.events.select_related("actor").order_by("created_at", "id")
        return Response(LogisticsTaskEventSerializer(events, many=True).data)

    @action(detail=True, methods=["get", "post"], url_path="files")
    def files(self, request, pk=None):
        task = self.get_object()
        if request.method == "GET":
            attachments = self._attachments_for(task).select_related(
                "uploaded_by",
                "target_content_type",
            )
            serializer = FileAttachmentSerializer(
                attachments,
                many=True,
                context=self.get_serializer_context(),
            )
            return Response(serializer.data)

        files = self._uploaded_files(request)
        self._ensure_can_mutate_task(task)
        if not files:
            return Response({"files": "This field is required."}, status=status.HTTP_400_BAD_REQUEST)
        attachments = [
            self._create_attachment(task, uploaded_file, request.user)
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
        task = self.get_object()
        self._ensure_can_mutate_task(task)
        try:
            self._delete_attachment(task, attachment_id)
        except FileAttachment.DoesNotExist:
            return Response({"detail": "File not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)
