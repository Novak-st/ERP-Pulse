from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("logistics", "0004_logisticstaskevent"),
    ]

    operations = [
        migrations.AlterField(
            model_name="logisticstask",
            name="address_text",
            field=models.TextField(blank=True),
        ),
    ]
