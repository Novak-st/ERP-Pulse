from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0008_order_line_sale_price"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorder",
            name="actual_shipped_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
