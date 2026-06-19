from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0006_item_minimum_production_quantity"),
    ]

    operations = [
        migrations.AddField(
            model_name="item",
            name="notes",
            field=models.TextField(blank=True, default=""),
        ),
    ]
