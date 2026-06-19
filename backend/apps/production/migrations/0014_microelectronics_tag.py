from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("production", "0013_microelectronics_stage_assignment"),
    ]

    operations = [
        migrations.CreateModel(
            name="MicroelectronicsTag",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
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
        migrations.AddField(
            model_name="productionorder",
            name="microelectronics_tags",
            field=models.ManyToManyField(
                blank=True,
                related_name="production_orders",
                to="production.microelectronicstag",
            ),
        ),
    ]
