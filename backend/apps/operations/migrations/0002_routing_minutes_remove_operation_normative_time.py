from datetime import timedelta

from django.db import migrations, models


def copy_planned_time_to_minutes(apps, schema_editor):
    routing_step_model = apps.get_model("operations", "RoutingStep")
    for step in routing_step_model.objects.exclude(planned_time__isnull=True):
        planned_time = step.planned_time
        if isinstance(planned_time, timedelta):
            step.planned_minutes = round(planned_time.total_seconds() / 60)
        else:
            step.planned_minutes = None
        step.save(update_fields=["planned_minutes"])


class Migration(migrations.Migration):

    dependencies = [
        ("operations", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="routingstep",
            name="planned_minutes",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.RunPython(copy_planned_time_to_minutes, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="operation",
            name="normative_time",
        ),
        migrations.RemoveField(
            model_name="routingstep",
            name="planned_time",
        ),
    ]
