from decimal import Decimal

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("production", "0012_microelectronics_wip_movement"),
    ]

    operations = [
        migrations.CreateModel(
            name="MicroelectronicsStageAssignment",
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
                    "stage",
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
                (
                    "status",
                    models.CharField(
                        choices=[("active", "Active"), ("closed", "Closed")],
                        default="active",
                        max_length=16,
                    ),
                ),
                ("comment", models.TextField(blank=True)),
                (
                    "movement",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="stage_assignments",
                        to="production.microelectronicswipmovement",
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="microelectronics_stage_assignments",
                        to="production.productionorder",
                    ),
                ),
                (
                    "order_line",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="microelectronics_stage_assignments",
                        to="production.productionorderline",
                    ),
                ),
            ],
            options={
                "ordering": ["created_at", "id"],
            },
        ),
        migrations.AddField(
            model_name="microelectronicsstageassignment",
            name="assignees",
            field=models.ManyToManyField(
                blank=True,
                related_name="microelectronics_stage_assignments",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddConstraint(
            model_name="microelectronicsstageassignment",
            constraint=models.CheckConstraint(
                check=models.Q(("quantity__gte", Decimal("0"))),
                name="production_microelectronics_assignment_quantity_nonnegative",
            ),
        ),
    ]
