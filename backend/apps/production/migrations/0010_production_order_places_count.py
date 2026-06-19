from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0009_production_order_actual_shipped_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorder",
            name="places_count",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
    ]
