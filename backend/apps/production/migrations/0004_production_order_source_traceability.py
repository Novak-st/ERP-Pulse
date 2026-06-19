from decimal import Decimal

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0006_item_minimum_production_quantity"),
        ("production", "0003_production_order_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorder",
            name="source_component",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="source_production_orders",
                to="catalog.item",
            ),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="source_order",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="derived_stock_orders",
                to="production.productionorder",
            ),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="source_order_line",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="derived_stock_orders",
                to="production.productionorderline",
            ),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="source_shortage_quantity",
            field=models.DecimalField(
                decimal_places=3,
                default=Decimal("0.000"),
                max_digits=14,
            ),
        ),
    ]
