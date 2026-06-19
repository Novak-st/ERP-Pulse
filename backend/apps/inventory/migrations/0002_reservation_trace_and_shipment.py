from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0002_status_workflow"),
        ("inventory", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="inventorymovement",
            name="movement_type",
            field=models.CharField(
                choices=[
                    ("receipt", "Receipt"),
                    ("reserve", "Reserve"),
                    ("production_issue", "Production issue"),
                    ("production_receipt", "Production receipt"),
                    ("shipment", "Shipment"),
                ],
                max_length=32,
            ),
        ),
        migrations.AddField(
            model_name="stockreservation",
            name="is_closed",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="stockreservation",
            name="production_order",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="stock_reservations",
                to="production.productionorder",
            ),
        ),
        migrations.AddField(
            model_name="stockreservation",
            name="production_order_line",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="stock_reservations",
                to="production.productionorderline",
            ),
        ),
        migrations.AddField(
            model_name="stockreservation",
            name="reservation_type",
            field=models.CharField(
                choices=[
                    ("material", "Material"),
                    ("finished_good", "Finished good"),
                ],
                default="material",
                max_length=20,
            ),
        ),
    ]
