from django.core.exceptions import ObjectDoesNotExist
from rest_framework import serializers

from apps.accounts.models import User
from apps.common.models import FileAttachment
from apps.messaging.models import ChatMessage, ChatParticipant, ChatRoom
from apps.messaging.target_types import target_type_for_content_type


class ChatAttachmentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = FileAttachment
        fields = [
            "id",
            "uploaded_by",
            "original_name",
            "mime_type",
            "size",
            "file_url",
            "created_at",
        ]
        read_only_fields = fields

    def get_file_url(self, obj):
        if not obj.file:
            return ""
        request = self.context.get("request")
        url = obj.file.url
        return request.build_absolute_uri(url) if request else url


class ChatParticipantSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = ChatParticipant
        fields = ["id", "user", "username", "full_name", "role", "last_read_at"]
        read_only_fields = fields


class ChatMessageSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True)
    author_full_name = serializers.CharField(source="author.full_name", read_only=True)
    attachments = ChatAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "room",
            "author",
            "author_username",
            "author_full_name",
            "body",
            "attachments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "room",
            "author",
            "author_username",
            "author_full_name",
            "attachments",
            "created_at",
            "updated_at",
        ]


class ChatRoomSerializer(serializers.ModelSerializer):
    display_title = serializers.SerializerMethodField()
    participants = ChatParticipantSerializer(many=True, read_only=True)
    unread_count = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    target = serializers.SerializerMethodField()

    class Meta:
        model = ChatRoom
        fields = [
            "id",
            "room_type",
            "title",
            "display_title",
            "participants",
            "unread_count",
            "last_message",
            "target",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_display_title(self, obj):
        request = self.context.get("request")
        if obj.room_type == ChatRoom.RoomType.DIRECT and request:
            other = next(
                (
                    participant.user
                    for participant in obj.participants.all()
                    if participant.user_id != request.user.id
                ),
                None,
            )
            if other is not None:
                return other.full_name or other.username
        if obj.room_type == ChatRoom.RoomType.OBJECT:
            return self._target_info(obj)["label"]
        return obj.title or str(obj)

    def get_unread_count(self, obj):
        unread_count_by_room_id = self.context.get("unread_count_by_room_id")
        if unread_count_by_room_id is not None:
            return unread_count_by_room_id.get(obj.id, 0)
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return 0
        participant = self._participant_for_user(obj, request.user)
        if participant is None:
            return 0
        prefetched_messages = self._prefetched_messages(obj)
        if prefetched_messages is None:
            return obj.unread_count_for(request.user)
        return sum(
            1
            for message in prefetched_messages
            if message.author_id != request.user.id
            and (
                participant.last_read_at is None
                or message.created_at > participant.last_read_at
            )
        )

    def get_last_message(self, obj):
        last_message_by_room_id = self.context.get("last_message_by_room_id")
        if last_message_by_room_id is not None:
            message = last_message_by_room_id.get(obj.id)
        else:
            prefetched_messages = self._prefetched_messages(obj)
            if prefetched_messages is not None:
                message = prefetched_messages[0] if prefetched_messages else None
            else:
                message = obj.messages.select_related("author").order_by("-created_at", "-id").first()
        if message is None:
            return None
        return ChatMessageSerializer(message, context=self.context).data

    def get_target(self, obj):
        if obj.room_type != ChatRoom.RoomType.OBJECT or obj.target_content_type_id is None:
            return None
        return self._target_info(obj)

    def _target_info(self, obj):
        cache = getattr(self, "_target_cache", None)
        if cache is None:
            cache = {}
            self._target_cache = cache
        key = (obj.target_content_type_id, obj.target_object_id)
        if key in cache:
            return cache[key]

        target_type = target_type_for_content_type(obj.target_content_type)
        try:
            target = obj.target_content_type.get_object_for_this_type(pk=obj.target_object_id)
            label = self._target_label(target_type, target)
        except ObjectDoesNotExist:
            label = self._missing_target_label(obj, target_type)
        cache[key] = {
            "type": target_type,
            "id": obj.target_object_id,
            "label": label,
        }
        return cache[key]

    def _target_label(self, target_type, target):
        if target_type == "production_task":
            return f"Задание для {target.order.number}"
        if target_type == "repair_request":
            return target.number
        return str(target)

    def _participant_for_user(self, obj, user):
        prefetched = getattr(obj, "_prefetched_objects_cache", {})
        if "participants" in prefetched:
            return next(
                (
                    participant
                    for participant in obj.participants.all()
                    if participant.user_id == user.id
                ),
                None,
            )
        return obj.participants.filter(user=user).first()

    def _prefetched_messages(self, obj):
        prefetched = getattr(obj, "_prefetched_objects_cache", {})
        if "messages" in prefetched:
            return list(obj.messages.all())
        return None

    def _missing_target_label(self, obj, target_type):
        return obj.title or f"{target_type} #{obj.target_object_id}"


class DirectRoomSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))

    def validate_user(self, user):
        request = self.context["request"]
        if user == request.user:
            raise serializers.ValidationError("Cannot create a direct room with yourself.")
        return user


class GroupRoomSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)
    participants = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        many=True,
        required=False,
    )


class RoomParticipantAddSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))


class ObjectRoomSerializer(serializers.Serializer):
    target_type = serializers.ChoiceField(
        choices=[
            "purchase_request",
            "production_order",
            "production_task",
            "logistics_task",
            "repair_request",
        ]
    )
    target_id = serializers.IntegerField(min_value=1)
