from django.db import migrations, models


def migrate_status_values(apps, schema_editor):
    ProductionOrder = apps.get_model("production", "ProductionOrder")
    ProductionOrderLine = apps.get_model("production", "ProductionOrderLine")

    ProductionOrder.objects.filter(status="reserve").update(status="in_work")
    ProductionOrder.objects.filter(status="in_progress").update(status="in_work")
    ProductionOrder.objects.filter(status="partially_done").update(status="in_work")
    ProductionOrder.objects.filter(status="done").update(status="ready")
    ProductionOrder.objects.filter(status="closed").update(status="shipped")
    ProductionOrder.objects.filter(status="cancelled").update(status="new")

    ProductionOrderLine.objects.filter(status="draft").update(status="new")
    ProductionOrderLine.objects.filter(status="planned").update(status="new")
    ProductionOrderLine.objects.filter(status="reserved").update(status="new")
    ProductionOrderLine.objects.filter(status="cancelled").update(status="new")


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(migrate_status_values, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="productionorder",
            name="status",
            field=models.CharField(
                choices=[
                    ("new", "New"),
                    ("in_work", "In work"),
                    ("ready", "Ready"),
                    ("shipped", "Shipped"),
                ],
                default="new",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="productionorderline",
            name="status",
            field=models.CharField(
                choices=[
                    ("new", "New"),
                    ("assigned", "Assigned"),
                    ("in_progress", "In progress"),
                    ("done", "Done"),
                ],
                default="new",
                max_length=20,
            ),
        ),
    ]
