from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.bom.models import Specification, SpecificationLine
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure

SPREADSHEET_NS = {
    "a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


class Command(BaseCommand):
    help = "Import catalog items and default-quantity specifications from the inventory XLSX layout."

    REQUIRED_HEADERS = [
        "SKU",
        "Тип",
        "Название",
        "Категория",
        "минимальный остаток",
        "минимальная партия",
        "Производится в микроэлектронике",
    ]

    def add_arguments(self, parser):
        parser.add_argument("--path", required=True, help="Path to the inventory .xlsx file")
        parser.add_argument(
            "--spec-version",
            dest="spec_version",
            default="1",
            help="Specification version to create/update",
        )
        parser.add_argument(
            "--default-quantity",
            dest="default_quantity",
            default="1",
            help="Quantity to use for each material line when the source file omits quantity",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.exists():
            raise CommandError(f"Inventory file not found: {path}")

        quantity = self._decimal(options["default_quantity"], "default quantity")
        rows = self._read_first_sheet_rows(path)
        if not rows:
            raise CommandError("Inventory file is empty")

        self._validate_headers(rows[0])
        unit, _ = UnitOfMeasure.objects.get_or_create(symbol="шт", defaults={"name": "шт"})
        groups = self._import_items(rows[1:], unit)
        line_count = self._import_specifications(groups, options["spec_version"], quantity)

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported inventory items: products={len(groups)}, lines={line_count}"
            )
        )

    def _validate_headers(self, header_row):
        headers = [str(value or "").strip() for value in header_row[: len(self.REQUIRED_HEADERS)]]
        if headers != self.REQUIRED_HEADERS:
            raise CommandError(
                "Unexpected header row. Expected: " + ", ".join(self.REQUIRED_HEADERS)
            )

    def _import_items(self, rows, unit):
        groups = []
        current_group = None
        for row_number, row in enumerate(rows, start=2):
            row = row[: len(self.REQUIRED_HEADERS)]
            row += [""] * (len(self.REQUIRED_HEADERS) - len(row))
            if self._is_blank_row(row):
                current_group = None
                continue

            sku, row_type, name, category_name, minimum_stock, minimum_batch, micro = [
                str(value or "").strip() for value in row
            ]
            if not sku or not row_type or not name or not category_name:
                raise CommandError(f"Row {row_number}: SKU, type, name, and category are required")

            if row_type == "Продукт":
                item = self._update_item(
                    sku=sku,
                    name=name,
                    category_name=category_name,
                    unit=unit,
                    item_type=Item.ItemType.PRODUCT,
                    minimum_stock=minimum_stock,
                    minimum_batch=minimum_batch,
                    produced_in_microelectronics=self._is_yes(micro),
                )
                current_group = {"product": item, "materials": []}
                groups.append(current_group)
                continue

            if row_type == "Материал":
                if current_group is None:
                    raise CommandError(f"Row {row_number}: material row has no product above it")
                item = self._update_item(
                    sku=sku,
                    name=name,
                    category_name=category_name,
                    unit=unit,
                    item_type=Item.ItemType.MATERIAL,
                    minimum_stock=minimum_stock,
                    minimum_batch="",
                    produced_in_microelectronics=False,
                )
                current_group["materials"].append(item)
                continue

            raise CommandError(f"Row {row_number}: unsupported type {row_type!r}")

        return groups

    def _update_item(
        self,
        *,
        sku,
        name,
        category_name,
        unit,
        item_type,
        minimum_stock,
        minimum_batch,
        produced_in_microelectronics,
    ):
        category, _ = ItemCategory.objects.get_or_create(name=category_name)
        item, _ = Item.objects.update_or_create(
            sku=sku,
            defaults={
                "name": name,
                "category": category,
                "base_unit": unit,
                "item_type": item_type,
                "minimum_stock_quantity": self._decimal(minimum_stock, f"{sku} minimum stock"),
                "minimum_production_quantity": self._decimal(
                    minimum_batch,
                    f"{sku} minimum production quantity",
                    default=Decimal("0"),
                ),
                "produced_in_microelectronics": produced_in_microelectronics,
            },
        )
        return item

    def _import_specifications(self, groups, version, quantity):
        line_count = 0
        for group in groups:
            product = group["product"]
            specification, _ = Specification.objects.update_or_create(
                product=product,
                version=version,
                defaults={
                    "code": self._specification_code(product, version),
                    "is_active": True,
                },
            )
            specification.lines.all().delete()
            for index, component in enumerate(group["materials"], start=1):
                SpecificationLine.objects.create(
                    specification=specification,
                    line_no=index * 10,
                    component=component,
                    quantity=quantity,
                    unit=component.base_unit,
                    component_type=component.item_type,
                )
                line_count += 1
        return line_count

    def _specification_code(self, product, version):
        base = f"BOM-{product.sku}" if version == "1" else f"BOM-{product.sku}-{version}"
        base = base[:50]
        candidate = base
        index = 2
        while Specification.objects.filter(code=candidate).exclude(product=product, version=version).exists():
            suffix = f"-{index}"
            candidate = f"{base[: 50 - len(suffix)]}{suffix}"
            index += 1
        return candidate

    def _decimal(self, value, label, default=None):
        text = str(value or "").strip().replace(",", ".")
        if text == "" and default is not None:
            return default.quantize(Decimal("0.001"))
        try:
            return Decimal(text).quantize(Decimal("0.001"))
        except (InvalidOperation, ValueError) as exc:
            raise CommandError(f"Invalid decimal value for {label}: {value!r}") from exc

    def _is_yes(self, value):
        return str(value or "").strip().casefold() in {"да", "yes", "true", "1"}

    def _is_blank_row(self, row):
        return all(str(value or "").strip() == "" for value in row)

    def _read_first_sheet_rows(self, path):
        with ZipFile(path) as archive:
            shared_strings = self._read_shared_strings(archive)
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            relmap = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
            sheet = workbook.findall(".//a:sheet", SPREADSHEET_NS)[0]
            rel_id = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            sheet_path = "xl/" + relmap[rel_id].lstrip("/")
            document = ET.fromstring(archive.read(sheet_path))

        rows = []
        for row in document.findall(".//a:sheetData/a:row", SPREADSHEET_NS):
            row_index = int(row.attrib["r"])
            while len(rows) < row_index:
                rows.append([])
            values = rows[row_index - 1]
            for cell in row.findall("a:c", SPREADSHEET_NS):
                column_index = self._column_index(cell.attrib.get("r", "A1"))
                while len(values) <= column_index:
                    values.append("")
                values[column_index] = self._cell_value(cell, shared_strings)
        return rows

    def _read_shared_strings(self, archive):
        if "xl/sharedStrings.xml" not in archive.namelist():
            return []
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
        return [
            "".join(node.text or "" for node in item.findall(".//a:t", SPREADSHEET_NS))
            for item in root.findall("a:si", SPREADSHEET_NS)
        ]

    def _cell_value(self, cell, shared_strings):
        cell_type = cell.attrib.get("t")
        value = cell.find("a:v", SPREADSHEET_NS)
        text = "" if value is None else value.text or ""
        if cell_type == "s" and text != "":
            return shared_strings[int(text)]
        if cell_type == "inlineStr":
            return "".join(node.text or "" for node in cell.findall(".//a:t", SPREADSHEET_NS))
        return text.strip() if isinstance(text, str) else text

    def _column_index(self, reference):
        letters = []
        for char in reference:
            if char.isalpha():
                letters.append(char.upper())
            else:
                break
        index = 0
        for char in letters:
            index = index * 26 + ord(char) - ord("A") + 1
        return index - 1
