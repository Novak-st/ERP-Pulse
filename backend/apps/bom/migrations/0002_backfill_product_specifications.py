from django.db import migrations


def default_specification_code(Specification, sku):
    base = f"BOM-{sku}"[:50]
    candidate = base
    index = 2
    while Specification.objects.filter(code=candidate).exists():
        suffix = f"-{index}"
        candidate = f"{base[: 50 - len(suffix)]}{suffix}"
        index += 1
    return candidate


def backfill_product_specifications(apps, schema_editor):
    Item = apps.get_model("catalog", "Item")
    Specification = apps.get_model("bom", "Specification")

    product_ids_with_specification = Specification.objects.values("product_id")
    products_without_specifications = (
        Item.objects.filter(item_type="product")
        .exclude(id__in=product_ids_with_specification)
        .order_by("id")
    )

    for product in products_without_specifications:
        Specification.objects.create(
            code=default_specification_code(Specification, product.sku),
            product=product,
            version="1",
            is_active=True,
            effective_from=None,
            effective_to=None,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0008_item_produced_in_microelectronics"),
        ("bom", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            backfill_product_specifications,
            migrations.RunPython.noop,
        ),
    ]
