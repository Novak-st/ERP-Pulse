from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0003_classify_items_from_bom"),
    ]

    operations = [
        migrations.AddField(
            model_name="item",
            name="purchase_price",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=14,
            ),
        ),
    ]
