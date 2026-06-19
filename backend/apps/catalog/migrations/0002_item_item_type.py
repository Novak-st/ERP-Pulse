from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="item",
            name="item_type",
            field=models.CharField(
                choices=[
                    ("material", "Material"),
                    ("semi_finished", "Semi-finished"),
                    ("product", "Product"),
                ],
                default="material",
                max_length=20,
            ),
        ),
    ]
