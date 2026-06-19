# Generated for sub-production minimum batch support.

from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0005_item_minimum_stock_quantity"),
    ]

    operations = [
        migrations.AddField(
            model_name="item",
            name="minimum_production_quantity",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=14,
            ),
        ),
    ]
