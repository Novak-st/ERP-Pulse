from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0010_production_order_places_count"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorder",
            name="production_area",
            field=models.CharField(
                choices=[
                    ("general", "General"),
                    ("microelectronics", "Microelectronics"),
                ],
                default="general",
                max_length=32,
            ),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="pcb_revision",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="firmware_version",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="defect_notes",
            field=models.TextField(blank=True),
        ),
    ]
