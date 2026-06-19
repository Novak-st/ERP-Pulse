from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models

from apps.common.models import FileAttachment, TimestampedModel


class ChatRoom(TimestampedModel):
    class RoomType(models.TextChoices):
        DIRECT = "direct", "Direct"
        GROUP = "group", "Group"
        OBJECT = "object", "Object"

    room_type = models.CharField(max_length=20, choices=RoomType.choices)
    title = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_chat_rooms",
    )
    direct_key = models.CharField(max_length=64, blank=True, null=True)
    target_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="chat_rooms",
    )
    target_object_id = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at", "-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(room_type="direct")
                    & models.Q(direct_key__isnull=False)
                    & ~models.Q(direct_key="")
                )
                | (
                    ~models.Q(room_type="direct")
                    & (models.Q(direct_key__isnull=True) | models.Q(direct_key=""))
                ),
                name="chat_room_direct_key_shape",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(room_type="object")
                    & models.Q(target_content_type__isnull=False)
                    & models.Q(target_object_id__isnull=False)
                )
                | (
                    ~models.Q(room_type="object")
                    & models.Q(target_content_type__isnull=True)
                    & models.Q(target_object_id__isnull=True)
                ),
                name="chat_room_object_target_shape",
            ),
            models.UniqueConstraint(
                fields=["direct_key"],
                condition=(
                    models.Q(room_type="direct")
                    & models.Q(direct_key__isnull=False)
                    & ~models.Q(direct_key="")
                ),
                name="unique_direct_chat_room_key",
            ),
            models.UniqueConstraint(
                fields=["target_content_type", "target_object_id"],
                condition=models.Q(room_type="object"),
                name="unique_chat_room_target_object",
            ),
        ]
        indexes = [
            models.Index(fields=["room_type", "updated_at"]),
            models.Index(fields=["target_content_type", "target_object_id"]),
        ]

    @staticmethod
    def make_direct_key(first_user_id, second_user_id):
        first, second = sorted([int(first_user_id), int(second_user_id)])
        return f"{first}:{second}"

    def unread_count_for(self, user):
        participant = self.participants.filter(user=user).first()
        if participant is None:
            return 0
        messages = self.messages.exclude(author=user)
        if participant.last_read_at is not None:
            messages = messages.filter(created_at__gt=participant.last_read_at)
        return messages.count()

    def clean(self):
        super().clean()
        if self.room_type == self.RoomType.DIRECT and not self.direct_key:
            raise ValidationError({"direct_key": "Direct rooms require a direct key."})
        if self.room_type != self.RoomType.DIRECT and self.direct_key:
            raise ValidationError({"direct_key": "Only direct rooms can have a direct key."})
        has_target = self.target_content_type_id is not None or self.target_object_id is not None
        if self.room_type == self.RoomType.OBJECT and not (
            self.target_content_type_id is not None and self.target_object_id is not None
        ):
            raise ValidationError({"target_object_id": "Object rooms require a target object."})
        if self.room_type != self.RoomType.OBJECT and has_target:
            raise ValidationError({"target_object_id": "Only object rooms can have a target object."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.title or f"{self.room_type} chat {self.pk}"


class ChatParticipant(TimestampedModel):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MEMBER = "member", "Member"

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_participations",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    last_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["room", "user"], name="unique_chat_participant"),
        ]
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.user} in {self.room}"


class ChatMessage(TimestampedModel):
    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="chat_messages",
    )
    body = models.TextField(blank=True)
    has_attachments = models.BooleanField(default=False)
    attachments = GenericRelation(
        FileAttachment,
        content_type_field="target_content_type",
        object_id_field="object_id",
        related_query_name="chat_messages",
    )

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["room", "created_at", "id"]),
        ]

    def clean(self):
        super().clean()
        if not self.body.strip() and not self.has_attachments:
            raise ValidationError("Message must contain body or attachments.")
        if self.room_id and self.author_id:
            is_participant = ChatParticipant.objects.filter(
                room_id=self.room_id,
                user_id=self.author_id,
            ).exists()
            if not is_participant:
                raise ValidationError({"author": "Author must be a room participant."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.room} message {self.pk}"
