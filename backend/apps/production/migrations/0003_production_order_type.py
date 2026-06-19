from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0002_status_workflow"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorder",
            name="production_type",
            field=models.CharField(
                choices=[
                    ("to_order", "To order"),
                    ("to_stock", "To stock"),
                ],
                default="to_order",
                max_length=20,
            ),
        ),
    ]
