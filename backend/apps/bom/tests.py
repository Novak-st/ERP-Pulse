from decimal import Decimal
from pathlib import Path
from shutil import rmtree
from zipfile import ZipFile
from xml.sax.saxutils import escape

from django.conf import settings
from django.apps import apps as django_apps
from django.contrib import admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
from django.test.utils import captured_stdout
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.bom.models import Specification, SpecificationLine
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.common.models import FileAttachment
from apps.operations.models import RoutingStep


def grant_module_access(
    user,
    module,
    view_scope=ModuleAccessRule.Scope.ALL,
    action_scope=ModuleAccessRule.Scope.ALL,
    can_delete=True,
):
    group = AccessGroup.objects.create(
        name=f"{user.username}-{module}-access",
        code=f"{user.username}-{module}-access",
    )
    ModuleAccessRule.objects.create(
        group=group,
        module=module,
        view_scope=view_scope,
        action_scope=action_scope,
        can_delete=can_delete,
    )
    UserAccessGroup.objects.create(user=user, group=group)


class BomAppRegistrationTests(TestCase):
    def test_bom_operations_production_and_tasks_apps_are_installed(self):
        self.assertTrue(django_apps.is_installed("apps.bom"))
        self.assertTrue(django_apps.is_installed("apps.operations"))
        self.assertTrue(django_apps.is_installed("apps.production"))
        self.assertTrue(django_apps.is_installed("apps.tasks"))


class BomModelTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Products")
        self.product = Item.objects.create(
            sku="FG-001",
            name="Finished product",
            category=self.category,
            base_unit=self.unit,
        )
        self.component = Item.objects.create(
            sku="RM-001",
            name="Raw material",
            category=self.category,
            base_unit=self.unit,
        )

    def _get_model(self, app_label, model_name):
        model = django_apps.get_model(app_label, model_name, require_ready=False)
        self.assertIsNotNone(model, f"{app_label}.{model_name} must be registered")
        return model

    def test_specification_is_unique_per_product_and_version(self):
        specification_model = self._get_model("bom", "Specification")

        specification_model.objects.create(
            code="BOM-FG-001-V1",
            product=self.product,
            version="v1",
        )

        with self.assertRaises(IntegrityError):
            specification_model.objects.create(
                code="BOM-FG-001-V1-DUP",
                product=self.product,
                version="v1",
            )

    def test_specification_line_is_unique_per_specification_and_line_number(self):
        specification_model = self._get_model("bom", "Specification")
        line_model = self._get_model("bom", "SpecificationLine")
        specification = specification_model.objects.create(
            code="BOM-FG-001-V1",
            product=self.product,
            version="v1",
        )

        line_model.objects.create(
            specification=specification,
            line_no=10,
            component=self.component,
            quantity=Decimal("2.500"),
        )

        with self.assertRaises(IntegrityError):
            line_model.objects.create(
                specification=specification,
                line_no=10,
                component=self.component,
                quantity=Decimal("1.000"),
            )


class BomAdminTests(TestCase):
    def test_bom_models_are_registered_in_admin(self):
        self.assertIn(Specification, admin.site._registry)
        self.assertIn(SpecificationLine, admin.site._registry)

    def test_specification_admin_embeds_specification_lines(self):
        specification_admin = admin.site._registry[Specification]

        inline_models = {inline.model for inline in specification_admin.inlines}
        self.assertIn(SpecificationLine, inline_models)
        self.assertIn("product", specification_admin.list_display)


class BomApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="bom-api",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        grant_module_access(
            self.user,
            ModuleAccessRule.Module.SPECIFICATIONS,
            can_delete=True,
        )
        self.client.force_authenticate(user=self.user)
        self.unit = UnitOfMeasure.objects.create(name="API Piece", symbol="api-pc")
        self.product_category = ItemCategory.objects.create(name="API Products")
        self.material_category = ItemCategory.objects.create(name="API Materials")
        self.product = Item.objects.create(
            sku="FG-BOM-API-001",
            name="BOM product",
            category=self.product_category,
            base_unit=self.unit,
            item_type="product",
        )
        self.material = Item.objects.create(
            sku="MAT-BOM-API-001",
            name="BOM material",
            category=self.material_category,
            base_unit=self.unit,
            item_type="material",
            purchase_price=Decimal("7.500"),
        )

    def test_can_create_specification_with_lines(self):
        specification_response = self.client.post(
            "/api/bom/specifications/",
            {
                "code": "BOM-API-001",
                "product": self.product.id,
                "version": "v1",
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(specification_response.status_code, 201)
        self.assertFalse(specification_response.data["has_materials"])
        line_response = self.client.post(
            "/api/bom/specification-lines/",
            {
                "specification": specification_response.data["id"],
                "line_no": 10,
                "component": self.material.id,
                "quantity": "2.500",
                "unit": self.unit.id,
                "component_type": "material",
            },
            format="json",
        )

        self.assertEqual(line_response.status_code, 201)
        detail_response = self.client.get(
            f"/api/bom/specifications/{specification_response.data['id']}/"
        )
        self.assertEqual(detail_response.status_code, 200)
        self.assertTrue(detail_response.data["has_materials"])
        self.assertEqual(detail_response.data["lines"][0]["component_name"], "BOM material")
        self.assertEqual(detail_response.data["lines"][0]["component_purchase_price"], "7.500")

    def test_specifications_can_be_filtered_by_product(self):
        specification_model = django_apps.get_model("bom", "Specification")
        specification_model.objects.create(
            code="BOM-API-002",
            product=self.product,
            version="v1",
        )

        response = self.client.get(
            "/api/bom/specifications/",
            {"product": self.product.id},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["product_sku"], "FG-BOM-API-001")

    def test_can_copy_specification_with_lines(self):
        specification = Specification.objects.create(
            code="BOM-API-COPY-SOURCE",
            product=self.product,
            version="v1",
        )
        SpecificationLine.objects.create(
            specification=specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("3.000"),
            unit=self.unit,
            component_type=SpecificationLine.ComponentType.MATERIAL,
            note="copy me",
        )

        response = self.client.post(f"/api/bom/specifications/{specification.id}/copy/")

        self.assertEqual(response.status_code, 201)
        copied = Specification.objects.get(id=response.data["id"])
        self.assertEqual(copied.product, self.product)
        self.assertEqual(copied.version, "v1-copy")
        self.assertNotEqual(copied.code, specification.code)
        self.assertEqual(copied.lines.count(), 1)
        copied_line = copied.lines.get()
        self.assertEqual(copied_line.line_no, 10)
        self.assertEqual(copied_line.component, self.material)
        self.assertEqual(copied_line.quantity, Decimal("3.000"))
        self.assertEqual(copied_line.unit, self.unit)
        self.assertEqual(copied_line.component_type, SpecificationLine.ComponentType.MATERIAL)
        self.assertEqual(copied_line.note, "copy me")

    def test_can_manage_specification_files(self):
        specification = Specification.objects.create(
            code="BOM-API-FILES",
            product=self.product,
            version="v1",
        )
        uploaded_file = SimpleUploadedFile(
            "drawing.txt",
            b"spec file",
            content_type="text/plain",
        )

        upload_response = self.client.post(
            f"/api/bom/specifications/{specification.id}/files/",
            {"files": [uploaded_file]},
            format="multipart",
        )

        self.assertEqual(upload_response.status_code, 201)
        self.assertEqual(upload_response.data[0]["original_name"], "drawing.txt")
        attachment = FileAttachment.objects.get(object_id=specification.id)
        list_response = self.client.get(f"/api/bom/specifications/{specification.id}/files/")
        delete_response = self.client.delete(
            f"/api/bom/specifications/{specification.id}/files/{attachment.id}/"
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data[0]["id"], attachment.id)
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(FileAttachment.objects.filter(pk=attachment.id).exists())

    def test_read_only_specifications_user_can_read_but_cannot_mutate(self):
        specification = Specification.objects.create(
            code="BOM-READ-ONLY",
            product=self.product,
            version="v1",
        )
        user = User.objects.create_user(username="bom-read-only", password="password")
        grant_module_access(
            user,
            ModuleAccessRule.Module.SPECIFICATIONS,
            action_scope=ModuleAccessRule.Scope.NONE,
            can_delete=False,
        )
        self.client.force_authenticate(user=user)

        list_response = self.client.get("/api/bom/specifications/")
        detail_response = self.client.get(f"/api/bom/specifications/{specification.id}/")
        create_response = self.client.post(
            "/api/bom/specifications/",
            {
                "code": "BOM-BLOCKED",
                "product": self.product.id,
                "version": "blocked",
            },
            format="json",
        )
        line_response = self.client.post(
            "/api/bom/specification-lines/",
            {
                "specification": specification.id,
                "line_no": 10,
                "component": self.material.id,
                "quantity": "1.000",
                "unit": self.unit.id,
                "component_type": "material",
            },
            format="json",
        )
        copy_response = self.client.post(f"/api/bom/specifications/{specification.id}/copy/")
        delete_response = self.client.delete(f"/api/bom/specifications/{specification.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(line_response.status_code, 403)
        self.assertEqual(copy_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        self.assertFalse(Specification.objects.filter(code="BOM-BLOCKED").exists())
        self.assertFalse(SpecificationLine.objects.filter(specification=specification).exists())

    def test_no_view_specifications_user_sees_no_specifications(self):
        specification = Specification.objects.create(
            code="BOM-NO-VIEW",
            product=self.product,
            version="v1",
        )
        self.client.force_authenticate(
            user=User.objects.create_user(username="bom-no-view", password="password")
        )

        list_response = self.client.get("/api/bom/specifications/")
        detail_response = self.client.get(f"/api/bom/specifications/{specification.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 0)
        self.assertEqual(detail_response.status_code, 404)


class SpecificationXlsxImportCommandTests(TestCase):
    def test_imports_inventory_items_and_default_quantity_specifications(self):
        tmp_root = Path(settings.BASE_DIR) / "tmp_inventory_import_test"
        tmp_root.mkdir(exist_ok=True)
        try:
            workbook_path = tmp_root / "inventory.xlsx"
            self._write_inventory_workbook(workbook_path)

            with captured_stdout():
                call_command(
                    "import_inventory_items_xlsx",
                    path=str(workbook_path),
                    spec_version="1",
                )
        finally:
            rmtree(tmp_root, ignore_errors=True)

        piece = UnitOfMeasure.objects.get(symbol="шт")
        product = Item.objects.get(sku="PRD-001")
        first_material = Item.objects.get(sku="MAT-001")
        second_material = Item.objects.get(sku="MAT-002")

        self.assertEqual(product.name, "Product one")
        self.assertEqual(product.item_type, Item.ItemType.PRODUCT)
        self.assertEqual(product.category.name, "Products")
        self.assertEqual(product.base_unit, piece)
        self.assertEqual(product.minimum_stock_quantity, Decimal("10.000"))
        self.assertEqual(product.minimum_production_quantity, Decimal("5.000"))
        self.assertTrue(product.produced_in_microelectronics)

        self.assertEqual(first_material.item_type, Item.ItemType.MATERIAL)
        self.assertEqual(first_material.minimum_stock_quantity, Decimal("100.000"))
        self.assertFalse(first_material.produced_in_microelectronics)

        specification = Specification.objects.get(product=product, version="1")
        self.assertEqual(specification.code, "BOM-PRD-001")
        self.assertEqual(specification.lines.count(), 2)
        self.assertEqual(
            list(
                specification.lines.order_by("line_no").values_list(
                    "component__sku",
                    "quantity",
                    "unit",
                    "component_type",
                )
            ),
            [
                ("MAT-001", Decimal("1.000"), piece.id, SpecificationLine.ComponentType.MATERIAL),
                ("MAT-002", Decimal("1.000"), piece.id, SpecificationLine.ComponentType.MATERIAL),
            ],
        )
        self.assertEqual(second_material.category.name, "Materials")

    def test_imports_specification_without_changing_product_component_type(self):
        piece = UnitOfMeasure.objects.create(name="Piece", symbol="шт")
        meter = UnitOfMeasure.objects.create(name="Meter", symbol="м")
        category = ItemCategory.objects.create(name="Products")
        product = Item.objects.create(
            sku="PRD-ISS-100",
            name="ИСС 1-100-О 12/24В (600х600х60мм, 100мм-Ж-8шт)",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.PRODUCT,
        )
        material = Item.objects.create(
            sku="MAT-ABS",
            name="Лист АБС 1150х1450х3мм(тисненный, черный с УФ-стабилизатором)",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.MATERIAL,
        )
        product_component = Item.objects.create(
            sku="PRD-MODULE",
            name="Светодиодный модуль СМ-100 12В",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.PRODUCT,
        )
        wrong_unit_material = Item.objects.create(
            sku="MAT-BRACKET",
            name='Кронштейн крепления под большую закладную "Плоский"',
            category=category,
            base_unit=meter,
            item_type=Item.ItemType.MATERIAL,
        )

        tmp_root = Path(settings.BASE_DIR) / "tmp_spec_import_test"
        tmp_root.mkdir(exist_ok=True)
        try:
            workbook_path = tmp_root / "spec.xlsx"
            self._write_spec_workbook(workbook_path)

            with captured_stdout():
                call_command("import_specification_xlsx", path=str(workbook_path), spec_version="2026-05-21")
        finally:
            for path in tmp_root.glob("*"):
                if path.is_file():
                    path.unlink()
            rmtree(tmp_root, ignore_errors=True)

        specification = Specification.objects.get(product=product, version="2026-05-21")
        self.assertEqual(specification.code, "BOM-PRD-ISS-100-2026-05-21")
        self.assertEqual(specification.lines.count(), 4)

        module_line = specification.lines.get(component=product_component)
        product_component.refresh_from_db()
        self.assertEqual(product_component.item_type, Item.ItemType.PRODUCT)
        self.assertEqual(module_line.component_type, SpecificationLine.ComponentType.PRODUCT)

        bracket_line = specification.lines.get(component=wrong_unit_material)
        wrong_unit_material.refresh_from_db()
        self.assertEqual(wrong_unit_material.base_unit.symbol, "шт")
        self.assertEqual(bracket_line.unit.symbol, "шт")

        self.assertTrue(
            specification.lines.filter(component__name="Светоотражающая лента").exists()
        )
        routing_step = RoutingStep.objects.get(specification=specification)
        self.assertEqual(routing_step.planned_minutes, 5)

    def test_imports_specification_without_operation_section_and_matches_verbose_product_name(self):
        piece = UnitOfMeasure.objects.create(name="Piece", symbol="шт")
        category = ItemCategory.objects.create(name="Products")
        product = Item.objects.create(
            sku="PRD-SDZ",
            name="СДЗ 4.2.1/2-П-700-С4 12/24В (900х900х35 мм, круг 700мм, II т.р., 28 светодиодов)",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.PRODUCT,
        )
        material = Item.objects.create(
            sku="MAT-LENS",
            name="Линза 100мм",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.MATERIAL,
        )

        tmp_root = Path(settings.BASE_DIR) / "tmp_spec_import_test"
        tmp_root.mkdir(exist_ok=True)
        try:
            workbook_path = tmp_root / "spec-no-ops.xlsx"
            self._write_spec_workbook(
                workbook_path,
                product_name="Светодиодный дорожный знак СДЗ 4.2.1/2-П-700-С4 12/24В (900х900х35 мм, круг 700мм, II типоразмер)",
                composition_rows=[("Линза 100мм", "шт", "2")],
                operation_rows=[],
            )

            with captured_stdout():
                call_command("import_specification_xlsx", path=str(workbook_path), spec_version="1")
        finally:
            rmtree(tmp_root, ignore_errors=True)

        specification = Specification.objects.get(product=product, version="1")
        self.assertEqual(specification.lines.get().component, material)
        self.assertEqual(RoutingStep.objects.filter(specification=specification).count(), 0)

    def test_product_matching_preserves_suffix_tokens(self):
        piece = UnitOfMeasure.objects.create(name="Piece", symbol="шт")
        category = ItemCategory.objects.create(name="Products")
        plain_product = Item.objects.create(
            sku="PRD-SM-PLAIN",
            name="Комплект СМ-200-М 12/24В",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.PRODUCT,
        )
        keyed_product = Item.objects.create(
            sku="PRD-SM-K",
            name="Комплект СМ-200-М-К 12/24В",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.PRODUCT,
        )
        material = Item.objects.create(
            sku="MAT-BRACKET",
            name="Кронштейн",
            category=category,
            base_unit=piece,
            item_type=Item.ItemType.MATERIAL,
        )

        tmp_root = Path(settings.BASE_DIR) / "tmp_spec_import_test"
        tmp_root.mkdir(exist_ok=True)
        try:
            workbook_path = tmp_root / "spec-suffix.xlsx"
            self._write_spec_workbook(
                workbook_path,
                product_name="Комплект светодиодных модулей СМ-200-М-К 12/24В",
                composition_rows=[("Кронштейн", "шт", "1")],
                operation_rows=[],
            )

            with captured_stdout():
                call_command("import_specification_xlsx", path=str(workbook_path), spec_version="1")
        finally:
            rmtree(tmp_root, ignore_errors=True)

        self.assertFalse(Specification.objects.filter(product=plain_product).exists())
        specification = Specification.objects.get(product=keyed_product, version="1")
        self.assertEqual(specification.lines.get().component, material)

    def _write_spec_workbook(
        self,
        path,
        product_name="Импульсная светодиодная стрелка ИСС 1-100-О 12/24В (600х600х60мм, 100мм-Ж-8шт)",
        composition_rows=None,
        operation_rows=None,
    ):
        if composition_rows is None:
            composition_rows = [
                ("Лист АБС 1150х1450х3мм(тисненный, черный с УФ-стабилизатором)", "шт", "0.5"),
                ("Светодиодный модуль СМ-100 12В, Сборка", "шт", "8"),
                ('Кронштейн крепления под большую закладную "Плоский"', "шт", "2"),
                ("Светоотражающая лента", "шт", "4"),
            ]
        if operation_rows is None:
            operation_rows = [("Распил профиль", "0.08", "1")]
        strings = [
            'Спецификация "ИСС 1-100-О 12/24В "',
            "Изделие:",
            product_name,
            "Состав",
            "Ед. изм.",
            "Количество",
            "Технологическая операция",
            "Норма времени",
        ]
        for row in composition_rows:
            strings.extend([row[0], row[1]])
        for row in operation_rows:
            strings.append(row[0])
        strings = list(dict.fromkeys(strings))
        string_index = {value: index for index, value in enumerate(strings)}

        def s_cell(ref, value):
            return f'<c r="{ref}" t="s"><v>{string_index[value]}</v></c>'

        def n_cell(ref, value):
            return f'<c r="{ref}"><v>{value}</v></c>'

        rows = [
            (2, [s_cell("B2", strings[0])]),
            (4, [s_cell("B4", "Изделие:"), s_cell("D4", product_name)]),
            (8, [s_cell("B8", "Состав"), s_cell("J8", "Ед. изм."), s_cell("L8", "Количество")]),
        ]
        row_number = 10
        for name, unit, quantity in composition_rows:
            rows.append(
                (
                    row_number,
                    [s_cell(f"B{row_number}", name), s_cell(f"J{row_number}", unit), n_cell(f"L{row_number}", quantity)],
                )
            )
            row_number += 1
        if operation_rows:
            row_number += 1
            rows.append(
                (
                    row_number,
                    [
                        s_cell(f"B{row_number}", "Технологическая операция"),
                        s_cell(f"J{row_number}", "Норма времени"),
                        s_cell(f"L{row_number}", "Количество"),
                    ],
                )
            )
            row_number += 1
            for name, time, quantity in operation_rows:
                rows.append(
                    (
                        row_number,
                        [s_cell(f"B{row_number}", name), n_cell(f"J{row_number}", time), n_cell(f"L{row_number}", quantity)],
                    )
                )
                row_number += 1
        sheet_rows = "".join(
            f'<row r="{row_no}">{"".join(cells)}</row>' for row_no, cells in rows
        )
        shared_strings = "".join(f"<si><t>{escape(value)}</t></si>" for value in strings)

        with ZipFile(path, "w") as archive:
            archive.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
            archive.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            archive.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Лист_1" sheetId="1" r:id="rId1"/></sheets></workbook>')
            archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>')
            archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{len(strings)}" uniqueCount="{len(strings)}">{shared_strings}</sst>')
            archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{sheet_rows}</sheetData></worksheet>')

    def _write_inventory_workbook(self, path):
        rows = [
            [
                "SKU",
                "Тип",
                "Название",
                "Категория",
                "минимальный остаток",
                "минимальная партия",
                "Производится в микроэлектронике",
            ],
            ["PRD-001", "Продукт", "Product one", "Products", "10", "5", "да"],
            ["MAT-001", "Материал", "Material one", "Materials", "100", "", ""],
            ["MAT-002", "Материал", "Material two", "Materials", "200", "", ""],
        ]
        strings = []
        for row in rows:
            for value in row:
                if value and not self._is_numeric_cell_value(value) and value not in strings:
                    strings.append(value)
        string_index = {value: index for index, value in enumerate(strings)}

        def cell_ref(row_index, column_index):
            column = chr(ord("A") + column_index)
            return f"{column}{row_index}"

        sheet_rows = []
        for row_index, row in enumerate(rows, start=1):
            cells = []
            for column_index, value in enumerate(row):
                if value == "":
                    continue
                reference = cell_ref(row_index, column_index)
                if self._is_numeric_cell_value(value):
                    cells.append(f'<c r="{reference}"><v>{value}</v></c>')
                else:
                    cells.append(f'<c r="{reference}" t="s"><v>{string_index[value]}</v></c>')
            sheet_rows.append(f'<row r="{row_index}">{"".join(cells)}</row>')

        shared_strings = "".join(f"<si><t>{escape(value)}</t></si>" for value in strings)

        with ZipFile(path, "w") as archive:
            archive.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>')
            archive.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            archive.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>')
            archive.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>')
            archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{len(strings)}" uniqueCount="{len(strings)}">{shared_strings}</sst>')
            archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{"".join(sheet_rows)}</sheetData></worksheet>')

    def _is_numeric_cell_value(self, value):
        try:
            Decimal(value)
        except Exception:
            return False
        return True
