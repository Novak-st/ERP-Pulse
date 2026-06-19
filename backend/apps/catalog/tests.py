from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.apps import apps
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.test.utils import captured_stdout
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.bom.models import Specification, SpecificationLine
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.common.models import FileAttachment
from apps.inventory.models import InventoryMovement, StockBalance
from apps.warehouses.models import Warehouse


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


class CatalogAppRegistrationTests(TestCase):
    def test_catalog_warehouse_and_inventory_apps_are_installed(self):
        self.assertTrue(apps.is_installed("apps.catalog"))
        self.assertTrue(apps.is_installed("apps.warehouses"))
        self.assertTrue(apps.is_installed("apps.inventory"))

class CatalogModelTests(TestCase):
    def test_unit_of_measure_and_category_and_item_relationships(self):
        from apps.catalog.models import Item, ItemCategory, UnitOfMeasure

        unit = UnitOfMeasure.objects.create(name="Kilogram", symbol="kg")
        category = ItemCategory.objects.create(name="Raw materials")
        item = Item.objects.create(
            sku="RM-ALU-001",
            name="Aluminum sheet",
            category=category,
            base_unit=unit,
        )

        self.assertEqual(str(unit), "kg")
        self.assertEqual(str(category), "Raw materials")
        self.assertEqual(str(item), "RM-ALU-001 - Aluminum sheet")
        self.assertEqual(item.category, category)
        self.assertEqual(item.base_unit, unit)
        self.assertEqual(item.item_type, "material")

    def test_item_has_minimum_production_quantity_default(self):
        unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        category = ItemCategory.objects.create(name="Semi-finished")
        item = Item.objects.create(
            sku="PROD-MIN-001",
            name="Produced board",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=category,
            base_unit=unit,
        )

        self.assertEqual(item.minimum_production_quantity, Decimal("0.000"))

    def test_item_has_microelectronics_flag_default(self):
        unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc-micro")
        category = ItemCategory.objects.create(name="Microelectronics")
        item = Item.objects.create(
            sku="MICRO-FLAG-001",
            name="Control board",
            item_type=Item.ItemType.PRODUCT,
            category=category,
            base_unit=unit,
        )

        self.assertFalse(item.produced_in_microelectronics)

    def test_material_item_cannot_be_produced_in_microelectronics(self):
        unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc-invalid-micro")
        category = ItemCategory.objects.create(name="Invalid micro material")
        item = Item(
            sku="MAT-MICRO-INVALID",
            name="Invalid material board",
            item_type=Item.ItemType.MATERIAL,
            produced_in_microelectronics=True,
            category=category,
            base_unit=unit,
        )

        with self.assertRaises(ValidationError) as context:
            item.save()

        self.assertIn("produced_in_microelectronics", context.exception.message_dict)


class CatalogAdminTests(TestCase):
    def test_catalog_models_are_registered_in_admin(self):
        self.assertIn(UnitOfMeasure, admin.site._registry)
        self.assertIn(ItemCategory, admin.site._registry)
        self.assertIn(Item, admin.site._registry)

    def test_item_admin_exposes_type_and_lookup_fields(self):
        item_admin = admin.site._registry[Item]

        self.assertIn("item_type", item_admin.list_display)
        self.assertIn("item_type", item_admin.list_filter)
        self.assertIn("sku", item_admin.search_fields)
        self.assertIn("produced_in_microelectronics", item_admin.list_display)
        self.assertIn("produced_in_microelectronics", item_admin.list_filter)


class InitialCsvImportCommandTests(TestCase):
    def test_imports_categories_items_warehouses_and_stock_balances(self):
        source_dir = Path(settings.BASE_DIR) / "tmp_import_fixture"
        source_dir.mkdir(exist_ok=True)
        try:
            (source_dir / "catalog_itemcategory.csv").write_text(
                "\n".join(
                    [
                        "id,created_at,updated_at,code,name,parent_id,parent_label,is_active",
                        "10,,,CAT-MAT,Materials,,,True",
                    ]
                ),
                encoding="utf-8",
            )
            (source_dir / "catalog_item.csv").write_text(
                "\n".join(
                    [
                        "id,created_at,updated_at,code,sku,name,item_type,item_type_display,category_id,category_label,base_unit_id,base_unit_label,track_stock,track_batch,track_serial,allow_negative_stock,is_active,description",
                        "20,,,MAT-001,MAT-001,Steel sheet,material,Material,10,Materials,1,kg,True,False,False,False,True,",
                    ]
                ),
                encoding="utf-8",
            )
            (source_dir / "inventory_stockbalance.csv").write_text(
                "\n".join(
                    [
                        "id,created_at,updated_at,warehouse_id,warehouse_label,item_id,item_label,quantity_on_hand,quantity_reserved,quantity_available,min_stock,reorder_point,reorder_qty",
                        "30,,,1,Main,20,Steel sheet,12.500,2.000,10.500,4.000,,",
                    ]
                ),
                encoding="utf-8",
            )

            with captured_stdout():
                call_command("import_initial_csv", source=str(source_dir))

            item = Item.objects.get(sku="MAT-001")
            warehouse = Warehouse.objects.get(code="WH-1")
            balance = StockBalance.objects.get(item=item, warehouse=warehouse)

            self.assertEqual(item.name, "Steel sheet")
            self.assertEqual(item.item_type, "material")
            self.assertEqual(item.category.name, "Materials")
            self.assertEqual(item.base_unit.symbol, "kg")
            self.assertEqual(item.minimum_stock_quantity, Decimal("4.000"))
            self.assertEqual(balance.quantity_on_hand, Decimal("12.500"))
            self.assertEqual(balance.quantity_reserved, Decimal("2.000"))
        finally:
            for path in source_dir.glob("*"):
                path.unlink()
            source_dir.rmdir()


class CatalogApiTests(APITestCase):
    def setUp(self):
        from apps.catalog.models import Item, ItemCategory, UnitOfMeasure

        self.user = User.objects.create_user(
            username="catalog-api",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        grant_module_access(
            self.user,
            ModuleAccessRule.Module.CATALOG,
            can_delete=True,
        )
        self.client.force_authenticate(user=self.user)
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.material_category = ItemCategory.objects.create(name="Materials")
        self.product_category = ItemCategory.objects.create(name="Products")
        self.material = Item.objects.create(
            sku="MAT-API-001",
            name="Steel sheet",
            category=self.material_category,
            base_unit=self.unit,
            item_type="material",
        )
        self.product = Item.objects.create(
            sku="PRD-API-001",
            name="Cabinet",
            category=self.product_category,
            base_unit=self.unit,
            item_type="product",
        )

    def test_items_can_be_filtered_by_type(self):
        response = self.client.get("/api/catalog/items/", {"item_type": "material"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["sku"], "MAT-API-001")
        self.assertEqual(response.data["results"][0]["item_type"], "material")

    def test_items_search_matches_cyrillic_names_regardless_of_case(self):
        mask = Item.objects.create(
            sku="MAT-API-MASK",
            name="Маска знака",
            category=self.material_category,
            base_unit=self.unit,
            item_type="material",
        )

        response = self.client.get(
            "/api/catalog/items/",
            {"item_type": "material", "search": "мас"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(mask.sku, {item["sku"] for item in response.data["results"]})

    def test_items_page_size_can_be_controlled_by_query_parameter(self):
        for index in range(2, 5):
            Item.objects.create(
                sku=f"MAT-API-{index:03d}",
                name=f"Material {index}",
                category=self.material_category,
                base_unit=self.unit,
                item_type="material",
            )

        response = self.client.get(
            "/api/catalog/items/",
            {"item_type": "material", "page_size": 2},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 4)
        self.assertEqual(len(response.data["results"]), 2)

    def test_can_create_product_item(self):
        response = self.client.post(
            "/api/catalog/items/",
            {
                "sku": "PRD-API-002",
                "name": "Desk",
                "category": self.product_category.id,
                "base_unit": self.unit.id,
                "item_type": "product",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["item_type"], "product")
        specification = Specification.objects.get(product_id=response.data["id"])
        self.assertEqual(specification.code, "BOM-PRD-API-002")
        self.assertEqual(specification.version, "1")
        self.assertTrue(specification.is_active)
        self.assertIsNone(specification.effective_from)
        self.assertIsNone(specification.effective_to)
        self.assertEqual(specification.lines.count(), 0)

    def test_create_material_item_does_not_create_specification(self):
        response = self.client.post(
            "/api/catalog/items/",
            {
                "sku": "MAT-API-002",
                "name": "Bracket",
                "category": self.material_category.id,
                "base_unit": self.unit.id,
                "item_type": "material",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertFalse(Specification.objects.filter(product_id=response.data["id"]).exists())

    def test_item_api_saves_minimum_stock_quantity(self):
        response = self.client.post(
            "/api/catalog/items/",
            {
                "sku": "MAT-MIN-001",
                "name": "Minimum stock material",
                "category": self.material_category.id,
                "base_unit": self.unit.id,
                "item_type": "material",
                "minimum_stock_quantity": "12.500",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["minimum_stock_quantity"], "12.500")

        item = Item.objects.get(sku="MAT-MIN-001")
        self.assertEqual(item.minimum_stock_quantity, Decimal("12.500"))

        update_response = self.client.patch(
            f"/api/catalog/items/{item.id}/",
            {"minimum_stock_quantity": "3.000"},
            format="json",
        )

        self.assertEqual(update_response.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.minimum_stock_quantity, Decimal("3.000"))

    def test_item_api_exposes_minimum_production_quantity(self):
        response = self.client.post(
            "/api/catalog/items/",
            {
                "sku": "PROD-MIN-API-001",
                "name": "Produced API board",
                "item_type": "semi_finished",
                "purchase_price": "0.000",
                "minimum_stock_quantity": "2.000",
                "minimum_production_quantity": "10.000",
                "category": self.product_category.id,
                "base_unit": self.unit.id,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["minimum_production_quantity"], "10.000")
        item = Item.objects.get(sku="PROD-MIN-API-001")
        self.assertEqual(item.minimum_production_quantity, Decimal("10.000"))

    def test_material_item_cannot_keep_microelectronics_flag(self):
        response = self.client.patch(
            f"/api/catalog/items/{self.product.id}/",
            {
                "item_type": "product",
                "produced_in_microelectronics": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.patch(
            f"/api/catalog/items/{self.product.id}/",
            {"item_type": "material"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("produced_in_microelectronics", response.data)

    def test_item_api_filters_by_microelectronics_flag(self):
        self.product.produced_in_microelectronics = True
        self.product.save(update_fields=["produced_in_microelectronics"])

        response = self.client.get(
            "/api/catalog/items/",
            {"produced_in_microelectronics": "true"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["sku"], "PRD-API-001")
        self.assertTrue(response.data["results"][0]["produced_in_microelectronics"])

    def test_item_api_saves_notes(self):
        response = self.client.patch(
            f"/api/catalog/items/{self.material.id}/",
            {"notes": "Use only for outdoor cabinets."},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["notes"], "Use only for outdoor cabinets.")
        self.material.refresh_from_db()
        self.assertEqual(self.material.notes, "Use only for outdoor cabinets.")

    def test_item_where_used_lists_parent_products(self):
        warehouse = Warehouse.objects.create(code="FG", name="Finished goods")
        StockBalance.objects.create(
            warehouse=warehouse,
            item=self.product,
            quantity_on_hand=Decimal("7.000"),
            quantity_reserved=Decimal("2.000"),
        )
        specification = Specification.objects.create(
            code="BOM-WHERE-USED",
            product=self.product,
            version="v1",
            is_active=True,
        )
        SpecificationLine.objects.create(
            specification=specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("2.500"),
            unit=self.unit,
            note="Front panel",
        )

        response = self.client.get(f"/api/catalog/items/{self.material.id}/where-used/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        row = response.data[0]
        self.assertEqual(row["specification"], specification.id)
        self.assertEqual(row["specification_code"], "BOM-WHERE-USED")
        self.assertEqual(row["product"], self.product.id)
        self.assertEqual(row["product_sku"], "PRD-API-001")
        self.assertEqual(row["product_name"], "Cabinet")
        self.assertEqual(row["product_quantity_on_hand"], "7.000")
        self.assertEqual(row["product_unit_symbol"], "pc")
        self.assertEqual(row["line_no"], 10)
        self.assertEqual(row["quantity"], "2.500")
        self.assertEqual(row["unit_symbol"], "pc")
        self.assertEqual(row["note"], "Front panel")

    def test_item_files_can_be_uploaded_listed_and_deleted(self):
        upload = SimpleUploadedFile(
            "drawing.pdf",
            b"catalog file",
            content_type="application/pdf",
        )

        upload_response = self.client.post(
            f"/api/catalog/items/{self.material.id}/files/",
            {"files": upload},
        )

        self.assertEqual(upload_response.status_code, 201)
        self.assertEqual(upload_response.data[0]["original_name"], "drawing.pdf")
        attachment = FileAttachment.objects.get(object_id=self.material.id)
        self.assertEqual(attachment.uploaded_by, self.user)

        list_response = self.client.get(f"/api/catalog/items/{self.material.id}/files/")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data[0]["id"], attachment.id)

        delete_response = self.client.delete(
            f"/api/catalog/items/{self.material.id}/files/{attachment.id}/",
        )
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(FileAttachment.objects.filter(pk=attachment.id).exists())

    def test_delete_item_removes_stock_balances_and_inventory_movements(self):
        warehouse = Warehouse.objects.create(code="MAIN", name="Main warehouse")
        StockBalance.objects.create(
            warehouse=warehouse,
            item=self.material,
            quantity_on_hand=Decimal("5.000"),
        )
        InventoryMovement.objects.create(
            warehouse=warehouse,
            item=self.material,
            movement_type=InventoryMovement.MovementType.RECEIPT,
            quantity=Decimal("5.000"),
        )

        response = self.client.delete(f"/api/catalog/items/{self.material.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Item.objects.filter(id=self.material.id).exists())
        self.assertFalse(StockBalance.objects.filter(item=self.material).exists())
        self.assertFalse(InventoryMovement.objects.filter(item=self.material).exists())

    def test_delete_product_removes_own_specifications(self):
        specification = Specification.objects.create(
            code="BOM-DELETE-PRD",
            product=self.product,
            version="v1",
            is_active=True,
        )
        SpecificationLine.objects.create(
            specification=specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )

        response = self.client.delete(f"/api/catalog/items/{self.product.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Item.objects.filter(id=self.product.id).exists())
        self.assertFalse(Specification.objects.filter(id=specification.id).exists())
        self.assertTrue(Item.objects.filter(id=self.material.id).exists())

    def test_read_only_catalog_user_can_read_but_cannot_mutate_items(self):
        user = User.objects.create_user(username="catalog-read-only", password="password")
        grant_module_access(
            user,
            ModuleAccessRule.Module.CATALOG,
            action_scope=ModuleAccessRule.Scope.NONE,
            can_delete=False,
        )
        self.client.force_authenticate(user=user)

        list_response = self.client.get("/api/catalog/items/")
        detail_response = self.client.get(f"/api/catalog/items/{self.material.id}/")
        create_response = self.client.post(
            "/api/catalog/items/",
            {
                "sku": "MAT-READ-ONLY",
                "name": "Read only blocked",
                "category": self.material_category.id,
                "base_unit": self.unit.id,
                "item_type": "material",
            },
            format="json",
        )
        update_response = self.client.patch(
            f"/api/catalog/items/{self.material.id}/",
            {"notes": "blocked"},
            format="json",
        )
        upload_response = self.client.post(
            f"/api/catalog/items/{self.material.id}/files/",
            {"files": SimpleUploadedFile("blocked.txt", b"blocked")},
        )
        delete_response = self.client.delete(f"/api/catalog/items/{self.material.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 2)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(upload_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        self.material.refresh_from_db()
        self.assertNotEqual(self.material.notes, "blocked")
        self.assertFalse(Item.objects.filter(sku="MAT-READ-ONLY").exists())

    def test_no_view_catalog_user_sees_no_items(self):
        user = User.objects.create_user(username="catalog-no-view", password="password")
        self.client.force_authenticate(user=user)

        list_response = self.client.get("/api/catalog/items/")
        detail_response = self.client.get(f"/api/catalog/items/{self.material.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 0)
        self.assertEqual(detail_response.status_code, 404)
