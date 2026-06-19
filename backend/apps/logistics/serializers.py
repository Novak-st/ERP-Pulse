import re

from rest_framework import serializers

from apps.accounts.models import User
from apps.logistics.models import LogisticsTag, LogisticsTask, LogisticsTaskEvent
from apps.purchasing.models import PurchaseRequest


class LogisticsTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = LogisticsTag
        fields = ["id", "name", "color", "is_active", "sort_order", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class LogisticsTaskSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    created_by_display_name = serializers.SerializerMethodField()
    assignee_username = serializers.CharField(source="assignee.username", read_only=True)
    assignee_display_name = serializers.SerializerMethodField()
    purchase_request_number = serializers.CharField(source="purchase_request.number", read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = LogisticsTask
        fields = [
            "id",
            "title",
            "status",
            "created_by",
            "created_by_username",
            "created_by_display_name",
            "assignee",
            "assignee_username",
            "assignee_display_name",
            "pickup_date",
            "address_text",
            "contact_text",
            "tag",
            "notes",
            "purchase_request",
            "purchase_request_number",
            "is_overdue",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_by", "created_at", "updated_at"]

    def validate_assignee(self, assignee):
        if assignee.role != User.ROLE_LOGISTICS:
            raise serializers.ValidationError("Assignee must have the logistics role.")
        return assignee

    def validate_purchase_request(self, purchase_request):
        if purchase_request is not None and purchase_request.status != PurchaseRequest.Status.PICKUP:
            raise serializers.ValidationError("Logistics task can only be created from pickup status.")
        if (
            purchase_request is not None
            and LogisticsTask.objects.filter(purchase_request=purchase_request)
            .exclude(pk=getattr(self.instance, "pk", None))
            .exists()
        ):
            raise serializers.ValidationError("Purchase request already has a logistics task.")
        return purchase_request

    def get_created_by_display_name(self, task):
        return task.created_by.full_name or task.created_by.username

    def get_assignee_display_name(self, task):
        return task.assignee.full_name or task.assignee.username

    def create(self, validated_data):
        validated_data["title"] = self._next_available_title(validated_data["title"])
        return super().create(validated_data)

    def _next_available_title(self, title):
        base_title = title.strip()
        existing_titles = list(
            LogisticsTask.objects.filter(title__startswith=base_title).values_list("title", flat=True)
        )
        if base_title not in existing_titles:
            return base_title

        pattern = re.compile(rf"^{re.escape(base_title)}(?: \((\d+)\))?$")
        highest_suffix = 1
        for existing_title in existing_titles:
            match = pattern.match(existing_title)
            if not match:
                continue
            highest_suffix = max(highest_suffix, int(match.group(1) or 1))
        return f"{base_title} ({highest_suffix + 1})"


class LogisticsStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=LogisticsTask.Status.choices)


class LogisticsTaskEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(read_only=True)
    actor_display_name = serializers.SerializerMethodField()

    class Meta:
        model = LogisticsTaskEvent
        fields = [
            "id",
            "logistics_task",
            "actor",
            "actor_username",
            "actor_display_name",
            "event_type",
            "summary",
            "metadata",
            "created_at",
        ]
        read_only_fields = fields

    def get_actor_display_name(self, event):
        return event.actor.full_name or event.actor.username if event.actor_id else ""
