from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0005_nullable_line_specification"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorder",
            name="availability_status",
            field=models.CharField(
                choices=[
                    ("not_checked", "Not checked"),
                    ("no_lines", "No lines"),
                    ("available", "Available"),
                    ("shortage", "Shortage"),
                ],
                default="not_checked",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="availability_checked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
