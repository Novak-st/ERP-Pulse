from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("production", "0015_seed_microelectronics_tags_from_logistics"),
    ]

    operations = [
        migrations.AddField(
            model_name="productionorder",
            name="company",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="delivery",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="responsible",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="productionorder",
            name="packaging",
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
