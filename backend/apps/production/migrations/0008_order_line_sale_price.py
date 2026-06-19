from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0007_line_level_shipments"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorderline",
            name="sale_price",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=14,
            ),
        ),
    ]
