from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0007_item_notes"),
    ]

    operations = [
        migrations.AddField(
            model_name="item",
            name="produced_in_microelectronics",
            field=models.BooleanField(default=False),
        ),
    ]
