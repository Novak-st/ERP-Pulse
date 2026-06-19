from django.db import migrations


def classify_items_from_bom(apps, schema_editor):
    Item = apps.get_model("catalog", "Item")
    Specification = apps.get_model("bom", "Specification")
    SpecificationLine = apps.get_model("bom", "SpecificationLine")

    product_ids = Specification.objects.values_list("product_id", flat=True).distinct()
    Item.objects.filter(id__in=product_ids).update(item_type="product")

    component_ids = SpecificationLine.objects.values_list("component_id", flat=True).distinct()
    Item.objects.filter(id__in=component_ids, item_type="material").update(item_type="material")


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0002_item_item_type"),
        ("bom", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(classify_items_from_bom, migrations.RunPython.noop),
    ]
