from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def file_attachment_upload_to(instance, filename):
    suffix = Path(filename).suffix
    target = instance.target_content_type
    return f"attachments/{target.app_label}/{target.model}/{instance.object_id}/{uuid4().hex}{suffix}"


class FileAttachment(TimestampedModel):
    target_content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    content_object = GenericForeignKey("target_content_type", "object_id")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="file_attachments",
    )
    file = models.FileField(upload_to=file_attachment_upload_to)
    original_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=127, blank=True)
    size = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["target_content_type", "object_id"]),
        ]

    def __str__(self):
        return self.original_name
