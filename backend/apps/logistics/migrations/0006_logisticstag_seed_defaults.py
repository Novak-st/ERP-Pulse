from django.db import migrations, models


DEFAULT_TAGS = [
    ("Важно", "red", 10),
    ("ИО Солар", "purple", 20),
    ("ИО Технолоджи", "green", 30),
    ("Соларворкс", "orange", 40),
]


def seed_logistics_tags(apps, schema_editor):
    LogisticsTag = apps.get_model("logistics", "LogisticsTag")
    PurchaseTag = apps.get_model("purchasing", "PurchaseTag")
    purchase_colors = dict(PurchaseTag.objects.filter(name__in=[name for name, _, _ in DEFAULT_TAGS]).values_list("name", "color"))

    for name, fallback_color, sort_order in DEFAULT_TAGS:
        tag, created = LogisticsTag.objects.get_or_create(name=name)
        tag.color = purchase_colors.get(name) or fallback_color
        tag.is_active = True
        tag.sort_order = sort_order
        tag.save(update_fields=["color", "is_active", "sort_order", "updated_at"] if not created else None)


def unseed_logistics_tags(apps, schema_editor):
    LogisticsTag = apps.get_model("logistics", "LogisticsTag")
    LogisticsTag.objects.filter(name__in=[name for name, _, _ in DEFAULT_TAGS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("logistics", "0005_alter_logisticstask_address_text"),
        ("purchasing", "0005_delete_purchaserequestmessage"),
    ]

    operations = [
        migrations.CreateModel(
            name="LogisticsTag",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=100, unique=True)),
                ("color", models.CharField(blank=True, max_length=32)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=100)),
            ],
            options={
                "ordering": ["sort_order", "name"],
            },
        ),
        migrations.RunPython(seed_logistics_tags, unseed_logistics_tags),
    ]
