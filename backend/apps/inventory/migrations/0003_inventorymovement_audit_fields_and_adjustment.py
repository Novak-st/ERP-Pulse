from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0003_production_order_type"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("inventory", "0002_reservation_trace_and_shipment"),
    ]

    operations = [
        migrations.AddField(
            model_name="inventorymovement",
            name="comment",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="inventorymovement",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="inventory_movements",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="inventorymovement",
            name="production_order",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="inventory_movements",
                to="production.productionorder",
            ),
        ),
        migrations.AddField(
            model_name="inventorymovement",
            name="production_order_line",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="inventory_movements",
                to="production.productionorderline",
            ),
        ),
        migrations.AddField(
            model_name="inventorymovement",
            name="quantity_after",
            field=models.DecimalField(blank=True, decimal_places=3, max_digits=14, null=True),
        ),
        migrations.AddField(
            model_name="inventorymovement",
            name="quantity_before",
            field=models.DecimalField(blank=True, decimal_places=3, max_digits=14, null=True),
        ),
        migrations.AlterField(
            model_name="inventorymovement",
            name="movement_type",
            field=models.CharField(
                choices=[
                    ("receipt", "Receipt"),
                    ("adjustment", "Adjustment"),
                    ("reserve", "Reserve"),
                    ("production_issue", "Production issue"),
                    ("production_receipt", "Production receipt"),
                    ("shipment", "Shipment"),
                ],
                max_length=32,
            ),
        ),
    ]
