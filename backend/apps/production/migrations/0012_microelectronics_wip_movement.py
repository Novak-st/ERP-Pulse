from decimal import Decimal

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("production", "0011_microelectronics_fields"),
    ]

    operations = [
        migrations.CreateModel(
            name="MicroelectronicsWipMovement",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "source_stage",
                    models.CharField(
                        choices=[
                            ("plan", "Plan"),
                            ("smt", "SMT"),
                            ("manual_assembly", "Manual assembly"),
                            ("flashing", "Flashing"),
                            ("qc", "QC"),
                            ("ready_for_stock", "Ready for stock"),
                            ("rework", "Rework"),
                            ("scrap", "Scrap"),
                            ("stock", "Stock"),
                        ],
                        max_length=32,
                    ),
                ),
                (
                    "target_stage",
                    models.CharField(
                        choices=[
                            ("plan", "Plan"),
                            ("smt", "SMT"),
                            ("manual_assembly", "Manual assembly"),
                            ("flashing", "Flashing"),
                            ("qc", "QC"),
                            ("ready_for_stock", "Ready for stock"),
                            ("rework", "Rework"),
                            ("scrap", "Scrap"),
                            ("stock", "Stock"),
                        ],
                        max_length=32,
                    ),
                ),
                ("quantity", models.DecimalField(decimal_places=3, max_digits=14)),
                ("comment", models.TextField(blank=True)),
                ("defect_reason", models.CharField(blank=True, max_length=255)),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="microelectronics_wip_movements",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="microelectronics_wip_movements",
                        to="production.productionorder",
                    ),
                ),
                (
                    "order_line",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="microelectronics_wip_movements",
                        to="production.productionorderline",
                    ),
                ),
            ],
            options={
                "ordering": ["created_at", "id"],
            },
        ),
        migrations.AddConstraint(
            model_name="microelectronicswipmovement",
            constraint=models.CheckConstraint(
                check=models.Q(("quantity__gt", Decimal("0"))),
                name="production_microelectronics_wip_quantity_positive",
            ),
        ),
        migrations.AddConstraint(
            model_name="microelectronicswipmovement",
            constraint=models.UniqueConstraint(
                condition=models.Q(("source_stage", "plan")),
                fields=("order_line",),
                name="production_microelectronics_wip_unique_start",
            ),
        ),
    ]
