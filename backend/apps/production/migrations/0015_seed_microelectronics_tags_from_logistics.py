from django.db import migrations


def seed_microelectronics_tags_from_logistics(apps, schema_editor):
    LogisticsTag = apps.get_model("logistics", "LogisticsTag")
    MicroelectronicsTag = apps.get_model("production", "MicroelectronicsTag")

    for source_tag in LogisticsTag.objects.order_by("sort_order", "name"):
        tag, created = MicroelectronicsTag.objects.get_or_create(name=source_tag.name)
        tag.color = source_tag.color
        tag.is_active = source_tag.is_active
        tag.sort_order = source_tag.sort_order
        if created:
            tag.save()
        else:
            tag.save(update_fields=["color", "is_active", "sort_order", "updated_at"])


def unseed_microelectronics_tags_from_logistics(apps, schema_editor):
    LogisticsTag = apps.get_model("logistics", "LogisticsTag")
    MicroelectronicsTag = apps.get_model("production", "MicroelectronicsTag")
    MicroelectronicsTag.objects.filter(
        name__in=LogisticsTag.objects.values_list("name", flat=True),
        production_orders__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("logistics", "0006_logisticstag_seed_defaults"),
        ("production", "0014_microelectronics_tag"),
    ]

    operations = [
        migrations.RunPython(
            seed_microelectronics_tags_from_logistics,
            unseed_microelectronics_tags_from_logistics,
        ),
    ]
