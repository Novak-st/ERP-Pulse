from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0004_inventorymovement_transfer_types"),
    ]

    operations = [
        migrations.AlterField(
            model_name="inventorymovement",
            name="movement_type",
            field=models.CharField(
                choices=[
                    ("receipt", "Receipt"),
                    ("adjustment", "Adjustment"),
                    ("reserve", "Reserve"),
                    ("cancel_reserve", "Cancel reserve"),
                    ("production_issue", "Production issue"),
                    ("production_receipt", "Production receipt"),
                    ("shipment", "Shipment"),
                    ("transfer_out", "Transfer out"),
                    ("transfer_in", "Transfer in"),
                ],
                max_length=32,
            ),
        ),
    ]
