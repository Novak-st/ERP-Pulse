from django.db import transaction
from django.db.models import DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.db.models.deletion import ProtectedError
from django.contrib.contenttypes.models import ContentType
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.viewsets import ModelViewSet

from apps.accounts.access import ModuleAccessViewSetMixin
from apps.accounts.models import ModuleAccessRule
from apps.bom.models import Specification, SpecificationLine
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.catalog.serializers import (
    ItemCategorySerializer,
    ItemSerializer,
    ItemWhereUsedSerializer,
    UnitOfMeasureSerializer,
)
from apps.common.models import FileAttachment
from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.purchasing.serializers import FileAttachmentSerializer


class UnitOfMeasureViewSet(ModuleAccessViewSetMixin, ModelViewSet):
    queryset = UnitOfMeasure.objects.order_by("name")
    serializer_class = UnitOfMeasureSerializer
    permission_classes = [IsAuthenticated]
    search_fields = ["name", "symbol"]
    ordering_fields = ["name", "symbol", "created_at"]
    module = ModuleAccessRule.Module.CATALOG


class ItemCategoryViewSet(ModuleAccessViewSetMixin, ModelViewSet):
    queryset = ItemCategory.objects.order_by("name")
    serializer_class = ItemCategorySerializer
    permission_classes = [IsAuthenticated]
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]
    module = ModuleAccessRule.Module.CATALOG


class ItemViewSet(ModuleAccessViewSetMixin, ModelViewSet):
    queryset = Item.objects.select_related("category", "base_unit").order_by("sku")
    serializer_class = ItemSerializer
    permission_classes = [IsAuthenticated]
    module = ModuleAccessRule.Module.CATALOG
    filterset_fields = [
        "category",
        "base_unit",
        "item_type",
        "produced_in_microelectronics",
    ]
    search_fields = ["sku", "name", "category__name"]
    ordering_fields = ["sku", "name", "created_at"]

    @transaction.atomic
    def perform_create(self, serializer):
        item = serializer.save()
        if item.item_type == Item.ItemType.PRODUCT:
            Specification.objects.create(
                code=self._default_specification_code(item),
                product=item,
                version="1",
                is_active=True,
                effective_from=None,
                effective_to=None,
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

    def _default_specification_code(self, item):
        base = f"BOM-{item.sku}"[:50]
        candidate = base
        index = 2
        while Specification.objects.filter(code=candidate).exists():
            suffix = f"-{index}"
            candidate = f"{base[: 50 - len(suffix)]}{suffix}"
            index += 1
        return candidate

    @action(detail=True, methods=["get"], url_path="where-used")
    def where_used(self, request, pk=None):
        item = self.get_object()
        product_stock = (
            StockBalance.objects.filter(item=OuterRef("specification__product"))
            .values("item")
            .annotate(total=Sum("quantity_on_hand"))
            .values("total")[:1]
        )
        decimal_field = DecimalField(max_digits=14, decimal_places=3)
        lines = (
            SpecificationLine.objects.filter(component=item)
            .select_related(
                "specification",
                "specification__product",
                "specification__product__base_unit",
                "unit",
            )
            .annotate(
                product_quantity_on_hand=Coalesce(
                    Subquery(product_stock, output_field=decimal_field),
                    Value(0, output_field=decimal_field),
                )
            )
            .order_by("specification__product__sku", "specification__code", "line_no")
        )
        serializer = ItemWhereUsedSerializer(lines, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["get", "post"], url_path="files")
    def files(self, request, pk=None):
        item = self.get_object()
        if request.method == "GET":
            attachments = self._attachments_for(item).select_related(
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
        attachments = [self._create_attachment(item, uploaded_file) for uploaded_file in files]
        serializer = FileAttachmentSerializer(
            attachments,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"files/(?P<attachment_id>[^/.]+)")
    def file_detail(self, request, pk=None, attachment_id=None):
        item = self.get_object()
        try:
            self._delete_attachment(item, attachment_id)
        except FileAttachment.DoesNotExist:
            return Response({"detail": "File not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        item = self.get_object()
        try:
            SpecificationLine.objects.filter(component=item).delete()
            Specification.objects.filter(product=item).delete()
            StockReservation.objects.filter(item=item).delete()
            InventoryMovement.objects.filter(item=item).delete()
            StockBalance.objects.filter(item=item).delete()
            item.delete()
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "Номенклатуру нельзя удалить: она используется в связанных документах."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
