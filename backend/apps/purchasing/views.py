from django.db.models import Q
from django.contrib.contenttypes.models import ContentType
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.accounts.access import action_scope, can_delete_in_module, view_scope
from apps.accounts.models import User
from apps.accounts.models import ModuleAccessRule
from apps.common.models import FileAttachment
from apps.purchasing.models import (
    PurchaseRequest,
    PurchaseRequestEvent,
    PurchaseRequestLine,
    PurchaseTag,
)
from apps.purchasing.serializers import (
    FileAttachmentSerializer,
    PurchaseReceiptSerializer,
    PurchaseRequestEventSerializer,
    PurchaseRequestLineSerializer,
    PurchaseRequestSerializer,
    PurchaseTagSerializer,
)
from apps.purchasing.services import confirm_purchase_receipt, record_purchase_request_event


class PurchaseTagViewSet(ModelViewSet):
    queryset = PurchaseTag.objects.order_by("sort_order", "name")
    serializer_class = PurchaseTagSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["is_active"]
    search_fields = ["name"]
    ordering_fields = ["sort_order", "name", "created_at"]
    module = ModuleAccessRule.Module.PURCHASES

    def get_queryset(self):
        if view_scope(self.request.user, self.module) == ModuleAccessRule.Scope.NONE:
            return PurchaseTag.objects.none()
        return super().get_queryset()

    def _ensure_can_mutate_tags(self):
        if action_scope(self.request.user, self.module) == ModuleAccessRule.Scope.NONE:
            raise PermissionDenied("You cannot modify purchase tags.")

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
            raise PermissionDenied("You cannot delete purchase tags.")
        return super().destroy(request, *args, **kwargs)


class PurchaseRequestViewSet(ModelViewSet):
    module = ModuleAccessRule.Module.PURCHASES
    serializer_class = PurchaseRequestSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    filterset_fields = ["status", "assignees", "tags", "due_date"]
    search_fields = [
        "number",
        "title",
        "supplier_text",
        "contact_text",
        "notes",
        "lines__item__sku",
        "lines__item__name",
    ]
    ordering_fields = ["number", "title", "status", "due_date", "created_at"]

    def get_queryset(self):
        queryset = (
            PurchaseRequest.objects.select_related("created_by")
            .select_related("logistics_task", "logistics_task__assignee")
            .prefetch_related("assignees", "tags", "lines", "lines__item", "lines__warehouse")
            .order_by("-created_at")
        )
        user = self.request.user
        scope = view_scope(user, self.module)
        if scope == ModuleAccessRule.Scope.ALL:
            return queryset.distinct()
        if scope == ModuleAccessRule.Scope.OWN:
            return queryset.filter(Q(created_by=user) | Q(assignees=user)).distinct()
        return queryset.none()

    def _is_owned_request(self, purchase_request, user):
        return (
            purchase_request.created_by_id == user.id
            or purchase_request.assignees.filter(pk=user.pk).exists()
        )

    def _can_mutate_request(self, purchase_request=None):
        scope = action_scope(self.request.user, self.module)
        if scope == ModuleAccessRule.Scope.ALL:
            return True
        if scope == ModuleAccessRule.Scope.OWN:
            return purchase_request is None or self._is_owned_request(
                purchase_request,
                self.request.user,
            )
        return False

    def _ensure_can_mutate_request(self, purchase_request=None):
        if not self._can_mutate_request(purchase_request):
            raise PermissionDenied("You cannot modify this purchase request.")

    def create(self, request, *args, **kwargs):
        self._ensure_can_mutate_request()
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        purchase_request = self.get_object()
        self._ensure_can_mutate_request(purchase_request)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        purchase_request = self.get_object()
        self._ensure_can_mutate_request(purchase_request)
        return super().partial_update(request, *args, **kwargs)

    def perform_create(self, serializer):
        purchase_request = serializer.save(created_by=self.request.user)
        record_purchase_request_event(
            purchase_request=purchase_request,
            event_type=PurchaseRequestEvent.EventType.CREATED,
            actor=self.request.user,
            summary="Заявка создана",
        )

    def perform_update(self, serializer):
        purchase_request = serializer.instance
        self._ensure_can_mutate_request(purchase_request)
        previous_status = purchase_request.status
        changed_fields = sorted(serializer.validated_data.keys())
        updated_request = serializer.save()
        if previous_status != updated_request.status:
            record_purchase_request_event(
                purchase_request=updated_request,
                event_type=PurchaseRequestEvent.EventType.STATUS_CHANGED,
                actor=self.request.user,
                summary="Статус заявки изменен",
                metadata={
                    "from": previous_status,
                    "to": updated_request.status,
                    "source": "manual",
                },
            )
        non_status_fields = [field for field in changed_fields if field != "status"]
        if non_status_fields:
            record_purchase_request_event(
                purchase_request=updated_request,
                event_type=PurchaseRequestEvent.EventType.UPDATED,
                actor=self.request.user,
                summary="Заявка изменена",
                metadata={"fields": non_status_fields},
            )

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

    @action(detail=True, methods=["get"], url_path="events")
    def events(self, request, pk=None):
        purchase_request = self.get_object()
        events = purchase_request.events.select_related("actor").order_by("-created_at", "-id")
        serializer = PurchaseRequestEventSerializer(events, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["get", "post"], url_path="files")
    def files(self, request, pk=None):
        purchase_request = self.get_object()
        if request.method == "GET":
            attachments = self._attachments_for(purchase_request).select_related(
                "uploaded_by",
                "target_content_type",
            )
            serializer = FileAttachmentSerializer(
                attachments,
                many=True,
                context=self.get_serializer_context(),
            )
            return Response(serializer.data)

        self._ensure_can_mutate_request(purchase_request)
        files = self._uploaded_files(request)
        if not files:
            return Response({"files": "This field is required."}, status=status.HTTP_400_BAD_REQUEST)
        attachments = [
            self._create_attachment(purchase_request, uploaded_file, request.user)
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
        purchase_request = self.get_object()
        self._ensure_can_mutate_request(purchase_request)
        try:
            self._delete_attachment(purchase_request, attachment_id)
        except FileAttachment.DoesNotExist:
            return Response({"detail": "File not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="confirm_receipt")
    def confirm_receipt(self, request, pk=None):
        purchase_request = self.get_object()
        self._ensure_can_mutate_request(purchase_request)
        if purchase_request.status != PurchaseRequest.Status.RECEIVED:
            return Response(
                {"detail": "Purchase receipts can only be confirmed from received status."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = PurchaseReceiptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated_request = confirm_purchase_receipt(
                purchase_request=purchase_request,
                receipt_lines=serializer.validated_data["lines"],
                user=request.user,
                comment=serializer.validated_data.get("comment", ""),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            self.get_serializer(updated_request).data,
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, *args, **kwargs):
        purchase_request = self.get_object()
        self._ensure_can_mutate_request(purchase_request)
        if not can_delete_in_module(request.user, self.module):
            raise PermissionDenied("You cannot delete this purchase request.")
        return super().destroy(request, *args, **kwargs)


class PurchaseRequestLineViewSet(ModelViewSet):
    module = ModuleAccessRule.Module.PURCHASES
    serializer_class = PurchaseRequestLineSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["purchase_request", "item", "warehouse"]
    search_fields = ["purchase_request__number", "item__sku", "item__name"]
    ordering_fields = ["created_at", "ordered_quantity", "received_quantity"]

    def get_queryset(self):
        visible_requests = self._visible_purchase_requests().values("id")
        return (
            PurchaseRequestLine.objects.select_related("purchase_request", "item", "warehouse")
            .filter(purchase_request_id__in=visible_requests)
            .order_by("purchase_request__number", "id")
        )

    def _visible_purchase_requests(self):
        queryset = PurchaseRequest.objects.all()
        user = self.request.user
        scope = view_scope(user, self.module)
        if scope == ModuleAccessRule.Scope.ALL:
            return queryset
        if scope == ModuleAccessRule.Scope.OWN:
            return queryset.filter(Q(created_by=user) | Q(assignees=user)).distinct()
        return queryset.none()

    def _is_owned_request(self, purchase_request, user):
        return (
            purchase_request.created_by_id == user.id
            or purchase_request.assignees.filter(pk=user.pk).exists()
        )

    def _can_mutate_request(self, purchase_request):
        scope = action_scope(self.request.user, self.module)
        if scope == ModuleAccessRule.Scope.ALL:
            return True
        if scope == ModuleAccessRule.Scope.OWN:
            return self._is_owned_request(purchase_request, self.request.user)
        return False

    def _ensure_can_mutate_request(self, purchase_request):
        if not self._can_mutate_request(purchase_request):
            raise PermissionDenied("You cannot modify lines for this purchase request.")

    def perform_create(self, serializer):
        purchase_request = serializer.validated_data.get("purchase_request")
        if purchase_request is None:
            raise ValidationError({"purchase_request": "This field is required."})
        if not self._visible_purchase_requests().filter(pk=purchase_request.pk).exists():
            raise PermissionDenied("You cannot add lines to this purchase request.")
        self._ensure_can_mutate_request(purchase_request)
        serializer.save()

    def perform_update(self, serializer):
        self._ensure_can_mutate_request(serializer.instance.purchase_request)
        serializer.save()

    def perform_destroy(self, instance):
        self._ensure_can_mutate_request(instance.purchase_request)
        if not can_delete_in_module(self.request.user, self.module):
            raise PermissionDenied("You cannot delete purchase request lines.")
        instance.delete()
