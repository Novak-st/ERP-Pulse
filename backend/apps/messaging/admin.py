from django.contrib import admin

from apps.messaging.models import ChatMessage, ChatParticipant, ChatRoom


@admin.register(ChatRoom)
class ChatRoomAdmin(admin.ModelAdmin):
    list_display = ["id", "room_type", "title", "created_by", "updated_at"]
    list_filter = ["room_type"]
    search_fields = ["title", "direct_key"]


@admin.register(ChatParticipant)
class ChatParticipantAdmin(admin.ModelAdmin):
    list_display = ["id", "room", "user", "role", "last_read_at"]
    list_filter = ["role"]
    search_fields = ["room__title", "user__username", "user__full_name"]


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ["id", "room", "author", "created_at", "has_attachments"]
    search_fields = ["body", "author__username", "room__title"]
