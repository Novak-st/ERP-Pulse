from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("bom", "0001_initial"),
        ("production", "0004_production_order_source_traceability"),
    ]

    operations = [
        migrations.AlterField(
            model_name="productionorderline",
            name="specification",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="production_order_lines",
                to="bom.specification",
            ),
        ),
    ]
