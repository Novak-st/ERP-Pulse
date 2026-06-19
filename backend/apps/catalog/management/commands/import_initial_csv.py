import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.inventory.models import StockBalance
from apps.warehouses.models import Warehouse


class Command(BaseCommand):
    help = "Import initial catalog and stock balances from exported CSV files."

    def add_arguments(self, parser):
        parser.add_argument(
            "--source",
            default="",
            help="Directory containing catalog_item.csv, catalog_itemcategory.csv, and inventory_stockbalance.csv.",
        )

    def handle(self, *args, **options):
        source = self._resolve_source(options["source"])
        category_path = source / "catalog_itemcategory.csv"
        item_path = source / "catalog_item.csv"
        stock_path = source / "inventory_stockbalance.csv"

        for path in (category_path, item_path, stock_path):
            if not path.exists():
                raise CommandError(f"Required CSV file is missing: {path}")

        with transaction.atomic():
            category_map, category_count = self._import_categories(category_path)
            unit_map, item_map, item_count = self._import_items(item_path, category_map)
            warehouse_map, balance_count = self._import_stock_balances(
                stock_path,
                item_map,
                warehouse_map={},
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Imported initial CSV data: "
                f"categories={category_count}, units={len(unit_map)}, "
                f"items={item_count}, warehouses={len(warehouse_map)}, "
                f"balances={balance_count}"
            )
        )

    def _resolve_source(self, raw_source):
        if raw_source:
            source = Path(raw_source)
            if not source.is_absolute():
                source = Path.cwd() / source
            return source

        candidates = [
            settings.BASE_DIR.parent / "docs" / "data_first",
            settings.BASE_DIR.parent.parent.parent / "docs" / "data_first",
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        raise CommandError("CSV source directory was not provided and docs/data_first was not found.")

    def _read_rows(self, path):
        with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            yield from csv.DictReader(csv_file)

    def _import_categories(self, path):
        category_map = {}
        count = 0
        for row in self._read_rows(path):
            name = (row.get("name") or row.get("code") or "Uncategorized").strip()
            category, created = ItemCategory.objects.get_or_create(name=name)
            if not created and category.name != name:
                category.name = name
                category.save(update_fields=["name", "updated_at"])
            if row.get("id"):
                category_map[row["id"]] = category
            count += 1
        return category_map, count

    def _import_items(self, path, category_map):
        unit_map = {}
        item_map = {}
        count = 0
        fallback_category, _ = ItemCategory.objects.get_or_create(name="Uncategorized")

        for row in self._read_rows(path):
            sku = (row.get("sku") or row.get("code") or "").strip()
            name = (row.get("name") or sku).strip()
            if not sku or not name:
                continue

            unit_label = (row.get("base_unit_label") or "pcs").strip()
            unit = unit_map.get(unit_label)
            if unit is None:
                unit, _ = UnitOfMeasure.objects.get_or_create(
                    symbol=unit_label,
                    defaults={"name": unit_label},
                )
                unit_map[unit_label] = unit

            category = category_map.get(row.get("category_id"))
            if category is None and row.get("category_label"):
                category, _ = ItemCategory.objects.get_or_create(
                    name=row["category_label"].strip() or "Uncategorized"
                )
            if category is None:
                category = fallback_category

            item_type = row.get("item_type") or Item.ItemType.MATERIAL
            if item_type not in Item.ItemType.values:
                item_type = Item.ItemType.MATERIAL

            item, _ = Item.objects.update_or_create(
                sku=sku,
                defaults={
                    "name": name,
                    "item_type": item_type,
                    "minimum_stock_quantity": self._decimal(row.get("minimum_stock_quantity") or row.get("min_stock")),
                    "category": category,
                    "base_unit": unit,
                },
            )
            if row.get("id"):
                item_map[row["id"]] = item
            count += 1

        return unit_map, item_map, count

    def _import_stock_balances(self, path, item_map, warehouse_map):
        count = 0
        for row in self._read_rows(path):
            item = item_map.get(row.get("item_id"))
            if item is None:
                continue

            warehouse_id = row.get("warehouse_id") or "0"
            warehouse = warehouse_map.get(warehouse_id)
            if warehouse is None:
                label = (row.get("warehouse_label") or f"Warehouse {warehouse_id}").strip()
                warehouse, _ = Warehouse.objects.update_or_create(
                    code=f"WH-{warehouse_id}",
                    defaults={"name": label},
                )
                warehouse_map[warehouse_id] = warehouse

            StockBalance.objects.update_or_create(
                warehouse=warehouse,
                item=item,
                defaults={
                    "quantity_on_hand": self._decimal(row.get("quantity_on_hand")),
                    "quantity_reserved": self._decimal(row.get("quantity_reserved")),
                },
            )
            minimum_stock = self._decimal(row.get("min_stock"))
            if minimum_stock > item.minimum_stock_quantity:
                item.minimum_stock_quantity = minimum_stock
                item.save(update_fields=["minimum_stock_quantity", "updated_at"])
            count += 1
        return warehouse_map, count

    def _decimal(self, value):
        try:
            return Decimal(value or "0")
        except (InvalidOperation, TypeError):
            return Decimal("0")
