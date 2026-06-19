from collections import Counter
from decimal import Decimal
from difflib import SequenceMatcher
from hashlib import sha1
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.bom.models import Specification, SpecificationLine
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.operations.models import Operation, RoutingStep

SPREADSHEET_NS = {
    "a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


class Command(BaseCommand):
    help = "Import a production specification from the exported XLSX layout."

    def add_arguments(self, parser):
        parser.add_argument("--path", required=True, help="Path to the specification .xlsx file")
        parser.add_argument(
            "--spec-version",
            dest="spec_version",
            default="2026-05-21",
            help="Specification version to create/update",
        )
        parser.add_argument("--threshold", type=float, default=0.90, help="Minimum match score for existing items")

    @transaction.atomic
    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.exists():
            raise CommandError(f"Specification file not found: {path}")

        cells = self._read_first_sheet(path)
        product_name = cells.get("D4")
        if not product_name:
            raise CommandError("Could not find product name in cell D4")

        version = options["spec_version"]
        product, product_score, product_created = self._get_or_create_product(
            product_name,
            options["threshold"],
        )

        specification, _ = Specification.objects.update_or_create(
            product=product,
            version=version,
            defaults={
                "code": f"BOM-{product.sku}-{version}"[:50],
                "is_active": True,
            },
        )
        specification.lines.all().delete()
        specification.routing_steps.all().delete()

        line_count = 0
        created_items = 0
        for index, row in enumerate(self._composition_rows(cells), start=1):
            unit = self._get_unit(row["unit"])
            component, score, created = self._get_or_create_component(
                row["name"],
                unit,
                options["threshold"],
            )
            if created:
                created_items += 1
            elif component.base_unit_id != unit.id:
                component.base_unit = unit
                component.save(update_fields=["base_unit", "updated_at"])

            SpecificationLine.objects.create(
                specification=specification,
                line_no=index * 10,
                component=component,
                quantity=Decimal(str(row["quantity"])).quantize(Decimal("0.001")),
                unit=unit,
                component_type=component.item_type,
                note="" if score >= options["threshold"] else "Created from imported specification",
            )
            line_count += 1

        route_count = 0
        for index, row in enumerate(self._operation_rows(cells), start=1):
            operation = self._get_or_create_operation(row["name"])
            RoutingStep.objects.create(
                specification=specification,
                step_no=index * 10,
                operation=operation,
                planned_minutes=self._hours_to_minutes(row["time"]),
                is_active=True,
            )
            route_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                "Imported specification "
                f"{specification.code}: lines={line_count}, route_steps={route_count}, "
                f"created_items={created_items}, created_product={int(product_created)}"
            )
        )

    def _read_first_sheet(self, path):
        with ZipFile(path) as archive:
            shared_strings = self._read_shared_strings(archive)
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            relmap = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
            sheet = workbook.findall(".//a:sheet", SPREADSHEET_NS)[0]
            rel_id = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            sheet_path = "xl/" + relmap[rel_id].lstrip("/")
            document = ET.fromstring(archive.read(sheet_path))

        cells = {}
        for cell in document.findall(".//a:sheetData/a:row/a:c", SPREADSHEET_NS):
            reference = cell.attrib.get("r")
            cell_type = cell.attrib.get("t")
            value = cell.find("a:v", SPREADSHEET_NS)
            text = "" if value is None else value.text or ""
            if cell_type == "s" and text != "":
                text = shared_strings[int(text)]
            elif cell_type == "inlineStr":
                text = "".join(node.text or "" for node in cell.findall(".//a:t", SPREADSHEET_NS))
            cells[reference] = text.strip() if isinstance(text, str) else text
        return cells

    def _read_shared_strings(self, archive):
        if "xl/sharedStrings.xml" not in archive.namelist():
            return []
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
        return [
            "".join(node.text or "" for node in item.findall(".//a:t", SPREADSHEET_NS))
            for item in root.findall("a:si", SPREADSHEET_NS)
        ]

    def _composition_rows(self, cells):
        start = self._find_row(cells, "Состав")
        stop = self._find_row(cells, "Технологическая операция", required=False)
        if stop is None:
            stop = max(int(reference[1:]) for reference in cells if reference.startswith("B")) + 1
        for row_number in range(start + 1, stop):
            name = cells.get(f"B{row_number}", "")
            quantity = cells.get(f"L{row_number}", "")
            unit = cells.get(f"J{row_number}", "")
            if name and quantity and unit:
                yield {"name": name, "quantity": quantity, "unit": unit}

    def _operation_rows(self, cells):
        start = self._find_row(cells, "Технологическая операция", required=False)
        if start is None:
            return
        for row_number in range(start + 1, start + 80):
            name = cells.get(f"B{row_number}", "")
            time = cells.get(f"J{row_number}", "")
            quantity = cells.get(f"L{row_number}", "")
            if not name and row_number > start + 1:
                break
            if name and time and quantity:
                yield {"name": name, "time": time, "quantity": quantity}

    def _find_row(self, cells, marker, required=True):
        for reference, value in cells.items():
            if reference.startswith("B") and value == marker:
                return int(reference[1:])
        if not required:
            return None
        raise CommandError(f"Could not find section marker: {marker}")

    def _get_unit(self, symbol):
        unit, _ = UnitOfMeasure.objects.get_or_create(
            symbol=symbol,
            defaults={"name": symbol},
        )
        return unit

    def _get_or_create_component(self, name, unit, threshold):
        score, item = self._match_item(name)
        if score >= threshold:
            return item, score, False

        category, _ = ItemCategory.objects.get_or_create(name="Imported specification materials")
        sku = f"SPEC-AUTO-{sha1(self._normalize(name).encode('utf-8')).hexdigest()[:8].upper()}"
        item, created = Item.objects.get_or_create(
            sku=sku,
            defaults={
                "name": name,
                "category": category,
                "base_unit": unit,
                "item_type": Item.ItemType.MATERIAL,
            },
        )
        return item, score, created

    def _get_or_create_product(self, name, threshold):
        score, item = self._match_item(name)
        if score >= threshold:
            return item, score, False

        unit = self._get_unit("шт")
        category, _ = ItemCategory.objects.get_or_create(name="Imported specification products")
        sku = f"SPEC-PROD-{sha1(self._normalize(name).encode('utf-8')).hexdigest()[:8].upper()}"
        item, created = Item.objects.get_or_create(
            sku=sku,
            defaults={
                "name": name,
                "category": category,
                "base_unit": unit,
                "item_type": Item.ItemType.PRODUCT,
            },
        )
        return item, score, created

    def _get_or_create_operation(self, name):
        code = f"OP-{sha1(self._normalize(name).encode('utf-8')).hexdigest()[:8].upper()}"
        operation, _ = Operation.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "is_active": True,
            },
        )
        return operation

    def _match_item(self, name):
        matches = [
            (self._score(name, item.name), item)
            for item in Item.objects.select_related("base_unit", "category")
        ]
        return max(matches, key=lambda match: match[0])

    def _score(self, left, right):
        left_norm = self._normalize(left)
        right_norm = self._normalize(right)
        left_primary = self._primary_name(left)
        right_primary = self._primary_name(right)
        if left_norm == right_norm:
            return 1.0
        if (
            left_primary
            and left_primary == right_primary
            and self._voltage_tokens(self._important_tokens(left_primary))
        ):
            return 0.98
        if len(left_norm) >= 6 and len(right_norm) >= 6 and (
            left_norm in right_norm or right_norm in left_norm
        ):
            substring_score = 0.92
        else:
            substring_score = 0

        sequence_score = SequenceMatcher(None, left_norm, right_norm).ratio()
        token_score = self._token_score(left_norm, right_norm)
        score = max(sequence_score, token_score, substring_score)

        left_tokens = self._important_tokens(left_norm)
        right_tokens = self._important_tokens(right_norm)
        left_extra = left_tokens - right_tokens
        right_extra = right_tokens - left_tokens
        left_primary_tokens = self._important_tokens(left_primary)
        right_primary_tokens = self._important_tokens(right_primary)
        primary_extra = right_primary_tokens - left_primary_tokens
        if (
            left_primary
            and right_primary
            and left_primary != right_primary
            and not self._is_voltage_alternative(primary_extra)
        ):
            primary_union = left_primary_tokens | right_primary_tokens
            primary_score = (
                len(left_primary_tokens & right_primary_tokens) / len(primary_union)
                if primary_union
                else 0
            )
            score = min(score, max(0.85, primary_score))
        if left_extra and left_tokens > right_tokens:
            score = min(score, token_score)
        if right_extra and right_tokens > left_tokens and self._is_voltage_alternative(right_extra):
            score = max(score, 0.92)

        left_voltage = self._voltage_tokens(left_tokens)
        right_voltage = self._voltage_tokens(right_tokens)
        if left_voltage and right_voltage and left_voltage.isdisjoint(right_voltage):
            score = min(score, 0.85)

        left_side = left_tokens & {"двусторонняя", "односторонняя"}
        right_side = right_tokens & {"двусторонняя", "односторонняя"}
        if left_side and right_side and left_side.isdisjoint(right_side):
            score = min(score, 0.85)

        return score

    def _normalize(self, value):
        text = (value or "").casefold().replace("ё", "е").replace(", сборка", "")
        replacements = {
            "светодиодный дорожный знак": "",
            "импульсная светодиодная стрелка": "",
            "светодиодный барьер": "",
            "дорожный знак": "",
            "табло контроля скорости": "",
            "знак дорожный с внутренней подсветкой": "",
            "с внутренней подсветкой": "",
            "комплект светодиодных модулей": "комплект",
            "светодиодных модулей": "",
            "типоразмер": "т р",
            "типоразмера": "т р",
            "ii т р": "ii",
            "iii т р": "iii",
            "ii типоразмер": "ii",
            "iii типоразмер": "iii",
            "двустороняя": "двусторонняя",
            "одностороняя": "односторонняя",
            "x": "х",
        }
        for old, new in replacements.items():
            text = text.replace(old, new)
        return " ".join("".join(char if char.isalnum() else " " for char in text).split())

    def _primary_name(self, value):
        return self._normalize((value or "").split("(", 1)[0])

    def _token_score(self, left_norm, right_norm):
        left_counts = Counter(self._important_token_list(left_norm))
        right_counts = Counter(self._important_token_list(right_norm))
        if not left_counts or not right_counts:
            return 0
        shared = sum((left_counts & right_counts).values())
        union = sum((left_counts | right_counts).values())
        return shared / union

    def _important_tokens(self, normalized):
        return set(self._important_token_list(normalized))

    def _important_token_list(self, normalized):
        stop_words = {
            "в",
            "и",
            "с",
            "на",
            "для",
            "мм",
            "шт",
            "тип",
            "размер",
            "габаритные",
            "размеры",
            "сборка",
        }
        tokens = []
        for token in normalized.split():
            if token in stop_words:
                continue
            if len(token) > 1 or token.isdigit() or token in {"б", "ж", "к", "м", "о", "п"}:
                tokens.append(token)
        return tokens

    def _voltage_tokens(self, tokens):
        return {token for token in tokens if token.endswith("в") and token[:-1].isdigit()}

    def _is_voltage_alternative(self, tokens):
        return bool(tokens) and tokens == self._voltage_tokens(tokens)

    def _hours_to_minutes(self, value):
        hours = Decimal(str(value))
        return int((hours * Decimal("60")).to_integral_value())
