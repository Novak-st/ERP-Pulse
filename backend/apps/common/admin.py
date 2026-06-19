from django.contrib import admin

from apps.common.models import FileAttachment


@admin.register(FileAttachment)
class FileAttachmentAdmin(admin.ModelAdmin):
    list_display = ("original_name", "target_content_type", "object_id", "uploaded_by", "size", "created_at")
    list_filter = ("target_content_type", "created_at")
    search_fields = ("original_name", "uploaded_by__username")
    readonly_fields = ("target_content_type", "object_id", "uploaded_by", "original_name", "mime_type", "size", "created_at", "updated_at")
