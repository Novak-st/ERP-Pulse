from django.db import models

from apps.common.models import TimestampedModel


class Warehouse(TimestampedModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)

    def __str__(self):
        return f"{self.code} - {self.name}"
