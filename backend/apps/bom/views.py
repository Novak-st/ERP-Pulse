from django.db import transaction
from django.contrib.contenttypes.models import ContentType
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from apps.accounts.access import ModuleAccessViewSetMixin
from apps.accounts.models import ModuleAccessRule
from apps.bom.models import Specification, SpecificationLine
from apps.bom.serializers import SpecificationLineSerializer, SpecificationSerializer
from apps.common.models import FileAttachment
from apps.purchasing.serializers import FileAttachmentSerializer


class SpecificationViewSet(ModuleAccessViewSetMixin, ModelViewSet):
    queryset = (
        Specification.objects.select_related("product")
        .prefetch_related("lines", "lines__component", "lines__unit")
        .order_by("product__sku", "version")
    )
    serializer_class = SpecificationSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.SPECIFICATIONS
    filterset_fields = ["product", "is_active"]
    search_fields = ["code", "product__sku", "product__name", "version"]
    ordering_fields = ["code", "product__sku", "product__name", "version", "created_at"]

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

    def _delete_attachment(self, target, attachment_id):
        attachment = self._attachments_for(target).get(pk=attachment_id)
        if attachment.file:
            attachment.file.delete(save=False)
        attachment.delete()

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def copy(self, request, pk=None):
        source = self.get_object()
        copied = Specification.objects.create(
            code=self._next_copy_code(source),
            product=source.product,
            version=self._next_copy_version(source),
            is_active=source.is_active,
            effective_from=source.effective_from,
            effective_to=source.effective_to,
        )
        SpecificationLine.objects.bulk_create(
            [
                SpecificationLine(
                    specification=copied,
                    line_no=line.line_no,
                    component=line.component,
                    quantity=line.quantity,
                    unit=line.unit,
                    component_type=line.component_type,
                    note=line.note,
                )
                for line in source.lines.order_by("line_no")
            ]
        )
        serializer = self.get_serializer(copied)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get", "post"], url_path="files")
    def files(self, request, pk=None):
        specification = self.get_object()
        if request.method == "GET":
            attachments = self._attachments_for(specification).select_related(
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
        if not files:
            return Response({"files": "This field is required."}, status=status.HTTP_400_BAD_REQUEST)
        attachments = [self._create_attachment(specification, uploaded_file) for uploaded_file in files]
        serializer = FileAttachmentSerializer(
            attachments,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"files/(?P<attachment_id>[^/.]+)")
    def file_detail(self, request, pk=None, attachment_id=None):
        specification = self.get_object()
        try:
            self._delete_attachment(specification, attachment_id)
        except FileAttachment.DoesNotExist:
            return Response({"detail": "File not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _next_copy_version(self, source):
        base = f"{source.version}-copy"
        candidate = base
        index = 2
        while Specification.objects.filter(product=source.product, version=candidate).exists():
            candidate = f"{base}-{index}"
            index += 1
        return candidate

    def _next_copy_code(self, source):
        base = f"{source.code}-COPY"[:50]
        candidate = base
        index = 2
        while Specification.objects.filter(code=candidate).exists():
            suffix = f"-{index}"
            candidate = f"{base[: 50 - len(suffix)]}{suffix}"
            index += 1
        return candidate


class SpecificationLineViewSet(ModuleAccessViewSetMixin, ModelViewSet):
    queryset = (
        SpecificationLine.objects.select_related("specification", "component", "unit")
        .order_by("specification__code", "line_no")
    )
    serializer_class = SpecificationLineSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.SPECIFICATIONS
    filterset_fields = ["specification", "component", "component_type"]
    search_fields = ["specification__code", "component__sku", "component__name"]
    ordering_fields = ["specification__code", "line_no", "created_at"]
