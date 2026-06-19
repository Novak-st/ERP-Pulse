from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib import admin
from django.db import IntegrityError
from django.test import TestCase

from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.bom.models import Specification, SpecificationLine
from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.inventory.services import adjust_stock, receive_stock, reserve_stock
from apps.production.models import ProductionOrder, ProductionOrderLine
from apps.warehouses.models import Warehouse
from rest_framework.test import APITestCase
from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup


def grant_module_access(
    user,
    module,
    view_scope=ModuleAccessRule.Scope.ALL,
    action_scope=ModuleAccessRule.Scope.ALL,
    can_delete=False,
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


class InventoryFoundationTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Components")
        self.item = Item.objects.create(
            sku="COMP-001",
            name="Component",
            category=self.category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="MAIN", name="Main warehouse")

    def test_stock_balance_is_unique_per_warehouse_and_item(self):
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=self.item,
            quantity_on_hand=Decimal("5.000"),
            quantity_reserved=Decimal("1.000"),
        )

        with self.assertRaises(IntegrityError):
            StockBalance.objects.create(
                warehouse=self.warehouse,
                item=self.item,
                quantity_on_hand=Decimal("3.000"),
                quantity_reserved=Decimal("0.000"),
            )

    def test_quantity_available_is_on_hand_minus_reserved(self):
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=self.item,
            quantity_on_hand=Decimal("12.500"),
            quantity_reserved=Decimal("4.250"),
        )

        self.assertEqual(balance.quantity_available, Decimal("8.250"))

    def test_receive_stock_creates_balance_and_receipt_movement(self):
        balance = receive_stock(
            warehouse=self.warehouse,
            item=self.item,
            quantity=Decimal("7.500"),
        )

        self.assertEqual(balance.quantity_on_hand, Decimal("7.500"))
        self.assertEqual(balance.quantity_reserved, Decimal("0.000"))

        movement = InventoryMovement.objects.get()
        self.assertEqual(movement.movement_type, InventoryMovement.MovementType.RECEIPT)
        self.assertEqual(movement.quantity, Decimal("7.500"))
        self.assertEqual(movement.quantity_before, Decimal("0.000"))
        self.assertEqual(movement.quantity_after, Decimal("7.500"))
        self.assertEqual(movement.warehouse, self.warehouse)
        self.assertEqual(movement.item, self.item)

    def test_adjust_stock_sets_actual_quantity_and_creates_adjustment_movement(self):
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=self.item,
            quantity_on_hand=Decimal("10.000"),
        )
        updated = adjust_stock(
            balance=balance,
            actual_quantity=Decimal("7.000"),
            comment="Inventory count",
        )

        self.assertEqual(updated.quantity_on_hand, Decimal("7.000"))
        movement = InventoryMovement.objects.latest("id")
        self.assertEqual(movement.movement_type, InventoryMovement.MovementType.ADJUSTMENT)
        self.assertEqual(movement.quantity, Decimal("-3.000"))
        self.assertEqual(movement.quantity_before, Decimal("10.000"))
        self.assertEqual(movement.quantity_after, Decimal("7.000"))
        self.assertEqual(movement.comment, "Inventory count")

    def test_receive_stock_rejects_non_positive_quantity(self):
        for quantity in (Decimal("0.000"), Decimal("-1.000")):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    receive_stock(
                        warehouse=self.warehouse,
                        item=self.item,
                        quantity=quantity,
                    )

        self.assertFalse(StockBalance.objects.exists())
        self.assertFalse(InventoryMovement.objects.exists())

    @patch("apps.inventory.services.StockBalance.objects.get_or_create")
    @patch("apps.inventory.services.StockBalance.objects.select_for_update")
    def test_receive_stock_locks_balance_before_updating(
        self, select_for_update, get_or_create
    ):
        balance = Mock(spec=StockBalance)
        balance.quantity_on_hand = Decimal("2.000")
        balance.quantity_reserved = Decimal("0.000")

        locked_queryset = select_for_update.return_value
        locked_queryset.get_or_create.return_value = (balance, False)
        get_or_create.return_value = (balance, False)

        receive_stock(
            warehouse=self.warehouse,
            item=self.item,
            quantity=Decimal("3.000"),
        )

        select_for_update.assert_called_once_with()
        locked_queryset.get_or_create.assert_called_once_with(
            warehouse=self.warehouse,
            item=self.item,
            defaults={
                "quantity_on_hand": Decimal("0.000"),
                "quantity_reserved": Decimal("0.000"),
            },
        )
        get_or_create.assert_not_called()
        self.assertEqual(balance.quantity_on_hand, Decimal("5.000"))
        balance.save.assert_called_once_with(
            update_fields=["quantity_on_hand", "updated_at"]
        )

    def test_reserve_stock_allows_negative_available_and_creates_movement(self):
        order = ProductionOrder.objects.create(number="MO-RES-001")
        reservation = reserve_stock(
            warehouse=self.warehouse,
            item=self.item,
            quantity=Decimal("3.000"),
            production_order=order,
        )

        balance = StockBalance.objects.get(warehouse=self.warehouse, item=self.item)

        self.assertEqual(reservation.quantity, Decimal("3.000"))
        self.assertEqual(reservation.warehouse, self.warehouse)
        self.assertEqual(reservation.item, self.item)
        self.assertEqual(balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(balance.quantity_reserved, Decimal("3.000"))
        self.assertEqual(balance.quantity_available, Decimal("-3.000"))

        movement = InventoryMovement.objects.get()
        self.assertEqual(movement.movement_type, InventoryMovement.MovementType.RESERVE)
        self.assertEqual(movement.quantity, Decimal("3.000"))
        self.assertEqual(movement.production_order, order)

    def test_reserve_stock_rejects_non_positive_quantity(self):
        for quantity in (Decimal("0.000"), Decimal("-1.000")):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    reserve_stock(
                        warehouse=self.warehouse,
                        item=self.item,
                        quantity=quantity,
                    )

        self.assertFalse(StockBalance.objects.exists())
        self.assertFalse(StockReservation.objects.exists())
        self.assertFalse(InventoryMovement.objects.exists())

    @patch("apps.inventory.services.StockBalance.objects.get_or_create")
    @patch("apps.inventory.services.StockBalance.objects.select_for_update")
    def test_reserve_stock_locks_balance_before_updating(
        self, select_for_update, get_or_create
    ):
        balance = Mock(spec=StockBalance)
        balance.quantity_on_hand = Decimal("0.000")
        balance.quantity_reserved = Decimal("1.000")

        locked_queryset = select_for_update.return_value
        locked_queryset.get_or_create.return_value = (balance, False)
        get_or_create.return_value = (balance, False)

        reservation = reserve_stock(
            warehouse=self.warehouse,
            item=self.item,
            quantity=Decimal("3.000"),
        )

        select_for_update.assert_called_once_with()
        locked_queryset.get_or_create.assert_called_once_with(
            warehouse=self.warehouse,
            item=self.item,
            defaults={
                "quantity_on_hand": Decimal("0.000"),
                "quantity_reserved": Decimal("0.000"),
            },
        )
        get_or_create.assert_not_called()
        self.assertEqual(balance.quantity_reserved, Decimal("4.000"))
        balance.save.assert_called_once_with(
            update_fields=["quantity_reserved", "updated_at"]
        )
        self.assertEqual(reservation.quantity, Decimal("3.000"))

    def test_transfer_reserved_stock_to_warehouse_moves_stock_and_reservation(self):
        from apps.inventory.services import transfer_reserved_stock_to_warehouse

        target = Warehouse.objects.create(code="ГП", name="Finished goods")
        order = ProductionOrder.objects.create(number="MO-TRANSFER-001")
        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=self.item,
            specification=None,
            warehouse=self.warehouse,
            planned_quantity=Decimal("3.000"),
        )
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=self.item,
            quantity_on_hand=Decimal("8.000"),
            quantity_reserved=Decimal("3.000"),
        )
        reservation = StockReservation.objects.create(
            warehouse=self.warehouse,
            item=self.item,
            quantity=Decimal("3.000"),
            production_order=order,
            production_order_line=line,
        )

        transfer_reserved_stock_to_warehouse(
            reservation=reservation,
            target_warehouse=target,
            comment="Move reserved material to GP",
        )

        balance.refresh_from_db()
        target_balance = StockBalance.objects.get(warehouse=target, item=self.item)
        reservation.refresh_from_db()
        self.assertEqual(balance.quantity_on_hand, Decimal("5.000"))
        self.assertEqual(balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(target_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(target_balance.quantity_reserved, Decimal("3.000"))
        self.assertEqual(reservation.warehouse, target)
        self.assertFalse(reservation.is_closed)
        self.assertEqual(
            list(
                InventoryMovement.objects.order_by("id").values_list(
                    "movement_type",
                    flat=True,
                )
            ),
            [
                InventoryMovement.MovementType.TRANSFER_OUT,
                InventoryMovement.MovementType.TRANSFER_IN,
            ],
        )


class InventoryAdminTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Admin inventory")
        self.item = Item.objects.create(
            sku="ADMIN-RESERVE-001",
            name="Admin reservation item",
            category=self.category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="ADMIN", name="Admin warehouse")

    def test_inventory_models_are_registered_in_admin(self):
        self.assertIn(StockBalance, admin.site._registry)
        self.assertIn(InventoryMovement, admin.site._registry)
        self.assertIn(StockReservation, admin.site._registry)

    def test_stock_balance_admin_exposes_quantity_fields(self):
        stock_balance_admin = admin.site._registry[StockBalance]

        self.assertIn("warehouse", stock_balance_admin.list_display)
        self.assertIn("item", stock_balance_admin.list_display)
        self.assertIn("quantity_on_hand", stock_balance_admin.list_display)
        self.assertIn("quantity_available", stock_balance_admin.list_display)

    def test_stock_reservation_admin_delete_releases_balance_quantity(self):
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=self.item,
            quantity_on_hand=Decimal("10.000"),
            quantity_reserved=Decimal("4.000"),
        )
        reservation = StockReservation.objects.create(
            warehouse=self.warehouse,
            item=self.item,
            quantity=Decimal("4.000"),
        )
        stock_reservation_admin = admin.site._registry[StockReservation]
        request = Mock()

        stock_reservation_admin.delete_model(request, reservation)

        balance.refresh_from_db()
        self.assertEqual(balance.quantity_reserved, Decimal("0.000"))
        self.assertFalse(StockReservation.objects.filter(pk=reservation.pk).exists())


class StockBalanceApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="inventory-api",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        grant_module_access(self.user, ModuleAccessRule.Module.INVENTORY)
        self.client.force_authenticate(user=self.user)
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Inventory items")
        self.warehouse = Warehouse.objects.create(code="MAIN", name="Main warehouse")

    def test_stock_balances_include_material_purchase_price(self):
        material = Item.objects.create(
            sku="MAT-PRICE-001",
            name="Priced material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            purchase_price=Decimal("12.500"),
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=material,
            quantity_on_hand=Decimal("3.000"),
        )

        response = self.client.get("/api/inventory/balances/")

        self.assertEqual(response.status_code, 200)
        row = response.data["results"][0]
        self.assertEqual(row["item_type"], Item.ItemType.MATERIAL)
        self.assertEqual(row["unit_price"], Decimal("12.500"))
        self.assertEqual(row["inventory_value"], Decimal("37.500"))

    def test_stock_balances_include_product_cost_from_bom_materials(self):
        material_a = Item.objects.create(
            sku="MAT-COST-A",
            name="Cost material A",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            purchase_price=Decimal("10.000"),
        )
        material_b = Item.objects.create(
            sku="MAT-COST-B",
            name="Cost material B",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            purchase_price=Decimal("2.500"),
        )
        product = Item.objects.create(
            sku="PRD-COST-001",
            name="Costed product",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.PRODUCT,
        )
        specification = Specification.objects.create(
            code="BOM-PRD-COST-001",
            product=product,
            version="v1",
            is_active=True,
        )
        SpecificationLine.objects.create(
            specification=specification,
            line_no=10,
            component=material_a,
            quantity=Decimal("2.000"),
        )
        SpecificationLine.objects.create(
            specification=specification,
            line_no=20,
            component=material_b,
            quantity=Decimal("4.000"),
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=product,
            quantity_on_hand=Decimal("5.000"),
        )

        response = self.client.get("/api/inventory/balances/", {"search": "costed"})

        self.assertEqual(response.status_code, 200)
        row = response.data["results"][0]
        self.assertEqual(row["item_type"], Item.ItemType.PRODUCT)
        self.assertEqual(row["unit_price"], Decimal("30.000"))
        self.assertEqual(row["inventory_value"], Decimal("150.000"))

    def test_row_receipt_action_updates_balance_and_creates_movement_with_before_after(self):
        item = Item.objects.create(
            sku="MAT-ROW-RECEIPT",
            name="Row receipt item",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=item,
            quantity_on_hand=Decimal("2.000"),
        )

        response = self.client.post(
            f"/api/inventory/balances/{balance.id}/receipt/",
            {"quantity": "5.000", "comment": "Purchase receipt"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        balance.refresh_from_db()
        self.assertEqual(balance.quantity_on_hand, Decimal("7.000"))
        movement = InventoryMovement.objects.latest("id")
        self.assertEqual(movement.movement_type, InventoryMovement.MovementType.RECEIPT)
        self.assertEqual(movement.quantity_before, Decimal("2.000"))
        self.assertEqual(movement.quantity_after, Decimal("7.000"))
        self.assertEqual(movement.comment, "Purchase receipt")
        self.assertEqual(movement.created_by_id, self.user.id)

    def test_row_adjust_action_sets_actual_quantity_and_creates_adjustment(self):
        item = Item.objects.create(
            sku="MAT-ROW-ADJUST",
            name="Row adjust item",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=item,
            quantity_on_hand=Decimal("10.000"),
        )

        response = self.client.post(
            f"/api/inventory/balances/{balance.id}/adjust/",
            {"actual_quantity": "15.000", "comment": "Inventory count"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        balance.refresh_from_db()
        self.assertEqual(balance.quantity_on_hand, Decimal("15.000"))
        movement = InventoryMovement.objects.latest("id")
        self.assertEqual(movement.movement_type, InventoryMovement.MovementType.ADJUSTMENT)
        self.assertEqual(movement.quantity, Decimal("5.000"))
        self.assertEqual(movement.quantity_before, Decimal("10.000"))
        self.assertEqual(movement.quantity_after, Decimal("15.000"))

    def test_row_movement_history_is_filtered_by_selected_balance(self):
        item_a = Item.objects.create(
            sku="MAT-HIST-A",
            name="History A",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        item_b = Item.objects.create(
            sku="MAT-HIST-B",
            name="History B",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        balance_a = StockBalance.objects.create(warehouse=self.warehouse, item=item_a)
        StockBalance.objects.create(warehouse=self.warehouse, item=item_b)
        receive_stock(warehouse=self.warehouse, item=item_a, quantity=Decimal("1.000"))
        receive_stock(warehouse=self.warehouse, item=item_b, quantity=Decimal("2.000"))

        response = self.client.get(f"/api/inventory/balances/{balance_a.id}/movements/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["item_sku"], "MAT-HIST-A")

    def test_grouped_stock_balances_return_one_row_per_item_with_warehouse_breakdown(self):
        item = Item.objects.create(
            sku="MAT-GROUP-001",
            name="Grouped material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            purchase_price=Decimal("2.500"),
        )
        secondary = Warehouse.objects.create(code="SEC", name="Secondary warehouse")
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=item,
            quantity_on_hand=Decimal("5.000"),
            quantity_reserved=Decimal("1.000"),
        )
        StockBalance.objects.create(
            warehouse=secondary,
            item=item,
            quantity_on_hand=Decimal("7.000"),
            quantity_reserved=Decimal("2.000"),
        )

        response = self.client.get("/api/inventory/balances/grouped/", {"search": "grouped"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["item"], item.id)
        self.assertEqual(row["item_sku"], "MAT-GROUP-001")
        self.assertEqual(row["item_name"], "Grouped material")
        self.assertEqual(row["category"], self.category.id)
        self.assertEqual(row["category_name"], self.category.name)
        self.assertEqual(row["base_unit"], self.unit.id)
        self.assertEqual(row["base_unit_symbol"], self.unit.symbol)
        self.assertEqual(row["purchase_price"], Decimal("2.500"))
        self.assertEqual(row["minimum_stock_quantity"], Decimal("0.000"))
        self.assertEqual(row["minimum_production_quantity"], Decimal("0.000"))
        self.assertEqual(row["quantity_on_hand"], Decimal("12.000"))
        self.assertEqual(row["quantity_reserved"], Decimal("3.000"))
        self.assertEqual(row["quantity_available"], Decimal("9.000"))
        self.assertEqual(row["unit_price"], Decimal("2.500"))
        self.assertEqual(row["inventory_value"], Decimal("30.000"))
        self.assertEqual(len(row["warehouses"]), 2)
        self.assertEqual(row["warehouses"][0]["warehouse_code"], "MAIN")
        self.assertEqual(row["warehouses"][0]["quantity_on_hand"], Decimal("5.000"))
        self.assertEqual(row["warehouses"][1]["warehouse_code"], "SEC")
        self.assertEqual(row["warehouses"][1]["quantity_on_hand"], Decimal("7.000"))

    def test_grouped_stock_balances_can_skip_price_calculation_for_summaries(self):
        material = Item.objects.create(
            sku="MAT-SKIP-PRICE",
            name="Skip price material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            purchase_price=Decimal("10.000"),
        )
        product = Item.objects.create(
            sku="PRD-SKIP-PRICE",
            name="Skip price product",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.PRODUCT,
        )
        specification = Specification.objects.create(
            code="BOM-PRD-SKIP-PRICE",
            product=product,
            version="v1",
            is_active=True,
        )
        SpecificationLine.objects.create(
            specification=specification,
            line_no=10,
            component=material,
            quantity=Decimal("2.000"),
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=product,
            quantity_on_hand=Decimal("5.000"),
        )

        with self.assertNumQueries(4):
            response = self.client.get(
                "/api/inventory/balances/grouped/",
                {"search": "Skip price product", "include_prices": "false"},
            )

        self.assertEqual(response.status_code, 200)
        row = response.data["results"][0]
        self.assertEqual(row["item"], product.id)
        self.assertEqual(row["unit_price"], Decimal("0.000"))
        self.assertEqual(row["inventory_value"], Decimal("0.000"))

    def test_grouped_stock_balances_can_filter_by_item_category(self):
        second_category = ItemCategory.objects.create(name="Other category")
        matching = Item.objects.create(
            sku="MAT-CATEGORY-MATCH",
            name="Category match",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        Item.objects.create(
            sku="MAT-CATEGORY-OTHER",
            name="Category other",
            category=second_category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )

        response = self.client.get(
            "/api/inventory/balances/grouped/",
            {"item__category": self.category.id},
        )

        self.assertEqual(response.status_code, 200)
        skus = {row["item_sku"] for row in response.data["results"]}
        self.assertIn(matching.sku, skus)
        self.assertNotIn("MAT-CATEGORY-OTHER", skus)

    def test_grouped_stock_balances_can_filter_by_microelectronics_flag(self):
        matching = Item.objects.create(
            sku="SEMI-MICRO-MATCH",
            name="Microelectronics match",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.SEMI_FINISHED,
            produced_in_microelectronics=True,
        )
        non_matching = Item.objects.create(
            sku="PRD-MICRO-OTHER",
            name="Microelectronics other",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.PRODUCT,
            produced_in_microelectronics=False,
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=matching,
            quantity_on_hand=Decimal("2.000"),
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=non_matching,
            quantity_on_hand=Decimal("3.000"),
        )

        response = self.client.get(
            "/api/inventory/balances/grouped/",
            {"produced_in_microelectronics": "true", "nonzero": "true"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["item"], matching.id)
        self.assertEqual(row["item_sku"], "SEMI-MICRO-MATCH")
        self.assertEqual(row["quantity_on_hand"], Decimal("2.000"))
        self.assertTrue(row["produced_in_microelectronics"])

    def test_grouped_stock_balances_include_catalog_items_without_stock_balance(self):
        item = Item.objects.create(
            sku="MAT-NO-BALANCE",
            name="No balance material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            minimum_stock_quantity=Decimal("5.000"),
        )

        response = self.client.get(
            "/api/inventory/balances/grouped/",
            {"search": "No balance"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        row = response.data["results"][0]
        self.assertEqual(row["item"], item.id)
        self.assertEqual(row["quantity_on_hand"], Decimal("0.000"))
        self.assertEqual(row["quantity_reserved"], Decimal("0.000"))
        self.assertEqual(row["quantity_available"], Decimal("0.000"))
        self.assertEqual(row["minimum_stock_quantity"], Decimal("5.000"))
        self.assertEqual(row["warehouses"], [])

    def test_grouped_stock_balances_search_matches_cyrillic_names_regardless_of_case(self):
        item = Item.objects.create(
            sku="MAT-CABINET",
            name="Шкаф исп.1",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=item,
            quantity_on_hand=Decimal("3.000"),
        )

        response = self.client.get(
            "/api/inventory/balances/grouped/",
            {"search": "шкаф"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["item_sku"], "MAT-CABINET")

    def test_grouped_stock_balances_filter_nonzero_and_below_minimum(self):
        zero_item = Item.objects.create(
            sku="MAT-ZERO-STOCK",
            name="Zero stock material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            minimum_stock_quantity=Decimal("0.000"),
        )
        below_minimum = Item.objects.create(
            sku="MAT-BELOW-MIN",
            name="Below minimum material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            minimum_stock_quantity=Decimal("10.000"),
        )
        enough_stock = Item.objects.create(
            sku="MAT-ENOUGH-STOCK",
            name="Enough stock material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
            minimum_stock_quantity=Decimal("3.000"),
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=below_minimum,
            quantity_on_hand=Decimal("4.000"),
        )
        StockBalance.objects.create(
            warehouse=self.warehouse,
            item=enough_stock,
            quantity_on_hand=Decimal("5.000"),
        )

        nonzero_response = self.client.get(
            "/api/inventory/balances/grouped/",
            {"item__item_type": "material", "nonzero": "true"},
        )
        self.assertEqual(nonzero_response.status_code, 200)
        nonzero_skus = {row["item_sku"] for row in nonzero_response.data["results"]}
        self.assertIn("MAT-BELOW-MIN", nonzero_skus)
        self.assertIn("MAT-ENOUGH-STOCK", nonzero_skus)
        self.assertNotIn("MAT-ZERO-STOCK", nonzero_skus)

        below_response = self.client.get(
            "/api/inventory/balances/grouped/",
            {"item__item_type": "material", "below_minimum": "true"},
        )
        self.assertEqual(below_response.status_code, 200)
        below_skus = {row["item_sku"] for row in below_response.data["results"]}
        self.assertIn("MAT-BELOW-MIN", below_skus)
        self.assertNotIn("MAT-ENOUGH-STOCK", below_skus)
        self.assertNotIn("MAT-ZERO-STOCK", below_skus)

    def test_item_movement_history_includes_all_warehouses_and_can_filter_by_warehouse(self):
        item = Item.objects.create(
            sku="MAT-ITEM-HIST",
            name="Item history material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        secondary = Warehouse.objects.create(code="SEC", name="Secondary warehouse")
        receive_stock(warehouse=self.warehouse, item=item, quantity=Decimal("1.000"))
        receive_stock(warehouse=secondary, item=item, quantity=Decimal("2.000"))

        response = self.client.get("/api/inventory/balances/item-movements/", {"item": item.id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertEqual(
            {row["warehouse_code"] for row in response.data["results"]},
            {"MAIN", "SEC"},
        )

        filtered = self.client.get(
            "/api/inventory/balances/item-movements/",
            {"item": item.id, "warehouse": secondary.id},
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(len(filtered.data["results"]), 1)
        self.assertEqual(filtered.data["results"][0]["warehouse_code"], "SEC")

    def test_movements_and_reservations_include_production_order_number(self):
        item = Item.objects.create(
            sku="MAT-BASIS",
            name="Basis material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        order = ProductionOrder.objects.create(number="MO-BASIS-001")
        InventoryMovement.objects.create(
            warehouse=self.warehouse,
            item=item,
            movement_type=InventoryMovement.MovementType.PRODUCTION_ISSUE,
            quantity=Decimal("2.000"),
            production_order=order,
        )
        StockReservation.objects.create(
            warehouse=self.warehouse,
            item=item,
            quantity=Decimal("3.000"),
            production_order=order,
        )

        movements_response = self.client.get("/api/inventory/movements/")
        reservations_response = self.client.get("/api/inventory/reservations/")

        self.assertEqual(movements_response.status_code, 200)
        self.assertEqual(reservations_response.status_code, 200)
        self.assertEqual(
            movements_response.data["results"][0]["production_order_number"],
            "MO-BASIS-001",
        )
        self.assertEqual(
            reservations_response.data["results"][0]["production_order_number"],
            "MO-BASIS-001",
        )

    def test_movements_can_be_filtered_by_production_order(self):
        item = Item.objects.create(
            sku="MAT-ORDER-HIST",
            name="Order history material",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        order = ProductionOrder.objects.create(number="MO-HIST-001")
        other_order = ProductionOrder.objects.create(number="MO-HIST-002")
        InventoryMovement.objects.create(
            warehouse=self.warehouse,
            item=item,
            movement_type=InventoryMovement.MovementType.RESERVE,
            quantity=Decimal("1.000"),
            production_order=order,
        )
        InventoryMovement.objects.create(
            warehouse=self.warehouse,
            item=item,
            movement_type=InventoryMovement.MovementType.RESERVE,
            quantity=Decimal("2.000"),
            production_order=other_order,
        )

        response = self.client.get("/api/inventory/movements/", {"production_order": order.id})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["production_order_number"], "MO-HIST-001")

    def test_read_only_inventory_user_can_read_but_cannot_adjust_or_receive_stock(self):
        item = Item.objects.create(
            sku="MAT-READ-ONLY-STOCK",
            name="Read only stock",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=item,
            quantity_on_hand=Decimal("4.000"),
        )
        user = User.objects.create_user(username="inventory-read-only", password="password")
        grant_module_access(
            user,
            ModuleAccessRule.Module.INVENTORY,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=user)

        list_response = self.client.get("/api/inventory/balances/")
        detail_response = self.client.get(f"/api/inventory/balances/{balance.id}/")
        receipt_response = self.client.post(
            f"/api/inventory/balances/{balance.id}/receipt/",
            {"quantity": "2.000", "comment": "blocked"},
            format="json",
        )
        adjust_response = self.client.post(
            f"/api/inventory/balances/{balance.id}/adjust/",
            {"actual_quantity": "1.000", "comment": "blocked"},
            format="json",
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(receipt_response.status_code, 403)
        self.assertEqual(adjust_response.status_code, 403)
        balance.refresh_from_db()
        self.assertEqual(balance.quantity_on_hand, Decimal("4.000"))

    def test_no_view_inventory_user_sees_no_stock_data(self):
        item = Item.objects.create(
            sku="MAT-NO-VIEW-STOCK",
            name="No view stock",
            category=self.category,
            base_unit=self.unit,
            item_type=Item.ItemType.MATERIAL,
        )
        balance = StockBalance.objects.create(
            warehouse=self.warehouse,
            item=item,
            quantity_on_hand=Decimal("4.000"),
        )
        receive_stock(warehouse=self.warehouse, item=item, quantity=Decimal("1.000"))
        self.client.force_authenticate(
            user=User.objects.create_user(username="inventory-no-view", password="password")
        )

        balances_response = self.client.get("/api/inventory/balances/")
        detail_response = self.client.get(f"/api/inventory/balances/{balance.id}/")
        grouped_response = self.client.get("/api/inventory/balances/grouped/")
        movements_response = self.client.get("/api/inventory/movements/")

        self.assertEqual(balances_response.status_code, 200)
        self.assertEqual(balances_response.data["count"], 0)
        self.assertEqual(detail_response.status_code, 404)
        self.assertEqual(grouped_response.status_code, 200)
        self.assertEqual(grouped_response.data["count"], 0)
        self.assertEqual(movements_response.status_code, 200)
        self.assertEqual(movements_response.data["count"], 0)
