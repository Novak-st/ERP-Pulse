from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.common.models import FileAttachment
from apps.logistics.models import LogisticsTask
from apps.purchasing.models import (
    PurchaseRequest,
    PurchaseRequestEvent,
    PurchaseRequestLine,
    PurchaseTag,
)


class PurchaseTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseTag
        fields = ["id", "name", "color", "is_active", "sort_order", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class PurchaseRequestLineSerializer(serializers.ModelSerializer):
    purchase_request = serializers.PrimaryKeyRelatedField(
        queryset=PurchaseRequest.objects.all(),
        required=False,
    )
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    remaining_quantity = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True)

    class Meta:
        model = PurchaseRequestLine
        fields = [
            "id",
            "purchase_request",
            "item",
            "item_sku",
            "item_name",
            "warehouse",
            "warehouse_code",
            "ordered_quantity",
            "received_quantity",
            "remaining_quantity",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["received_quantity", "created_at", "updated_at"]


class FileAttachmentSerializer(serializers.ModelSerializer):
    uploaded_by_username = serializers.CharField(source="uploaded_by.username", read_only=True)
    uploaded_by_full_name = serializers.CharField(source="uploaded_by.full_name", read_only=True)
    file_url = serializers.SerializerMethodField()
    target_model = serializers.SerializerMethodField()

    class Meta:
        model = FileAttachment
        fields = [
            "id",
            "target_model",
            "object_id",
            "uploaded_by",
            "uploaded_by_username",
            "uploaded_by_full_name",
            "original_name",
            "mime_type",
            "size",
            "file_url",
            "created_at",
        ]
        read_only_fields = [
            "target_model",
            "object_id",
            "uploaded_by",
            "uploaded_by_username",
            "uploaded_by_full_name",
            "original_name",
            "mime_type",
            "size",
            "file_url",
            "created_at",
        ]

    def get_file_url(self, obj):
        if not obj.file:
            return ""
        request = self.context.get("request")
        url = obj.file.url
        return request.build_absolute_uri(url) if request else url

    def get_target_model(self, obj):
        return f"{obj.target_content_type.app_label}.{obj.target_content_type.model}"


class PurchaseRequestEventSerializer(serializers.ModelSerializer):
    actor_full_name = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseRequestEvent
        fields = [
            "id",
            "purchase_request",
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


class PurchaseRequestLogisticsTaskSerializer(serializers.ModelSerializer):
    assignee_username = serializers.CharField(source="assignee.username", read_only=True)
    assignee_full_name = serializers.CharField(source="assignee.full_name", read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = LogisticsTask
        fields = [
            "id",
            "title",
            "status",
            "assignee_username",
            "assignee_full_name",
            "pickup_date",
            "is_overdue",
            "updated_at",
        ]
        read_only_fields = fields


class PurchaseRequestSerializer(serializers.ModelSerializer):
    lines = PurchaseRequestLineSerializer(many=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    created_by_full_name = serializers.CharField(source="created_by.full_name", read_only=True)
    logistics_task = PurchaseRequestLogisticsTaskSerializer(read_only=True)

    class Meta:
        model = PurchaseRequest
        fields = [
            "id",
            "number",
            "title",
            "status",
            "created_by",
            "created_by_username",
            "created_by_full_name",
            "assignees",
            "tags",
            "due_date",
            "supplier_text",
            "pickup_address_text",
            "contact_text",
            "notes",
            "cancellation_reason",
            "lines",
            "logistics_task",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["number", "created_by", "created_at", "updated_at"]

    def create(self, validated_data):
        lines_data = validated_data.pop("lines", [])
        assignees = validated_data.pop("assignees", [])
        tags = validated_data.pop("tags", [])
        request = PurchaseRequest.objects.create(**validated_data)
        request.assignees.set(assignees)
        request.tags.set(tags)
        for line_data in lines_data:
            PurchaseRequestLine.objects.create(purchase_request=request, **line_data)
        return request

    def update(self, instance, validated_data):
        lines_data = validated_data.pop("lines", None)
        assignees = validated_data.pop("assignees", None)
        tags = validated_data.pop("tags", None)
        if lines_data is not None and instance.lines.filter(received_quantity__gt=Decimal("0.000")).exists():
            raise serializers.ValidationError({"lines": "Cannot replace lines after receipt has started."})

        with transaction.atomic():
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save()
            if assignees is not None:
                instance.assignees.set(assignees)
            if tags is not None:
                instance.tags.set(tags)
            if lines_data is not None:
                instance.lines.all().delete()
                for line_data in lines_data:
                    line_data.pop("purchase_request", None)
                    PurchaseRequestLine.objects.create(purchase_request=instance, **line_data)
        return instance


class PurchaseReceiptLineSerializer(serializers.Serializer):
    line = serializers.PrimaryKeyRelatedField(queryset=PurchaseRequestLine.objects.all())
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))


class PurchaseReceiptSerializer(serializers.Serializer):
    lines = PurchaseReceiptLineSerializer(many=True, allow_empty=False)
    comment = serializers.CharField(required=False, allow_blank=True, default="")
