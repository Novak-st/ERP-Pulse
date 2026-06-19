from decimal import Decimal
from unittest.mock import patch

from django.apps import apps as django_apps
from django.contrib import admin
from django.contrib.admin.utils import get_deleted_objects
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.bom.models import Specification
from apps.common.models import FileAttachment
from apps.inventory.models import InventoryMovement, StockBalance, StockReservation
from apps.inventory.services import receive_stock
from apps.operations.models import Operation, RoutingStep
from apps.production.services import (
    analyze_order_availability,
    availability_status_from_report,
    cancel_order_line_reserve,
    complete_order_line_status,
    create_stock_production_from_shortage,
    create_tasks_for_order_line,
    create_tasks_for_order,
    preview_order_line_cancel_reserve_transition,
    preview_order_line_ready_transition,
    preview_order_line_reserve_transition,
    preview_order_line_reverse_ready_transition,
    preview_order_status_transition,
    reverse_order_line_ready,
    reserve_order_line,
    reserve_materials_for_order,
    ship_order_line,
    suggest_sub_production_quantity,
    update_order_status,
)
from apps.production.microelectronics import (
    calculate_microelectronics_balances,
    microelectronics_defect_report_rows,
    receive_microelectronics_ready_quantity,
    record_microelectronics_final_scrap,
    start_microelectronics_batch,
    transfer_microelectronics_wip,
)
from apps.production.models import (
    MicroelectronicsTag,
    MicroelectronicsWipMovement,
    ProductionOrder,
    ProductionOrderLine,
)
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.tasks.models import ProductionTask
from apps.warehouses.models import Warehouse


class ProductionModelTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Products")
        self.material_category = ItemCategory.objects.create(name="Materials")
        self.product = Item.objects.create(
            sku="FG-001",
            name="Finished product",
            item_type=Item.ItemType.PRODUCT,
            category=self.category,
            base_unit=self.unit,
        )
        self.material = Item.objects.create(
            sku="MAT-001",
            name="Steel sheet",
            category=self.material_category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="FG", name="Finished goods")
        self.main_warehouse = Warehouse.objects.create(code="MAIN", name="Main warehouse")
        self.dispatcher = User.objects.create_user(
            username="dispatcher-prod",
            password="password",
            role=User.ROLE_DISPATCHER,
        )

    def _get_model(self, app_label, model_name):
        model = django_apps.get_model(app_label, model_name, require_ready=False)
        self.assertIsNotNone(model, f"{app_label}.{model_name} must be registered")
        return model

    def test_production_order_defaults_to_new_status(self):
        order_model = self._get_model("production", "ProductionOrder")

        order = order_model.objects.create(number="MO-001")

        self.assertEqual(order.status, order_model.Status.NEW)
        self.assertEqual(order.production_type, order_model.ProductionType.TO_ORDER)
        self.assertEqual(order.production_area, order_model.ProductionArea.GENERAL)
        self.assertEqual(order.pcb_revision, "")
        self.assertEqual(order.firmware_version, "")
        self.assertEqual(order.defect_notes, "")
        self.assertIsNone(order.actual_shipped_at)
        self.assertEqual(
            {choice for choice, _ in order_model.Status.choices},
            {
                "new",
                "in_work",
                "ready",
                "partially_shipped",
                "shipped",
            },
        )

    def test_production_order_line_defaults_to_draft_and_is_unique_per_order_line_number(
        self,
    ):
        specification_model = self._get_model("bom", "Specification")
        order_model = self._get_model("production", "ProductionOrder")
        line_model = self._get_model("production", "ProductionOrderLine")
        specification = specification_model.objects.create(
            code="BOM-FG-001-V1",
            product=self.product,
            version="v1",
        )
        order = order_model.objects.create(number="MO-001")

        line = line_model.objects.create(
            order=order,
            line_no=10,
            item=self.product,
            specification=specification,
            warehouse=self.warehouse,
            planned_quantity=Decimal("5.000"),
        )

        self.assertEqual(line.status, line_model.Status.NEW)
        self.assertEqual(line.produced_quantity, Decimal("0"))

        with self.assertRaises(IntegrityError):
            line_model.objects.create(
                order=order,
                line_no=10,
                item=self.product,
                specification=specification,
                warehouse=self.warehouse,
                planned_quantity=Decimal("2.000"),
            )

    def test_material_order_line_allows_empty_specification(self):
        order = ProductionOrder.objects.create(number="MO-MAT-LINE")

        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=self.material,
            specification=None,
            warehouse=self.main_warehouse,
            planned_quantity=Decimal("4.000"),
        )

        self.assertIsNone(line.specification)
        self.assertEqual(line.item.item_type, Item.ItemType.MATERIAL)

    def test_production_order_can_trace_source_shortage(self):
        specification = Specification.objects.create(
            code="BOM-SRC-PARENT-V1",
            product=self.product,
            version="v1",
        )
        parent = ProductionOrder.objects.create(number="MO-SRC-PARENT")
        parent_line = ProductionOrderLine.objects.create(
            order=parent,
            line_no=10,
            item=self.product,
            specification=specification,
            warehouse=self.warehouse,
            planned_quantity=Decimal("2.000"),
        )
        child = ProductionOrder.objects.create(
            number="MO-SRC-CHILD",
            production_type=ProductionOrder.ProductionType.TO_STOCK,
            source_order=parent,
            source_order_line=parent_line,
            source_component=self.product,
            source_shortage_quantity=Decimal("7.000"),
        )

        self.assertEqual(child.source_order, parent)
        self.assertEqual(child.source_order_line, parent_line)
        self.assertEqual(child.source_component, self.product)
        self.assertEqual(child.source_shortage_quantity, Decimal("7.000"))


class ProductionAdminTests(TestCase):
    def test_production_models_are_registered_in_admin(self):
        self.assertIn(ProductionOrder, admin.site._registry)
        self.assertIn(ProductionOrderLine, admin.site._registry)
        self.assertIn(MicroelectronicsWipMovement, admin.site._registry)

    def test_production_order_admin_embeds_order_lines(self):
        production_order_admin = admin.site._registry[ProductionOrder]

        inline_models = {inline.model for inline in production_order_admin.inlines}
        self.assertIn(ProductionOrderLine, inline_models)
        self.assertIn("status", production_order_admin.list_filter)

    def test_microelectronics_wip_admin_is_audit_only(self):
        request = RequestFactory().get("/admin/production/microelectronicswipmovement/")
        request.user = User.objects.create_superuser(
            username="admin-audit",
            password="password",
        )
        wip_admin = admin.site._registry[MicroelectronicsWipMovement]

        self.assertFalse(wip_admin.has_add_permission(request))
        self.assertFalse(wip_admin.has_change_permission(request))
        self.assertFalse(wip_admin.has_delete_permission(request))

    def test_admin_can_delete_production_order_with_microelectronics_wip_movements(self):
        request = RequestFactory().post("/admin/production/productionorder/1/delete/")
        request.user = User.objects.create_superuser(
            username="admin-delete-order",
            password="password",
        )
        unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        category = ItemCategory.objects.create(name="Products")
        item = Item.objects.create(
            sku="ADMIN-ME-001",
            name="Admin microelectronics board",
            item_type=Item.ItemType.PRODUCT,
            category=category,
            base_unit=unit,
        )
        warehouse = Warehouse.objects.create(code="ADMIN-ME", name="Admin microelectronics")
        order = ProductionOrder.objects.create(
            number="ADMIN-ME-ORDER",
            author=request.user,
            production_type=ProductionOrder.ProductionType.TO_STOCK,
            production_area=ProductionOrder.ProductionArea.MICROELECTRONICS,
        )
        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=item,
            warehouse=warehouse,
            planned_quantity=Decimal("1.000"),
        )
        MicroelectronicsWipMovement.objects.create(
            order=order,
            order_line=line,
            source_stage=MicroelectronicsWipMovement.Stage.PLAN,
            target_stage=MicroelectronicsWipMovement.Stage.SMT,
            quantity=Decimal("1.000"),
            actor=request.user,
        )

        _deleted_objects, _model_count, perms_needed, protected = get_deleted_objects(
            [order],
            request,
            admin.site,
        )

        self.assertEqual(perms_needed, set())
        self.assertEqual(protected, [])


class ProductionServiceTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.product_category = ItemCategory.objects.create(name="Products")
        self.material_category = ItemCategory.objects.create(name="Materials")
        self.product = Item.objects.create(
            sku="FG-100",
            name="Assembled cabinet",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
        )
        self.material = Item.objects.create(
            sku="MAT-100",
            name="Metal panel",
            category=self.material_category,
            base_unit=self.unit,
        )
        self.main_warehouse = Warehouse.objects.create(code="MAIN", name="Main warehouse")
        self.production_warehouse = Warehouse.objects.create(
            code="PROD",
            name="Production warehouse",
        )
        self.gp_warehouse = Warehouse.objects.create(code="ГП", name="Finished goods")
        self.author = User.objects.create_user(
            username="dispatcher-service",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        self.specification = django_apps.get_model("bom", "Specification").objects.create(
            code="BOM-FG-100-V1",
            product=self.product,
            version="v1",
        )
        django_apps.get_model("bom", "SpecificationLine").objects.create(
            specification=self.specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        self.operation = Operation.objects.create(code="ASSY", name="Assembly")
        self.routing_step = RoutingStep.objects.create(
            specification=self.specification,
            step_no=10,
            operation=self.operation,
        )
        self.order = django_apps.get_model("production", "ProductionOrder").objects.create(
            number="MO-100",
            author=self.author,
        )
        self.order_line = django_apps.get_model(
            "production", "ProductionOrderLine"
        ).objects.create(
            order=self.order,
            line_no=10,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("3.000"),
        )

    def test_analyze_order_availability_reports_required_materials(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )

        report = analyze_order_availability(order=self.order)

        self.assertEqual(report["missing_specifications"], [])
        self.assertEqual(report["missing_routing"], [])
        self.assertEqual(len(report["lines"]), 1)
        requirement = report["lines"][0]["required"][0]
        self.assertEqual(requirement["needed_quantity"], Decimal("6.000"))
        self.assertEqual(requirement["available_quantity"], Decimal("4.000"))
        self.assertEqual(requirement["shortage_quantity"], Decimal("2.000"))

    def test_analyze_order_availability_handles_material_line_without_specification(self):
        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.material,
            specification=None,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("4.000"),
        )
        receive_stock(
            warehouse=osn_warehouse,
            item=self.material,
            quantity=Decimal("3.000"),
        )

        report = analyze_order_availability(order=self.order)

        material_report = next(
            line for line in report["lines"] if line["line_id"] == material_line.id
        )
        self.assertEqual(report["missing_specifications"], [])
        self.assertEqual(len(material_report["required"]), 1)
        material_requirement = material_report["required"][0]
        self.assertEqual(material_requirement["item_id"], self.material.id)
        self.assertEqual(material_requirement["supply_warehouse_id"], osn_warehouse.id)
        self.assertEqual(material_requirement["needed_quantity"], Decimal("4.000"))
        self.assertEqual(material_requirement["available_quantity"], Decimal("3.000"))
        self.assertEqual(material_requirement["shortage_quantity"], Decimal("1.000"))
        self.assertEqual(material_report["finished_good_available_quantity"], Decimal("0"))
        self.assertEqual(material_report["finished_good_shortage_quantity"], Decimal("4.000"))

    def test_mixed_order_reserves_components_and_material_line(self):
        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.material,
            specification=None,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("4.000"),
        )

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        component_reservation = StockReservation.objects.get(
            production_order_line=self.order_line,
            item=self.material,
            reservation_type=StockReservation.ReservationType.MATERIAL,
        )
        material_reservation = StockReservation.objects.get(
            production_order_line=material_line,
            item=self.material,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        self.assertEqual(component_reservation.quantity, Decimal("6.000"))
        self.assertEqual(material_reservation.quantity, Decimal("4.000"))
        self.assertEqual(material_reservation.warehouse, osn_warehouse)

    def test_mixed_order_ready_produces_product_and_moves_material_to_gp(self):
        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.material,
            specification=None,
            warehouse=self.main_warehouse,
            planned_quantity=Decimal("4.000"),
        )
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("20.000"),
        )

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        self.order_line.refresh_from_db()
        material_line.refresh_from_db()
        gp_product = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.product)
        gp_material = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.material)
        self.assertEqual(self.order_line.produced_quantity, Decimal("3.000"))
        self.assertEqual(material_line.produced_quantity, Decimal("4.000"))
        self.assertEqual(gp_product.quantity_reserved, Decimal("3.000"))
        self.assertEqual(gp_material.quantity_reserved, Decimal("4.000"))
        self.assertTrue(
            InventoryMovement.objects.filter(
                movement_type=InventoryMovement.MovementType.TRANSFER_IN,
                production_order_line=material_line,
            ).exists()
        )

    def test_task_generation_skips_material_lines(self):
        ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.material,
            specification=None,
            warehouse=self.main_warehouse,
            planned_quantity=Decimal("4.000"),
        )

        tasks = create_tasks_for_order(order=self.order)

        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].order_line, self.order_line)

    def test_analyze_order_availability_counts_order_material_reserve_as_done(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        report = analyze_order_availability(order=self.order)

        requirement = report["lines"][0]["required"][0]
        self.assertEqual(requirement["needed_quantity"], Decimal("6.000"))
        self.assertEqual(requirement["on_hand_quantity"], Decimal("0.000"))
        self.assertEqual(requirement["available_quantity"], Decimal("-6.000"))
        self.assertEqual(requirement["reserved_for_order_quantity"], Decimal("6.000"))
        self.assertEqual(requirement["remaining_shortage_quantity"], Decimal("0.000"))
        self.assertEqual(requirement["shortage_quantity"], Decimal("0.000"))
        self.assertEqual(requirement["supply_status"], "reserved")

    def test_analyze_order_availability_exposes_physical_stock_when_available_is_negative(self):
        other_order = ProductionOrder.objects.create(number="MO-OTHER-RESERVE")
        other_line = ProductionOrderLine.objects.create(
            order=other_order,
            line_no=10,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("150.000"),
        )
        StockBalance.objects.create(
            warehouse=self.production_warehouse,
            item=self.material,
            quantity_on_hand=Decimal("15.000"),
            quantity_reserved=Decimal("165.000"),
        )
        StockReservation.objects.create(
            warehouse=self.production_warehouse,
            item=self.material,
            quantity=Decimal("150.000"),
            production_order=other_order,
            production_order_line=other_line,
            reservation_type=StockReservation.ReservationType.MATERIAL,
        )
        StockReservation.objects.create(
            warehouse=self.production_warehouse,
            item=self.material,
            quantity=Decimal("15.000"),
            production_order=self.order,
            production_order_line=self.order_line,
            reservation_type=StockReservation.ReservationType.MATERIAL,
        )

        report = analyze_order_availability(order=self.order)

        requirement = report["lines"][0]["required"][0]
        self.assertEqual(requirement["needed_quantity"], Decimal("6.000"))
        self.assertEqual(requirement["on_hand_quantity"], Decimal("15.000"))
        self.assertEqual(requirement["available_quantity"], Decimal("-150.000"))
        self.assertEqual(requirement["reserved_for_order_quantity"], Decimal("15.000"))

    def test_manufacturable_soft_reserve_keeps_physical_production_shortage(self):
        component = Item.objects.create(
            sku="SUB-SOFT-001",
            name="Soft reserved sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
            minimum_production_quantity=Decimal("10.000"),
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-SOFT-001-V1",
            product=component,
            version="v1",
            is_active=True,
        )
        self.specification.lines.create(
            line_no=20,
            component=component,
            quantity=Decimal("1.000"),
            component_type="semi_finished",
        )

        reserve_order_line(order_line=self.order_line)

        report = analyze_order_availability(order=self.order)
        requirement = next(
            row
            for row in report["lines"][0]["required"]
            if row["item_id"] == component.id
        )

        self.assertEqual(requirement["remaining_shortage_quantity"], Decimal("0.000"))
        self.assertEqual(requirement["production_shortage_quantity"], Decimal("3.000"))
        self.assertEqual(requirement["suggested_production_quantity"], Decimal("12.000"))
        self.assertEqual(component_specification.product, component)

    def test_manufacturable_physical_shortage_respects_real_free_stock(self):
        component = Item.objects.create(
            sku="SUB-SOFT-002",
            name="Partially stocked sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
        )
        Specification.objects.create(
            code="BOM-SUB-SOFT-002-V1",
            product=component,
            version="v1",
            is_active=True,
        )
        self.specification.lines.create(
            line_no=20,
            component=component,
            quantity=Decimal("1.000"),
            component_type="semi_finished",
        )
        receive_stock(
            warehouse=self.gp_warehouse,
            item=component,
            quantity=Decimal("1.000"),
        )

        reserve_order_line(order_line=self.order_line)

        report = analyze_order_availability(order=self.order)
        requirement = next(
            row
            for row in report["lines"][0]["required"]
            if row["item_id"] == component.id
        )

        self.assertEqual(requirement["remaining_shortage_quantity"], Decimal("0.000"))
        self.assertEqual(requirement["production_shortage_quantity"], Decimal("2.000"))
        self.assertEqual(requirement["suggested_production_quantity"], Decimal("2.400"))

    def test_availability_status_reports_shortage_when_reserved_stock_is_negative(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        report = analyze_order_availability(order=self.order)

        requirement = report["lines"][0]["required"][0]
        self.assertLess(requirement["available_quantity"], Decimal("0.000"))
        self.assertEqual(requirement["reserved_for_order_quantity"], Decimal("6.000"))
        self.assertEqual(requirement["shortage_quantity"], Decimal("0.000"))
        self.assertEqual(
            availability_status_from_report(report),
            ProductionOrder.AvailabilityStatus.SHORTAGE,
        )

    def test_analyze_order_availability_uses_supply_warehouse_by_component_type(self):
        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        gp_warehouse = self.gp_warehouse
        component_product = Item.objects.create(
            sku="SUB-100",
            name="Produced component",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-100-V1",
            product=component_product,
            version="v1",
            is_active=True,
        )
        self.specification.lines.create(
            line_no=20,
            component=component_product,
            quantity=Decimal("1.000"),
            component_type="product",
        )
        receive_stock(
            warehouse=osn_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )
        receive_stock(
            warehouse=gp_warehouse,
            item=component_product,
            quantity=Decimal("1.000"),
        )

        report = analyze_order_availability(order=self.order)

        material_requirement = next(
            row for row in report["lines"][0]["required"] if row["item_id"] == self.material.id
        )
        product_requirement = next(
            row for row in report["lines"][0]["required"] if row["item_id"] == component_product.id
        )
        self.assertEqual(material_requirement["supply_warehouse_code"], osn_warehouse.code)
        self.assertIsNotNone(material_requirement["supply_balance_id"])
        self.assertEqual(material_requirement["available_quantity"], Decimal("4.000"))
        self.assertFalse(material_requirement["is_manufacturable"])
        self.assertIsNone(material_requirement["active_specification_id"])
        self.assertEqual(product_requirement["supply_warehouse_code"], gp_warehouse.code)
        self.assertEqual(product_requirement["available_quantity"], Decimal("1.000"))
        self.assertTrue(product_requirement["is_manufacturable"])
        self.assertEqual(product_requirement["active_specification_id"], component_specification.id)
        self.assertEqual(product_requirement["suggested_production_quantity"], Decimal("2.400"))

    def test_suggest_sub_production_quantity_uses_minimum_plus_twenty_percent(self):
        self.product.minimum_production_quantity = Decimal("10.000")
        self.product.save(update_fields=["minimum_production_quantity"])

        self.assertEqual(
            suggest_sub_production_quantity(
                item=self.product,
                shortage_quantity=Decimal("7.000"),
            ),
            Decimal("12.000"),
        )
        self.assertEqual(
            suggest_sub_production_quantity(
                item=self.product,
                shortage_quantity=Decimal("15.000"),
            ),
            Decimal("18.000"),
        )

    def test_suggest_sub_production_quantity_without_minimum_uses_shortage_plus_twenty_percent(self):
        self.assertEqual(
            suggest_sub_production_quantity(
                item=self.product,
                shortage_quantity=Decimal("4.000"),
            ),
            Decimal("4.800"),
        )

    def test_create_stock_production_from_shortage_sets_source_fields_and_line(self):
        component = Item.objects.create(
            sku="SUB-SERVICE-100",
            name="Service sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
            minimum_production_quantity=Decimal("10.000"),
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-SERVICE-100-V1",
            product=component,
            version="v1",
            is_active=True,
        )
        RoutingStep.objects.create(
            specification=component_specification,
            step_no=10,
            operation=self.operation,
        )
        self.specification.lines.create(
            line_no=20,
            component=component,
            quantity=Decimal("1.000"),
            component_type="semi_finished",
        )

        child_order = create_stock_production_from_shortage(
            source_order=self.order,
            source_order_line=self.order_line,
            component=component,
            specification=component_specification,
            warehouse=self.production_warehouse,
            shortage_quantity=Decimal("3.000"),
            planned_quantity=Decimal("12.000"),
            author=self.author,
            notes="For parent shortage",
        )

        self.assertEqual(child_order.production_type, ProductionOrder.ProductionType.TO_STOCK)
        self.assertEqual(child_order.number, "ПП-MO-100-01")
        self.assertEqual(child_order.source_order, self.order)
        self.assertEqual(child_order.source_order_line, self.order_line)
        self.assertEqual(child_order.source_component, component)
        self.assertEqual(child_order.source_shortage_quantity, Decimal("3.000"))
        self.assertEqual(child_order.lines.count(), 1)
        line = child_order.lines.get()
        self.assertEqual(line.item, component)
        self.assertEqual(line.specification, component_specification)
        self.assertEqual(line.planned_quantity, Decimal("12.000"))

    def test_create_stock_production_from_microelectronics_component_sets_area(self):
        component, component_specification = self._create_bom_component_for_service(
            produced_in_microelectronics=True,
        )

        child_order = create_stock_production_from_shortage(
            source_order=self.order,
            source_order_line=self.order_line,
            component=component,
            specification=component_specification,
            warehouse=self.production_warehouse,
            shortage_quantity=Decimal("3.000"),
            planned_quantity=Decimal("12.000"),
            author=self.author,
        )

        self.assertEqual(child_order.production_type, ProductionOrder.ProductionType.TO_STOCK)
        self.assertEqual(
            child_order.production_area,
            ProductionOrder.ProductionArea.MICROELECTRONICS,
        )

    def test_create_stock_production_from_shortage_uses_next_sub_production_number_for_source_order(self):
        ProductionOrder.objects.create(number="ПП-MO-100-07")
        ProductionOrder.objects.create(number="ПП-MO-100-DRAFT")
        ProductionOrder.objects.create(number="ПП-OTHER-99")
        component, component_specification = self._create_bom_component_for_service()

        child_order = create_stock_production_from_shortage(
            source_order=self.order,
            source_order_line=self.order_line,
            component=component,
            specification=component_specification,
            warehouse=self.production_warehouse,
            shortage_quantity=Decimal("3.000"),
            planned_quantity=Decimal("12.000"),
            author=self.author,
        )

        self.assertEqual(child_order.number, "ПП-MO-100-08")

        self.assertEqual(child_order.production_area, ProductionOrder.ProductionArea.GENERAL)

    def test_create_stock_production_from_shortage_rejects_when_stock_covers_requirement(self):
        component, component_specification = self._create_bom_component_for_service()
        receive_stock(
            warehouse=self.production_warehouse,
            item=component,
            quantity=Decimal("3.000"),
        )

        with self.assertRaisesMessage(
            ValueError,
            "Component has no remaining physical shortage for the source line.",
        ):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=self.order_line,
                component=component,
                specification=component_specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("1.000"),
                planned_quantity=Decimal("1.000"),
                author=self.author,
            )

    def test_create_stock_production_from_shortage_rejects_above_remaining_shortage(self):
        component, component_specification = self._create_bom_component_for_service()

        with self.assertRaisesMessage(
            ValueError,
            "Shortage quantity cannot exceed the current physical shortage.",
        ):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=self.order_line,
                component=component,
                specification=component_specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("4.000"),
                planned_quantity=Decimal("4.000"),
                author=self.author,
            )

    def test_create_stock_production_from_shortage_rejects_line_from_different_order(self):
        component, component_specification = self._create_bom_component_for_service()
        other_order = ProductionOrder.objects.create(number="MO-OTHER", author=self.author)
        other_line = ProductionOrderLine.objects.create(
            order=other_order,
            line_no=10,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("3.000"),
        )

        with self.assertRaisesMessage(ValueError, "Source line must belong to the source order."):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=other_line,
                component=component,
                specification=component_specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("7.000"),
                planned_quantity=Decimal("12.000"),
                author=self.author,
            )

    def test_create_stock_production_from_shortage_rejects_material_component(self):
        with self.assertRaisesMessage(ValueError, "Only manufacturable items can start stock production."):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=self.order_line,
                component=self.material,
                specification=self.specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("7.000"),
                planned_quantity=Decimal("12.000"),
                author=self.author,
            )

    def test_create_stock_production_from_shortage_rejects_mismatched_specification_product(self):
        component, _ = self._create_bom_component_for_service()

        with self.assertRaisesMessage(ValueError, "Specification product must match the component."):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=self.order_line,
                component=component,
                specification=self.specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("7.000"),
                planned_quantity=Decimal("12.000"),
                author=self.author,
            )

    def test_create_stock_production_from_shortage_rejects_component_outside_source_bom(self):
        component = Item.objects.create(
            sku="SUB-SERVICE-OUTSIDE",
            name="Outside service sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-SERVICE-OUTSIDE-V1",
            product=component,
            version="v1",
            is_active=True,
        )

        with self.assertRaisesMessage(ValueError, "Component must appear in the source line BOM."):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=self.order_line,
                component=component,
                specification=component_specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("7.000"),
                planned_quantity=Decimal("12.000"),
                author=self.author,
            )

    def test_create_stock_production_from_shortage_rejects_non_positive_quantities(self):
        component, component_specification = self._create_bom_component_for_service()

        with self.assertRaisesMessage(ValueError, "Shortage quantity must be positive."):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=self.order_line,
                component=component,
                specification=component_specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("0.000"),
                planned_quantity=Decimal("12.000"),
                author=self.author,
            )

        with self.assertRaisesMessage(ValueError, "Planned quantity must be positive."):
            create_stock_production_from_shortage(
                source_order=self.order,
                source_order_line=self.order_line,
                component=component,
                specification=component_specification,
                warehouse=self.production_warehouse,
                shortage_quantity=Decimal("3.000"),
                planned_quantity=Decimal("0.000"),
                author=self.author,
            )

    def _create_bom_component_for_service(self, *, produced_in_microelectronics=False):
        component = Item.objects.create(
            sku="SUB-SERVICE-VALID",
            name="Service valid sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
            produced_in_microelectronics=produced_in_microelectronics,
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-SERVICE-VALID-V1",
            product=component,
            version="v1",
            is_active=True,
        )
        self.specification.lines.create(
            line_no=20,
            component=component,
            quantity=Decimal("1.000"),
            component_type="semi_finished",
        )
        return component, component_specification

    def test_analyze_order_availability_reports_finished_goods_stock(self):
        receive_stock(
            warehouse=self.gp_warehouse,
            item=self.product,
            quantity=Decimal("1.000"),
        )

        report = analyze_order_availability(order=self.order)

        line_report = report["lines"][0]
        self.assertEqual(line_report["planned_quantity"], Decimal("3.000"))
        self.assertEqual(line_report["finished_good_on_hand_quantity"], Decimal("1.000"))
        self.assertEqual(line_report["finished_good_reserved_quantity"], Decimal("0"))
        self.assertEqual(line_report["finished_good_available_quantity"], Decimal("1.000"))
        self.assertEqual(line_report["finished_good_shortage_quantity"], Decimal("2.000"))

    def test_analyze_order_availability_reports_reserved_finished_goods_on_hand(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        report = analyze_order_availability(order=self.order)

        line_report = report["lines"][0]
        self.assertEqual(line_report["finished_good_on_hand_quantity"], Decimal("3.000"))
        self.assertEqual(line_report["finished_good_reserved_quantity"], Decimal("3.000"))
        self.assertEqual(line_report["finished_good_available_quantity"], Decimal("0.000"))
        self.assertEqual(line_report["finished_good_shortage_quantity"], Decimal("0.000"))

    def test_analyze_order_availability_skips_components_when_finished_goods_cover_line(self):
        receive_stock(
            warehouse=self.gp_warehouse,
            item=self.product,
            quantity=Decimal("3.000"),
        )
        reserve_order_line(order_line=self.order_line)

        report = analyze_order_availability(order=self.order)

        line_report = report["lines"][0]
        self.assertEqual(line_report["finished_good_shortage_quantity"], Decimal("0.000"))
        self.assertEqual(line_report["required"], [])
        self.assertEqual(
            availability_status_from_report(report),
            ProductionOrder.AvailabilityStatus.AVAILABLE,
        )

    def test_analyze_microelectronics_item_sale_does_not_expand_its_bom(self):
        micro_item = Item.objects.create(
            sku="ME-SALE-SERVICE",
            name="Sellable microelectronics assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
            produced_in_microelectronics=True,
        )
        micro_specification = Specification.objects.create(
            code="BOM-ME-SALE-SERVICE-V1",
            product=micro_item,
            version="v1",
            is_active=True,
        )
        micro_specification.lines.create(
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        order = ProductionOrder.objects.create(number="MO-ME-SALE", author=self.author)
        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=micro_item,
            specification=micro_specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("3.000"),
        )

        report = analyze_order_availability(order=order)

        line_report = report["lines"][0]
        self.assertEqual(line_report["line_id"], line.id)
        self.assertEqual(line_report["finished_good_shortage_quantity"], Decimal("3.000"))
        self.assertEqual(line_report["required"], [])
        self.assertEqual(report["missing_routing"], [])

    def test_standard_sale_flow_does_not_reserve_or_issue_microelectronics_item_bom(self):
        micro_item = Item.objects.create(
            sku="ME-SALE-ISSUE",
            name="Microelectronics issue guard",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
            produced_in_microelectronics=True,
        )
        micro_specification = Specification.objects.create(
            code="BOM-ME-SALE-ISSUE-V1",
            product=micro_item,
            version="v1",
            is_active=True,
        )
        micro_specification.lines.create(
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        order = ProductionOrder.objects.create(number="MO-ME-SALE-ISSUE", author=self.author)
        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=micro_item,
            specification=micro_specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("3.000"),
        )

        reserve_order_line(order_line=line)

        self.assertFalse(
            StockReservation.objects.filter(
                production_order_line=line,
                item=self.material,
                reservation_type=StockReservation.ReservationType.MATERIAL,
            ).exists()
        )
        with self.assertRaisesMessage(ValueError, "Microelectronics"):
            complete_order_line_status(order_line=line, quantity=Decimal("1.000"))
        self.assertFalse(
            InventoryMovement.objects.filter(
                production_order_line=line,
                item=self.material,
                movement_type=InventoryMovement.MovementType.PRODUCTION_ISSUE,
            ).exists()
        )

    def test_microelectronics_product_sale_uses_main_stock_without_production_issue(self):
        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        micro_product = Item.objects.create(
            sku="ME-SALE-STOCK",
            name="Stocked microelectronics controller",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
            produced_in_microelectronics=True,
        )
        micro_specification = Specification.objects.create(
            code="BOM-ME-SALE-STOCK-V1",
            product=micro_product,
            version="v1",
            is_active=True,
        )
        micro_specification.lines.create(
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        order = ProductionOrder.objects.create(number="MO-ME-STOCK-SALE", author=self.author)
        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=micro_product,
            specification=micro_specification,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("50.000"),
        )
        receive_stock(
            warehouse=osn_warehouse,
            item=micro_product,
            quantity=Decimal("50.000"),
        )

        report = analyze_order_availability(order=order)
        reserve_order_line(order_line=line)
        reservation = StockReservation.objects.get(
            production_order_line=line,
            item=micro_product,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        self.assertEqual(reservation.warehouse, osn_warehouse)
        self.assertFalse(reservation.is_closed)

        complete_order_line_status(order_line=line, quantity=Decimal("50.000"), places_count=1)
        reservation.refresh_from_db()
        gp_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=micro_product)
        self.assertEqual(reservation.warehouse, self.gp_warehouse)
        self.assertFalse(reservation.is_closed)
        self.assertEqual(gp_balance.quantity_on_hand, Decimal("50.000"))
        self.assertEqual(gp_balance.quantity_reserved, Decimal("50.000"))

        shipment = ship_order_line(order_line=line, quantity=Decimal("50.000"))

        line_report = report["lines"][0]
        self.assertEqual(line_report["finished_good_on_hand_quantity"], Decimal("50.000"))
        self.assertEqual(line_report["finished_good_shortage_quantity"], Decimal("0.000"))
        self.assertEqual(line_report["required"], [])
        reservation.refresh_from_db()
        gp_balance.refresh_from_db()
        self.assertTrue(reservation.is_closed)
        osn_balance = StockBalance.objects.get(warehouse=osn_warehouse, item=micro_product)
        self.assertEqual(osn_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(osn_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(gp_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(gp_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(shipment.lines.get().warehouse, self.gp_warehouse)
        self.assertFalse(
            InventoryMovement.objects.filter(
                production_order_line=line,
                item=self.material,
                movement_type=InventoryMovement.MovementType.PRODUCTION_ISSUE,
            ).exists()
        )

    def test_microelectronics_product_ready_preview_lists_main_to_gp_transfer(self):
        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        micro_product = Item.objects.create(
            sku="ME-SALE-PREVIEW",
            name="Previewed microelectronics controller",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
            produced_in_microelectronics=True,
        )
        micro_specification = Specification.objects.create(
            code="BOM-ME-SALE-PREVIEW-V1",
            product=micro_product,
            version="v1",
            is_active=True,
        )
        micro_specification.lines.create(
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        order = ProductionOrder.objects.create(number="MO-ME-PREVIEW", author=self.author)
        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=micro_product,
            specification=micro_specification,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("50.000"),
        )
        receive_stock(
            warehouse=osn_warehouse,
            item=micro_product,
            quantity=Decimal("50.000"),
        )

        reserve_preview = preview_order_line_reserve_transition(order_line=line)
        reserve_order_line(order_line=line)
        ready_preview = preview_order_line_ready_transition(
            order_line=line,
            quantity=Decimal("50.000"),
        )
        status_preview = preview_order_status_transition(
            order=order,
            status=ProductionOrder.Status.READY,
        )

        reserve_operation = reserve_preview["operations"][0]
        ready_operations = {row["operation"]: row for row in ready_preview["operations"]}
        status_operations = {row["operation"]: row for row in status_preview["operations"]}
        self.assertEqual(reserve_operation["operation"], "reserve_finished_good")
        self.assertEqual(reserve_operation["warehouse_code"], "ОСН")
        self.assertEqual(ready_operations["transfer_out"]["warehouse_code"], "ОСН")
        self.assertEqual(ready_operations["transfer_out"]["quantity"], Decimal("50.000"))
        self.assertEqual(ready_operations["transfer_in"]["warehouse_code"], self.gp_warehouse.code)
        self.assertEqual(ready_operations["transfer_in"]["quantity"], Decimal("50.000"))
        self.assertEqual(status_operations["transfer_out"]["warehouse_code"], "ОСН")
        self.assertEqual(status_operations["transfer_out"]["quantity"], Decimal("50.000"))
        self.assertEqual(status_operations["transfer_in"]["warehouse_code"], self.gp_warehouse.code)
        self.assertEqual(status_operations["transfer_in"]["quantity"], Decimal("50.000"))

    def test_microelectronics_product_order_status_ships_main_stock(self):
        from apps.production.services import update_order_status

        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        micro_product = Item.objects.create(
            sku="ME-SALE-ORDER-SHIP",
            name="Order-shipped microelectronics controller",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
            produced_in_microelectronics=True,
        )
        micro_specification = Specification.objects.create(
            code="BOM-ME-SALE-ORDER-SHIP-V1",
            product=micro_product,
            version="v1",
            is_active=True,
        )
        micro_specification.lines.create(
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        order = ProductionOrder.objects.create(number="MO-ME-ORDER-SHIP", author=self.author)
        ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=micro_product,
            specification=micro_specification,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("50.000"),
        )
        receive_stock(
            warehouse=osn_warehouse,
            item=micro_product,
            quantity=Decimal("50.000"),
        )

        update_order_status(order=order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=order, status=ProductionOrder.Status.SHIPPED)

        order.refresh_from_db()
        osn_balance = StockBalance.objects.get(warehouse=osn_warehouse, item=micro_product)
        gp_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=micro_product)
        self.assertEqual(order.status, ProductionOrder.Status.SHIPPED)
        self.assertEqual(osn_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(osn_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(gp_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(gp_balance.quantity_reserved, Decimal("0.000"))

    def test_preview_ready_status_lists_material_issue_and_finished_goods_receipt(self):
        from apps.production.services import preview_order_status_transition

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.READY,
        )

        self.assertEqual(preview["status"], ProductionOrder.Status.READY)
        self.assertIn(
            {
                "direction": "out",
                "operation": "production_issue",
                "item_id": self.material.id,
                "item_name": self.material.name,
                "warehouse_code": self.production_warehouse.code,
                "quantity": Decimal("6.000"),
                "quantity_before": Decimal("0.000"),
                "quantity_after": Decimal("-6.000"),
            },
            preview["operations"],
        )
        self.assertIn(
            {
                "direction": "in",
                "operation": "production_receipt",
                "item_id": self.product.id,
                "item_name": self.product.name,
                "warehouse_code": self.gp_warehouse.code,
                "quantity": Decimal("3.000"),
                "quantity_before": Decimal("0.000"),
                "quantity_after": Decimal("3.000"),
            },
            preview["operations"],
        )

    def test_status_preview_includes_material_transfer_to_gp(self):
        from apps.production.services import preview_order_status_transition

        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.material,
            specification=None,
            warehouse=self.main_warehouse,
            planned_quantity=Decimal("4.000"),
        )
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )
        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.READY,
        )

        operations = [row["operation"] for row in preview["operations"]]
        self.assertIn("transfer_out", operations)
        self.assertIn("transfer_in", operations)
        self.assertIn(
            self.gp_warehouse.code,
            [row["warehouse_code"] for row in preview["operations"]],
        )
        transfer_in = next(
            row
            for row in preview["operations"]
            if row["operation"] == "transfer_in" and row["item_id"] == material_line.item_id
        )
        self.assertEqual(transfer_in["quantity"], Decimal("4.000"))

    def test_preview_in_work_status_reports_before_operation_and_after_quantities(self):
        from apps.production.services import preview_order_status_transition

        receive_stock(
            warehouse=self.gp_warehouse,
            item=self.product,
            quantity=Decimal("5.000"),
        )

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.IN_WORK,
        )

        finished_good_reserve = next(
            row for row in preview["operations"] if row["operation"] == "reserve_finished_good"
        )
        self.assertEqual(finished_good_reserve["quantity_before"], Decimal("5.000"))
        self.assertEqual(finished_good_reserve["quantity"], Decimal("3.000"))
        self.assertEqual(finished_good_reserve["quantity_after"], Decimal("2.000"))

    def test_preview_in_work_status_lists_direct_material_line_reservation(self):
        from apps.production.services import preview_order_status_transition

        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        direct_material = Item.objects.create(
            sku="MAT-DIRECT-001",
            name="Direct material line",
            category=self.material_category,
            base_unit=self.unit,
        )
        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=direct_material,
            specification=None,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("4.000"),
        )

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.IN_WORK,
        )

        material_reserve = next(
            row
            for row in preview["operations"]
            if row["operation"] == "reserve_material" and row["item_id"] == material_line.item_id
        )
        self.assertEqual(material_reserve["warehouse_code"], osn_warehouse.code)
        self.assertEqual(material_reserve["quantity"], Decimal("4.000"))
        self.assertEqual(material_reserve["quantity_before"], Decimal("0.000"))
        self.assertEqual(material_reserve["quantity_after"], Decimal("-4.000"))

    def test_preview_ready_status_prefers_material_stock_outside_finished_goods_warehouse(self):
        from apps.production.services import preview_order_status_transition

        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("6.000"),
        )
        receive_stock(
            warehouse=self.production_warehouse,
            item=self.material,
            quantity=Decimal("10.000"),
        )

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.READY,
        )

        issue_rows = [
            row for row in preview["operations"] if row["operation"] == "production_issue"
        ]
        self.assertEqual(issue_rows[0]["warehouse_code"], self.main_warehouse.code)

    def test_preview_in_work_status_uses_main_material_warehouse_even_when_empty(self):
        from apps.production.services import preview_order_status_transition

        osn_warehouse = Warehouse.objects.create(code="ОСН", name="Основной склад")
        StockBalance.objects.create(
            warehouse=osn_warehouse,
            item=self.material,
            quantity_on_hand=Decimal("0.000"),
            quantity_reserved=Decimal("0.000"),
        )
        receive_stock(
            warehouse=self.production_warehouse,
            item=self.material,
            quantity=Decimal("10.000"),
        )

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.IN_WORK,
        )

        material_rows = [
            row for row in preview["operations"] if row["operation"] == "reserve_material"
        ]
        self.assertEqual(material_rows[0]["warehouse_code"], osn_warehouse.code)

    def test_preview_new_status_from_in_work_lists_reserve_cancellation(self):
        from apps.production.services import preview_order_status_transition, update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.NEW,
        )

        self.assertEqual(preview["status"], ProductionOrder.Status.NEW)
        self.assertEqual(
            preview["operations"],
            [
                {
                    "direction": "out",
                    "operation": "cancel_reserve",
                    "item_id": self.material.id,
                    "item_name": self.material.name,
                    "warehouse_code": self.production_warehouse.code,
                    "quantity": Decimal("6.000"),
                    "quantity_before": Decimal("-6.000"),
                    "quantity_after": Decimal("0.000"),
                }
            ],
        )

    def test_preview_shipped_status_lists_finished_goods_shipment(self):
        from apps.production.services import preview_order_status_transition, update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        preview = preview_order_status_transition(
            order=self.order,
            status=ProductionOrder.Status.SHIPPED,
        )

        self.assertEqual(
            preview["operations"],
            [
                {
                    "direction": "out",
                    "operation": "shipment",
                    "item_id": self.product.id,
                    "item_name": self.product.name,
                    "warehouse_code": self.gp_warehouse.code,
                    "quantity": Decimal("3.000"),
                    "quantity_before": Decimal("3.000"),
                    "quantity_after": Decimal("0.000"),
                }
            ],
        )

    def test_create_tasks_for_order_builds_one_task_per_active_routing_step(self):
        tasks = create_tasks_for_order(order=self.order)

        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].operation, self.operation)
        self.assertEqual(tasks[0].planned_quantity, Decimal("3.000"))

    def test_create_tasks_for_order_line_skips_ready_line_without_reopening(self):
        self.order_line.status = ProductionOrderLine.Status.DONE
        self.order_line.produced_quantity = self.order_line.planned_quantity
        self.order_line.save(update_fields=["status", "produced_quantity", "updated_at"])

        tasks = create_tasks_for_order_line(order_line=self.order_line)

        self.order_line.refresh_from_db()
        self.assertEqual(tasks, [])
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(self.order_line.tasks.count(), 0)

    def test_reserve_materials_sets_order_in_work_and_allows_negative_availability(self):
        reservations = reserve_materials_for_order(order=self.order)

        self.order.refresh_from_db()
        self.order_line.refresh_from_db()
        self.assertEqual(len(reservations), 1)
        self.assertEqual(reservations[0].item, self.material)
        self.assertEqual(reservations[0].quantity, Decimal("6.000"))
        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.NEW)
        balance = self.material.stock_balances.get(warehouse=self.production_warehouse)
        self.assertEqual(balance.quantity_reserved, Decimal("6.000"))
        self.assertEqual(balance.quantity_available, Decimal("-6.000"))

    def test_in_work_status_reserves_finished_goods_before_materials(self):
        receive_stock(
            warehouse=self.gp_warehouse,
            item=self.product,
            quantity=Decimal("1.000"),
        )

        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        product_balance = self.product.stock_balances.get(warehouse=self.gp_warehouse)
        material_balance = self.material.stock_balances.get(warehouse=self.production_warehouse)
        self.assertEqual(product_balance.quantity_reserved, Decimal("1.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("4.000"))
        self.assertEqual(
            StockReservation.objects.filter(
                production_order=self.order,
                production_order_line=self.order_line,
                item=self.product,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
                is_closed=False,
            ).count(),
            1,
        )

    def test_repeating_in_work_status_does_not_duplicate_reservations(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        material_balance = self.material.stock_balances.get(warehouse=self.production_warehouse)
        self.assertEqual(material_balance.quantity_reserved, Decimal("6.000"))
        self.assertEqual(
            StockReservation.objects.filter(production_order=self.order, is_closed=False).count(),
            1,
        )

    def test_new_status_from_in_work_cancels_open_reservations(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=self.order, status=ProductionOrder.Status.NEW)

        self.order.refresh_from_db()
        material_balance = self.material.stock_balances.get(warehouse=self.production_warehouse)
        self.assertEqual(self.order.status, ProductionOrder.Status.NEW)
        self.assertEqual(material_balance.quantity_reserved, Decimal("0.000"))
        self.assertFalse(
            StockReservation.objects.filter(
                production_order=self.order,
                is_closed=False,
            ).exists()
        )

    def test_ready_status_consumes_materials_receives_and_reserves_finished_goods(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        self.order.refresh_from_db()
        self.order_line.refresh_from_db()
        material_balance = self.material.stock_balances.get(warehouse=self.production_warehouse)
        product_balance = self.product.stock_balances.get(warehouse=self.gp_warehouse)
        self.assertEqual(self.order.status, ProductionOrder.Status.READY)
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(material_balance.quantity_on_hand, Decimal("-6.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(product_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(product_balance.quantity_reserved, Decimal("3.000"))

    def test_in_work_status_from_ready_reverses_completion_and_reserves_again(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        self.order.refresh_from_db()
        self.order_line.refresh_from_db()
        material_balance = self.material.stock_balances.get(warehouse=self.production_warehouse)
        product_balance = self.product.stock_balances.get(warehouse=self.gp_warehouse)
        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.NEW)
        self.assertEqual(self.order_line.produced_quantity, Decimal("0.000"))
        self.assertEqual(material_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("6.000"))
        self.assertEqual(product_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(product_balance.quantity_reserved, Decimal("0.000"))

    def test_to_stock_ready_receives_finished_goods_without_reserving_them(self):
        from apps.production.services import update_order_status

        self.order.production_type = ProductionOrder.ProductionType.TO_STOCK
        self.order.save(update_fields=["production_type"])

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        self.order.refresh_from_db()
        product_balance = self.product.stock_balances.get(warehouse=self.production_warehouse)
        self.assertEqual(self.order.status, ProductionOrder.Status.READY)
        self.assertEqual(product_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(product_balance.quantity_reserved, Decimal("0.000"))
        self.assertFalse(
            StockReservation.objects.filter(
                production_order=self.order,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            ).exists()
        )

    def test_to_stock_in_work_reserves_only_materials(self):
        from apps.production.services import update_order_status

        receive_stock(
            warehouse=self.production_warehouse,
            item=self.product,
            quantity=Decimal("3.000"),
        )
        self.order.production_type = ProductionOrder.ProductionType.TO_STOCK
        self.order.save(update_fields=["production_type"])

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)

        product_balance = self.product.stock_balances.get(warehouse=self.production_warehouse)
        self.assertEqual(product_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(
            StockReservation.objects.filter(
                production_order=self.order,
                reservation_type=StockReservation.ReservationType.MATERIAL,
            ).count(),
            1,
        )

    def test_to_stock_order_cannot_be_shipped(self):
        from apps.production.services import update_order_status

        self.order.production_type = ProductionOrder.ProductionType.TO_STOCK
        self.order.save(update_fields=["production_type"])

        with self.assertRaises(ValueError):
            update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)

    def test_repeating_ready_status_does_not_duplicate_production(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        product_balance = self.product.stock_balances.get(warehouse=self.gp_warehouse)
        self.assertEqual(product_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(
            InventoryMovement.objects.filter(
                item=self.product,
                movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
            ).count(),
            1,
        )

    def test_shipped_status_consumes_reserved_finished_goods_once(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)
        update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)

        self.order.refresh_from_db()
        product_balance = self.product.stock_balances.get(warehouse=self.gp_warehouse)
        self.assertEqual(self.order.status, ProductionOrder.Status.SHIPPED)
        self.assertEqual(product_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(product_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(
            InventoryMovement.objects.filter(
                item=self.product,
                movement_type=InventoryMovement.MovementType.SHIPMENT,
            ).count(),
            1,
        )

    def test_shipped_status_sets_and_rollback_clears_actual_shipped_at(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)

        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.actual_shipped_at)

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        self.order.refresh_from_db()
        self.assertIsNone(self.order.actual_shipped_at)

    def test_mixed_order_ships_product_and_material_from_gp(self):
        from apps.production.services import update_order_status

        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.material,
            specification=None,
            warehouse=self.main_warehouse,
            planned_quantity=Decimal("4.000"),
        )
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("20.000"),
        )

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)

        gp_product = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.product)
        gp_material = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.material)
        self.assertEqual(gp_product.quantity_reserved, Decimal("0.000"))
        self.assertEqual(gp_material.quantity_reserved, Decimal("0.000"))
        self.assertEqual(gp_product.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(gp_material.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(
            InventoryMovement.objects.filter(
                movement_type=InventoryMovement.MovementType.SHIPMENT,
                production_order=self.order,
            ).count(),
            2,
        )
        self.assertTrue(
            StockReservation.objects.filter(
                production_order_line=material_line,
                is_closed=True,
            ).exists()
        )

    def test_shipment_requires_finished_good_reservation_at_gp(self):
        from apps.production.services import update_order_status

        StockReservation.objects.create(
            warehouse=self.production_warehouse,
            item=self.product,
            quantity=Decimal("1.000"),
            production_order=self.order,
            production_order_line=self.order_line,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        self.order.status = ProductionOrder.Status.READY
        self.order.save(update_fields=["status", "updated_at"])

        with self.assertRaisesMessage(
            ValueError,
            "Для отгрузки нужен резерв готовой продукции на складе ГП.",
        ):
            update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)

    def test_ready_status_from_shipped_reverses_shipment_reservation(self):
        from apps.production.services import update_order_status

        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        self.order.refresh_from_db()
        product_balance = self.product.stock_balances.get(warehouse=self.gp_warehouse)
        material_balance = self.material.stock_balances.get(warehouse=self.production_warehouse)
        self.assertEqual(self.order.status, ProductionOrder.Status.READY)
        self.assertEqual(material_balance.quantity_on_hand, Decimal("-6.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(product_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(product_balance.quantity_reserved, Decimal("3.000"))
        self.assertEqual(
            InventoryMovement.objects.filter(
                item=self.product,
                movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
            ).count(),
            1,
        )
        self.assertEqual(
            StockReservation.objects.filter(
                production_order=self.order,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
                is_closed=False,
            ).count(),
            1,
        )

    def test_rollback_shipped_to_ready_restores_gp_reservations(self):
        from apps.production.services import update_order_status

        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.material,
            specification=None,
            warehouse=self.main_warehouse,
            planned_quantity=Decimal("4.000"),
        )
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("20.000"),
        )

        update_order_status(order=self.order, status=ProductionOrder.Status.IN_WORK)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)
        update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)

        product_reservation = StockReservation.objects.get(
            production_order_line=self.order_line,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        material_reservation = StockReservation.objects.get(
            production_order_line=material_line,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
        )
        self.assertEqual(product_reservation.warehouse, self.gp_warehouse)
        self.assertEqual(material_reservation.warehouse, self.gp_warehouse)
        self.assertFalse(product_reservation.is_closed)
        self.assertFalse(material_reservation.is_closed)

    def test_line_done_status_does_not_create_stock_movements(self):
        from apps.production.services import update_order_line_status

        update_order_line_status(
            order_line=self.order_line,
            status=ProductionOrderLine.Status.DONE,
        )

        self.order_line.refresh_from_db()
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(self.order_line.produced_quantity, Decimal("0.000"))
        self.assertFalse(InventoryMovement.objects.exists())
        self.assertFalse(StockReservation.objects.exists())

    def test_order_ready_and_ship_are_status_driven_transitions(self):
        self.order_line.status = ProductionOrderLine.Status.DONE
        self.order_line.save(update_fields=["status", "updated_at"])

        ready_order = update_order_status(order=self.order, status=ProductionOrder.Status.READY, places_count=1)
        self.assertEqual(ready_order.status, ProductionOrder.Status.READY)

        shipped_order = update_order_status(order=self.order, status=ProductionOrder.Status.SHIPPED)
        self.assertEqual(shipped_order.status, ProductionOrder.Status.SHIPPED)


class MicroelectronicsWipTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.product_category = ItemCategory.objects.create(name="Products")
        self.material_category = ItemCategory.objects.create(name="Materials")
        self.product = Item.objects.create(
            sku="PCB-100",
            name="Controller board",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
        )
        self.material = Item.objects.create(
            sku="CHIP-100",
            name="Microcontroller",
            item_type=Item.ItemType.MATERIAL,
            category=self.material_category,
            base_unit=self.unit,
        )
        self.production_warehouse = Warehouse.objects.create(
            code="SMT",
            name="SMT output",
        )
        self.osn_warehouse = Warehouse.objects.create(
            code="РћРЎРќ",
            name="Main component warehouse",
        )
        self.actor = User.objects.create_user(
            username="micro-operator",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.specification = Specification.objects.create(
            code="BOM-PCB-100",
            product=self.product,
            version="v1",
        )
        django_apps.get_model("bom", "SpecificationLine").objects.create(
            specification=self.specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        self.order = ProductionOrder.objects.create(
            number="ME-100",
            production_type=ProductionOrder.ProductionType.TO_STOCK,
            production_area=ProductionOrder.ProductionArea.MICROELECTRONICS,
            author=self.actor,
        )
        self.line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=10,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("5.000"),
        )
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("10.000"),
        )

    def test_start_reserves_full_planned_quantity_and_creates_wip_in_selected_stage(self):
        start_microelectronics_batch(
            self.order,
            target_stage="smt",
            actor=self.actor,
            comment="start SMT",
        )

        self.order.refresh_from_db()
        self.line.refresh_from_db()
        movement = MicroelectronicsWipMovement.objects.get(order=self.order)
        material_reservation = StockReservation.objects.get(
            production_order_line=self.line,
            item=self.material,
            reservation_type=StockReservation.ReservationType.MATERIAL,
            is_closed=False,
        )
        balances = calculate_microelectronics_balances(self.order)

        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)
        self.assertEqual(self.line.status, ProductionOrderLine.Status.ASSIGNED)
        self.assertEqual(material_reservation.quantity, Decimal("10.000"))
        self.assertEqual(movement.source_stage, "plan")
        self.assertEqual(movement.target_stage, "smt")
        self.assertEqual(movement.quantity, Decimal("5.000"))
        self.assertEqual(balances["plan"], Decimal("0.000"))
        self.assertEqual(balances["smt"], Decimal("5.000"))

    def test_database_blocks_duplicate_plan_start_movement_per_line(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MicroelectronicsWipMovement.objects.create(
                    order=self.order,
                    order_line=self.line,
                    source_stage="plan",
                    target_stage="qc",
                    quantity=Decimal("1.000"),
                    actor=self.actor,
                )

    def test_partial_transfer_leaves_remainder_in_source_stage(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)

        transfer_microelectronics_wip(
            self.order,
            source_stage="smt",
            target_stage="qc",
            quantity=Decimal("2.000"),
            actor=self.actor,
            comment="first panel set",
        )

        balances = calculate_microelectronics_balances(self.order)
        self.assertEqual(balances["smt"], Decimal("3.000"))
        self.assertEqual(balances["qc"], Decimal("2.000"))

    def test_rework_requires_comment(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)

        with self.assertRaisesMessage(ValueError, "Rework requires a comment."):
            transfer_microelectronics_wip(
                self.order,
                source_stage="smt",
                target_stage="rework",
                quantity=Decimal("1.000"),
                actor=self.actor,
            )

    def test_rework_records_comment_as_defect_reason(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)

        movement = transfer_microelectronics_wip(
            self.order,
            source_stage="smt",
            target_stage="rework",
            quantity=Decimal("1.000"),
            actor=self.actor,
            comment=" tombstoned component ",
        )

        self.assertEqual(movement.target_stage, "rework")
        self.assertEqual(movement.comment, "tombstoned component")
        self.assertEqual(movement.defect_reason, "tombstoned component")

    def test_ready_receipt_uses_existing_production_receipt_and_decrements_ready_for_stock(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)
        transfer_microelectronics_wip(
            self.order,
            source_stage="smt",
            target_stage="ready_for_stock",
            quantity=Decimal("3.000"),
            actor=self.actor,
            comment="passed qc",
        )

        receive_microelectronics_ready_quantity(
            self.line,
            quantity=Decimal("2.000"),
            actor=self.actor,
            comment="receive partial",
        )

        self.line.refresh_from_db()
        balances = calculate_microelectronics_balances(self.order)
        product_balance = StockBalance.objects.get(
            warehouse=self.osn_warehouse,
            item=self.product,
        )
        self.assertFalse(
            StockBalance.objects.filter(
                warehouse=self.production_warehouse,
                item=self.product,
            ).exists()
        )
        stock_movement = MicroelectronicsWipMovement.objects.get(
            order_line=self.line,
            source_stage="ready_for_stock",
            target_stage="stock",
        )

        self.assertEqual(self.line.produced_quantity, Decimal("2.000"))
        self.assertEqual(self.line.status, ProductionOrderLine.Status.PARTIALLY_READY)
        self.assertEqual(product_balance.quantity_on_hand, Decimal("2.000"))
        self.assertEqual(product_balance.quantity_reserved, Decimal("0.000"))
        self.assertTrue(
            InventoryMovement.objects.filter(
                production_order_line=self.line,
                item=self.product,
                warehouse=self.osn_warehouse,
                movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
                quantity=Decimal("2.000"),
            ).exists()
        )
        self.assertEqual(stock_movement.quantity, Decimal("2.000"))
        self.assertEqual(balances["ready_for_stock"], Decimal("1.000"))

    def test_final_ready_receipt_completes_order_without_places_count(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)
        transfer_microelectronics_wip(
            self.order,
            source_stage="smt",
            target_stage="ready_for_stock",
            quantity=Decimal("5.000"),
            actor=self.actor,
            comment="passed final qc",
        )

        receive_microelectronics_ready_quantity(
            self.line,
            quantity=Decimal("5.000"),
            actor=self.actor,
            comment="receive final batch",
        )

        self.order.refresh_from_db()
        self.line.refresh_from_db()
        balances = calculate_microelectronics_balances(self.order)

        self.assertEqual(self.line.produced_quantity, self.line.planned_quantity)
        self.assertEqual(self.line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(self.order.status, ProductionOrder.Status.READY)
        self.assertIsNone(self.order.places_count)
        self.assertEqual(balances["ready_for_stock"], Decimal("0.000"))

    def test_final_scrap_consumes_components_records_reason_and_updates_balances(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)
        transfer_microelectronics_wip(
            self.order,
            source_stage="smt",
            target_stage="qc",
            quantity=Decimal("4.000"),
            actor=self.actor,
            comment="inspection",
        )

        record_microelectronics_final_scrap(
            self.line,
            source_stage="qc",
            quantity=Decimal("1.500"),
            actor=self.actor,
            reason="failed flash",
        )

        self.line.refresh_from_db()
        balances = calculate_microelectronics_balances(self.order)
        material_balance = StockBalance.objects.get(
            warehouse=self.osn_warehouse,
            item=self.material,
        )
        material_reservation = StockReservation.objects.get(
            production_order_line=self.line,
            item=self.material,
            reservation_type=StockReservation.ReservationType.MATERIAL,
            is_closed=False,
        )
        movement = MicroelectronicsWipMovement.objects.get(
            order_line=self.line,
            source_stage="qc",
            target_stage="scrap",
        )

        self.assertEqual(self.line.scrapped_quantity, Decimal("1.500"))
        self.assertEqual(material_balance.quantity_on_hand, Decimal("7.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("7.000"))
        self.assertEqual(material_reservation.quantity, Decimal("7.000"))
        self.assertEqual(movement.defect_reason, "failed flash")
        self.assertEqual(balances["qc"], Decimal("2.500"))
        self.assertEqual(balances["scrap"], Decimal("1.500"))
        self.assertFalse(
            InventoryMovement.objects.filter(
                item=self.product,
                movement_type=InventoryMovement.MovementType.PRODUCTION_RECEIPT,
            ).exists()
        )

    def test_scrap_stage_is_terminal_for_wip_transfers(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)
        transfer_microelectronics_wip(
            self.order,
            source_stage="smt",
            target_stage="qc",
            quantity=Decimal("1.000"),
            actor=self.actor,
            comment="inspection",
        )
        record_microelectronics_final_scrap(
            self.line,
            source_stage="qc",
            quantity=Decimal("1.000"),
            actor=self.actor,
            reason="burned component",
        )

        with self.assertRaises(ValueError):
            transfer_microelectronics_wip(
                self.order,
                source_stage="scrap",
                target_stage="ready_for_stock",
                quantity=Decimal("1.000"),
                actor=self.actor,
                comment="restore scrap",
            )

    def test_defect_report_rows_include_rework_and_scrap_quantities(self):
        start_microelectronics_batch(self.order, target_stage="smt", actor=self.actor)
        transfer_microelectronics_wip(
            self.order,
            source_stage="smt",
            target_stage="rework",
            quantity=Decimal("1.000"),
            actor=self.actor,
            comment="bad solder joint",
        )
        transfer_microelectronics_wip(
            self.order,
            source_stage="rework",
            target_stage="qc",
            quantity=Decimal("1.000"),
            actor=self.actor,
            comment="reworked",
        )
        record_microelectronics_final_scrap(
            self.line,
            source_stage="qc",
            quantity=Decimal("0.500"),
            actor=self.actor,
            reason="pad lifted",
        )

        rows = microelectronics_defect_report_rows()

        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["order_id"], self.order.id)
        self.assertEqual(row["order_number"], "ME-100")
        self.assertEqual(row["rework_quantity"], Decimal("1.000"))
        self.assertEqual(row["scrap_quantity"], Decimal("0.500"))
        self.assertEqual(row["latest_defect_reason"], "pad lifted")


class ProductionLineWorkflowTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.product_category = ItemCategory.objects.create(name="Products")
        self.material_category = ItemCategory.objects.create(name="Materials")
        self.product = Item.objects.create(
            sku="FG-LINE-100",
            name="Line product",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
        )
        self.second_product = Item.objects.create(
            sku="FG-LINE-200",
            name="Second line product",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
        )
        self.material = Item.objects.create(
            sku="MAT-LINE-100",
            name="Line material",
            category=self.material_category,
            base_unit=self.unit,
        )
        self.osn_warehouse = Warehouse.objects.create(code="РћРЎРќ", name="Main")
        self.gp_warehouse = Warehouse.objects.create(code="Р“Рџ", name="Finished goods")
        self.production_warehouse = Warehouse.objects.create(code="PROD-LINE", name="Production")
        self.specification = Specification.objects.create(
            code="BOM-LINE-100",
            product=self.product,
            version="v1",
        )
        django_apps.get_model("bom", "SpecificationLine").objects.create(
            specification=self.specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("1.000"),
        )
        self.second_specification = Specification.objects.create(
            code="BOM-LINE-200",
            product=self.second_product,
            version="v1",
        )
        django_apps.get_model("bom", "SpecificationLine").objects.create(
            specification=self.second_specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("1.000"),
        )
        self.operation = Operation.objects.create(code="LINE-ASSY", name="Line assembly")
        RoutingStep.objects.create(
            specification=self.specification,
            step_no=10,
            operation=self.operation,
        )
        self.order = ProductionOrder.objects.create(number="MO-LINE-100")
        self.line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=10,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("5.000"),
        )
        self.second_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.second_product,
            specification=self.second_specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("2.000"),
        )

    def make_line_ready(self, line=None, quantity=Decimal("5.000")):
        line = line or self.line
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=quantity,
        )
        reserve_order_line(order_line=line)
        return complete_order_line_status(order_line=line)

    def test_completing_one_line_does_not_complete_sibling_lines(self):
        self.make_line_ready(self.line, Decimal("5.000"))

        self.line.refresh_from_db()
        self.second_line.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(self.line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(self.second_line.status, ProductionOrderLine.Status.NEW)
        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)

    def test_completing_last_line_requires_places_count(self):
        self.make_line_ready(self.line, Decimal("5.000"))
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("2.000"),
        )
        reserve_order_line(order_line=self.second_line)

        with self.assertRaisesMessage(ValueError, "Укажите количество мест."):
            complete_order_line_status(order_line=self.second_line)

        self.order.refresh_from_db()
        self.second_line.refresh_from_db()
        self.assertIsNone(self.order.places_count)
        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)
        self.assertEqual(self.second_line.status, ProductionOrderLine.Status.ASSIGNED)

    def test_completing_last_line_saves_places_count(self):
        self.make_line_ready(self.line, Decimal("5.000"))
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("2.000"),
        )
        reserve_order_line(order_line=self.second_line)

        complete_order_line_status(order_line=self.second_line, places_count=4)

        self.order.refresh_from_db()
        self.second_line.refresh_from_db()
        self.assertEqual(self.order.status, ProductionOrder.Status.READY)
        self.assertEqual(self.order.places_count, 4)
        self.assertEqual(self.second_line.status, ProductionOrderLine.Status.DONE)

    def test_completing_stock_order_last_line_does_not_require_places_count(self):
        self.order.production_type = ProductionOrder.ProductionType.TO_STOCK
        self.order.save(update_fields=["production_type"])
        self.make_line_ready(self.line, Decimal("5.000"))
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("2.000"),
        )
        reserve_order_line(order_line=self.second_line)

        complete_order_line_status(order_line=self.second_line)

        self.order.refresh_from_db()
        self.second_line.refresh_from_db()
        self.assertEqual(self.order.status, ProductionOrder.Status.READY)
        self.assertIsNone(self.order.places_count)
        self.assertEqual(self.second_line.status, ProductionOrderLine.Status.DONE)

    def test_creating_tasks_for_one_line_does_not_create_sibling_tasks(self):
        tasks = create_tasks_for_order_line(order_line=self.line)

        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].order_line, self.line)
        self.assertEqual(self.second_line.tasks.count(), 0)

    def test_creating_tasks_for_one_line_marks_line_assigned_until_task_starts(self):
        create_tasks_for_order_line(order_line=self.line)

        self.line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.line.status, ProductionOrderLine.Status.ASSIGNED)
        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)

    def test_line_moves_in_progress_when_task_starts(self):
        task = create_tasks_for_order_line(order_line=self.line)[0]

        task.status = ProductionTask.Status.IN_PROGRESS
        task.save(update_fields=["status", "updated_at"])
        from apps.production.services import sync_order_line_from_task

        sync_order_line_from_task(task=task)

        self.line.refresh_from_db()
        self.assertEqual(self.line.status, ProductionOrderLine.Status.IN_PROGRESS)

    def test_marking_material_line_ready_moves_it_to_gp_and_reserves_without_prior_reserve(self):
        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=30,
            item=self.material,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("4.000"),
        )
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )

        complete_order_line_status(order_line=material_line)

        material_line.refresh_from_db()
        reservation = StockReservation.objects.get(
            production_order_line=material_line,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        osn_balance = StockBalance.objects.get(warehouse=self.osn_warehouse, item=self.material)
        gp_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.material)
        self.assertEqual(material_line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(reservation.warehouse, self.gp_warehouse)
        self.assertEqual(reservation.quantity, Decimal("4.000"))
        self.assertEqual(osn_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(osn_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(gp_balance.quantity_on_hand, Decimal("4.000"))
        self.assertEqual(gp_balance.quantity_reserved, Decimal("4.000"))

    def test_marking_product_line_ready_can_produce_partial_quantity(self):
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=self.line)

        complete_order_line_status(order_line=self.line, quantity=Decimal("2.000"))

        self.line.refresh_from_db()
        material_reservation = StockReservation.objects.get(
            production_order_line=self.line,
            item=self.material,
            reservation_type=StockReservation.ReservationType.MATERIAL,
            is_closed=False,
        )
        finished_reservation = StockReservation.objects.get(
            production_order_line=self.line,
            item=self.product,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        material_balance = StockBalance.objects.get(warehouse=self.osn_warehouse, item=self.material)
        finished_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.product)
        self.assertEqual(self.line.produced_quantity, Decimal("2.000"))
        self.assertEqual(self.line.status, ProductionOrderLine.Status.PARTIALLY_READY)
        self.assertEqual(material_reservation.quantity, Decimal("3.000"))
        self.assertEqual(material_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("3.000"))
        self.assertEqual(finished_reservation.quantity, Decimal("2.000"))
        self.assertEqual(finished_balance.quantity_on_hand, Decimal("2.000"))
        self.assertEqual(finished_balance.quantity_reserved, Decimal("2.000"))

    def test_ready_preview_uses_selected_completion_quantity(self):
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=self.line)

        preview = preview_order_line_ready_transition(
            order_line=self.line,
            quantity=Decimal("2.000"),
        )

        issue = next(row for row in preview["operations"] if row["operation"] == "production_issue")
        receipt = next(row for row in preview["operations"] if row["operation"] == "production_receipt")
        self.assertEqual(preview["action"], "mark_ready")
        self.assertEqual(issue["quantity"], Decimal("2.000"))
        self.assertEqual(receipt["quantity"], Decimal("2.000"))

    def test_cancel_line_reserve_releases_open_reservations(self):
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=self.line)

        preview = preview_order_line_cancel_reserve_transition(order_line=self.line)
        updated = cancel_order_line_reserve(order_line=self.line)

        material_reservation = StockReservation.objects.get(
            production_order_line=self.line,
            item=self.material,
            reservation_type=StockReservation.ReservationType.MATERIAL,
        )
        material_balance = StockBalance.objects.get(warehouse=self.osn_warehouse, item=self.material)
        self.assertEqual(preview["action"], "cancel_reserve")
        self.assertEqual(preview["operations"][0]["operation"], "cancel_reserve")
        self.assertEqual(preview["operations"][0]["quantity_before"], Decimal("0.000"))
        self.assertEqual(preview["operations"][0]["quantity_after"], Decimal("5.000"))
        self.assertTrue(material_reservation.is_closed)
        self.assertEqual(material_balance.quantity_on_hand, Decimal("5.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(updated.status, ProductionOrderLine.Status.NEW)
        cancel_movement = InventoryMovement.objects.get(
            production_order=self.order,
            production_order_line=self.line,
            movement_type="cancel_reserve",
        )
        self.assertEqual(cancel_movement.warehouse, self.osn_warehouse)
        self.assertEqual(cancel_movement.item, self.material)
        self.assertEqual(cancel_movement.quantity, Decimal("5.000"))

    def test_reverse_line_ready_restores_materials_and_removes_finished_goods(self):
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=self.line)
        complete_order_line_status(order_line=self.line, quantity=Decimal("2.000"))

        preview = preview_order_line_reverse_ready_transition(order_line=self.line)
        updated = reverse_order_line_ready(order_line=self.line)

        material_reservation = StockReservation.objects.get(
            production_order_line=self.line,
            item=self.material,
            reservation_type=StockReservation.ReservationType.MATERIAL,
            is_closed=False,
        )
        material_balance = StockBalance.objects.get(warehouse=self.osn_warehouse, item=self.material)
        finished_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.product)
        operations = {row["operation"]: row for row in preview["operations"]}
        self.assertEqual(preview["action"], "reverse_ready")
        self.assertEqual(operations["reverse_production_issue"]["quantity"], Decimal("2.000"))
        self.assertEqual(operations["reverse_production_receipt"]["quantity"], Decimal("2.000"))
        self.assertEqual(updated.produced_quantity, Decimal("0.000"))
        self.assertEqual(updated.status, ProductionOrderLine.Status.ASSIGNED)
        self.assertEqual(material_reservation.quantity, Decimal("5.000"))
        self.assertEqual(material_balance.quantity_on_hand, Decimal("5.000"))
        self.assertEqual(material_balance.quantity_reserved, Decimal("5.000"))
        self.assertEqual(finished_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(finished_balance.quantity_reserved, Decimal("0.000"))

    def test_reverse_line_ready_is_blocked_after_shipment(self):
        self.make_line_ready(self.line, Decimal("5.000"))
        ship_order_line(order_line=self.line, quantity=Decimal("2.000"))

        with self.assertRaisesMessage(ValueError, "Нельзя отменить выпуск, пока по строке есть отгрузка."):
            preview_order_line_reverse_ready_transition(order_line=self.line)

    def test_marking_reserved_finished_goods_ready_does_not_move_materials(self):
        receive_stock(
            warehouse=self.gp_warehouse,
            item=self.product,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=self.line)
        movement_count = InventoryMovement.objects.count()

        preview = preview_order_line_ready_transition(
            order_line=self.line,
            quantity=Decimal("5.000"),
        )
        complete_order_line_status(order_line=self.line, quantity=Decimal("5.000"))

        self.line.refresh_from_db()
        finished_reservation = StockReservation.objects.get(
            production_order_line=self.line,
            item=self.product,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        finished_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.product)
        self.assertEqual(preview["operations"], [])
        self.assertEqual(InventoryMovement.objects.count(), movement_count)
        self.assertEqual(self.line.produced_quantity, Decimal("5.000"))
        self.assertEqual(self.line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(finished_reservation.quantity, Decimal("5.000"))
        self.assertEqual(finished_balance.quantity_on_hand, Decimal("5.000"))
        self.assertEqual(finished_balance.quantity_reserved, Decimal("5.000"))
        self.assertFalse(
            StockReservation.objects.filter(
                production_order_line=self.line,
                item=self.material,
                reservation_type=StockReservation.ReservationType.MATERIAL,
                is_closed=False,
            ).exists()
        )

    def test_completing_remaining_quantity_after_partial_shipment_does_not_leave_material_reserve(self):
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=self.line)
        complete_order_line_status(order_line=self.line, quantity=Decimal("2.000"))
        ship_order_line(order_line=self.line, quantity=Decimal("2.000"))

        complete_order_line_status(order_line=self.line, quantity=Decimal("3.000"))

        self.line.refresh_from_db()
        material_balance = StockBalance.objects.get(warehouse=self.osn_warehouse, item=self.material)
        finished_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.product)
        report = analyze_order_availability(order=self.order)
        line_report = report["lines"][0]
        self.assertEqual(self.line.produced_quantity, Decimal("5.000"))
        self.assertEqual(self.line.shipped_quantity, Decimal("2.000"))
        self.assertEqual(self.line.status, ProductionOrderLine.Status.DONE)
        self.assertFalse(
            StockReservation.objects.filter(
                production_order_line=self.line,
                item=self.material,
                reservation_type=StockReservation.ReservationType.MATERIAL,
                is_closed=False,
            ).exists()
        )
        self.assertEqual(material_balance.quantity_reserved, Decimal("0.000"))
        self.assertEqual(finished_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(finished_balance.quantity_reserved, Decimal("3.000"))
        self.assertEqual(line_report["finished_good_shortage_quantity"], Decimal("0.000"))

    def test_marking_material_line_ready_can_transfer_partial_quantity(self):
        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=30,
            item=self.material,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("5.000"),
        )
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=material_line)

        complete_order_line_status(order_line=material_line, quantity=Decimal("2.000"))

        material_line.refresh_from_db()
        source_reservation = StockReservation.objects.get(
            production_order_line=material_line,
            warehouse=self.osn_warehouse,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        gp_reservation = StockReservation.objects.get(
            production_order_line=material_line,
            warehouse=self.gp_warehouse,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        source_balance = StockBalance.objects.get(warehouse=self.osn_warehouse, item=self.material)
        gp_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.material)
        self.assertEqual(material_line.produced_quantity, Decimal("2.000"))
        self.assertEqual(material_line.status, ProductionOrderLine.Status.PARTIALLY_READY)
        self.assertEqual(source_reservation.quantity, Decimal("3.000"))
        self.assertEqual(gp_reservation.quantity, Decimal("2.000"))
        self.assertEqual(source_balance.quantity_on_hand, Decimal("3.000"))
        self.assertEqual(source_balance.quantity_reserved, Decimal("3.000"))
        self.assertEqual(gp_balance.quantity_on_hand, Decimal("2.000"))
        self.assertEqual(gp_balance.quantity_reserved, Decimal("2.000"))

    def test_reverse_material_line_ready_moves_stock_back_to_source_reserve(self):
        material_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=30,
            item=self.material,
            warehouse=self.gp_warehouse,
            planned_quantity=Decimal("1.000"),
        )
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("1.000"),
        )
        reserve_order_line(order_line=material_line)
        complete_order_line_status(order_line=material_line, quantity=Decimal("1.000"))

        preview = preview_order_line_reverse_ready_transition(order_line=material_line)
        updated = reverse_order_line_ready(order_line=material_line)

        source_reservation = StockReservation.objects.get(
            production_order_line=material_line,
            warehouse=self.osn_warehouse,
            reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
            is_closed=False,
        )
        source_balance = StockBalance.objects.get(warehouse=self.osn_warehouse, item=self.material)
        gp_balance = StockBalance.objects.get(warehouse=self.gp_warehouse, item=self.material)
        operations = {row["operation"]: row for row in preview["operations"]}
        self.assertEqual(operations["reverse_transfer_from_gp"]["quantity"], Decimal("1.000"))
        self.assertEqual(operations["reverse_transfer_to_source"]["quantity"], Decimal("1.000"))
        self.assertEqual(updated.produced_quantity, Decimal("0.000"))
        self.assertEqual(updated.status, ProductionOrderLine.Status.ASSIGNED)
        self.assertEqual(source_reservation.quantity, Decimal("1.000"))
        self.assertEqual(source_balance.quantity_on_hand, Decimal("1.000"))
        self.assertEqual(source_balance.quantity_reserved, Decimal("1.000"))
        self.assertEqual(gp_balance.quantity_on_hand, Decimal("0.000"))
        self.assertEqual(gp_balance.quantity_reserved, Decimal("0.000"))
        self.assertFalse(
            StockReservation.objects.filter(
                production_order_line=material_line,
                warehouse=self.gp_warehouse,
                reservation_type=StockReservation.ReservationType.FINISHED_GOOD,
                is_closed=False,
            ).exists()
        )

    def test_ship_order_line_allows_partial_quantity(self):
        self.make_line_ready(self.line, Decimal("5.000"))

        shipment = ship_order_line(
            order_line=self.line,
            quantity=Decimal("2.000"),
        )

        self.line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(shipment.lines.get().quantity, Decimal("2.000"))
        self.assertEqual(self.line.shipped_quantity, Decimal("2.000"))
        self.assertEqual(self.line.status, ProductionOrderLine.Status.PARTIALLY_SHIPPED)
        self.assertEqual(self.order.status, ProductionOrder.Status.PARTIALLY_SHIPPED)

    def test_ship_order_line_rejects_quantity_above_remaining(self):
        self.make_line_ready(self.line, Decimal("5.000"))
        ship_order_line(order_line=self.line, quantity=Decimal("4.000"))
        self.line.refresh_from_db()

        with self.assertRaisesMessage(ValueError, "Количество отгрузки превышает остаток по строке."):
            ship_order_line(order_line=self.line, quantity=Decimal("2.000"))

    def test_ship_order_line_rejects_quantity_above_produced_quantity(self):
        receive_stock(
            warehouse=self.osn_warehouse,
            item=self.material,
            quantity=Decimal("5.000"),
        )
        reserve_order_line(order_line=self.line)
        complete_order_line_status(order_line=self.line, quantity=Decimal("2.000"))

        with self.assertRaisesMessage(ValueError, "Количество отгрузки превышает выпущенное количество по строке."):
            ship_order_line(order_line=self.line, quantity=Decimal("3.000"))


class DemoProductionSeedCommandTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.product_category = ItemCategory.objects.create(name="Seed products")
        self.material_category = ItemCategory.objects.create(name="Seed materials")
        self.stock_warehouse = Warehouse.objects.create(code="SEED-MAIN", name="Seed main")

        for index in range(1, 4):
            Item.objects.create(
                sku=f"SEED-FG-{index}",
                name=f"Seed product {index}",
                item_type=Item.ItemType.PRODUCT,
                category=self.product_category,
                base_unit=self.unit,
            )

        for index in range(1, 5):
            material = Item.objects.create(
                sku=f"SEED-MAT-{index}",
                name=f"Seed material {index}",
                item_type=Item.ItemType.MATERIAL,
                category=self.material_category,
                base_unit=self.unit,
            )
            StockBalance.objects.create(
                warehouse=self.stock_warehouse,
                item=material,
                quantity_on_hand=Decimal("100.000"),
            )

    def test_seed_demo_production_flow_creates_idempotent_workflow_data(self):
        call_command("seed_demo_production_flow")
        call_command("seed_demo_production_flow")

        demo_specs = Specification.objects.filter(code__startswith="DEMO-BOM-")
        demo_orders = ProductionOrder.objects.filter(number__startswith="DEMO-MO-")
        demo_employees = User.objects.filter(username__startswith="demo-employee-")

        self.assertEqual(demo_specs.count(), 3)
        self.assertEqual(demo_orders.count(), 3)
        self.assertEqual(demo_employees.count(), 3)
        self.assertEqual(Operation.objects.filter(code__startswith="DEMO-").count(), 3)

        for spec in demo_specs:
            self.assertGreaterEqual(spec.lines.count(), 2)
            self.assertEqual(spec.routing_steps.count(), 3)

        for order in demo_orders:
            self.assertEqual(order.lines.count(), 1)
            report = analyze_order_availability(order=order)
            self.assertEqual(report["missing_specifications"], [])
            self.assertEqual(report["missing_routing"], [])
            self.assertGreater(len(create_tasks_for_order(order=order)), 0)


class ProductionOrderApiTests(APITestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.product_category = ItemCategory.objects.create(name="Products")
        self.material_category = ItemCategory.objects.create(name="Materials")
        self.product = Item.objects.create(
            sku="FG-API-100",
            name="API cabinet",
            item_type=Item.ItemType.PRODUCT,
            category=self.product_category,
            base_unit=self.unit,
        )
        self.material = Item.objects.create(
            sku="MAT-API-100",
            name="API metal panel",
            category=self.material_category,
            base_unit=self.unit,
        )
        self.main_warehouse = Warehouse.objects.create(code="API-MAIN", name="Main warehouse")
        self.production_warehouse = Warehouse.objects.create(
            code="API-PROD",
            name="Production warehouse",
        )
        self.gp_warehouse = Warehouse.objects.create(code="ГП", name="Finished goods")
        self.dispatcher = User.objects.create_user(
            username="dispatcher-api",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        self._grant_production_access(
            self.dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        self._grant_microelectronics_access(
            self.dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        self.specification = django_apps.get_model("bom", "Specification").objects.create(
            code="BOM-API-FG-100-V1",
            product=self.product,
            version="v1",
        )
        django_apps.get_model("bom", "SpecificationLine").objects.create(
            specification=self.specification,
            line_no=10,
            component=self.material,
            quantity=Decimal("2.000"),
        )
        self.operation = Operation.objects.create(code="API-ASSY", name="Assembly")
        self.routing_step = RoutingStep.objects.create(
            specification=self.specification,
            step_no=10,
            operation=self.operation,
        )
        self.order = django_apps.get_model("production", "ProductionOrder").objects.create(
            number="MO-API-100",
            author=self.dispatcher,
        )
        self.order_line = django_apps.get_model(
            "production", "ProductionOrderLine"
        ).objects.create(
            order=self.order,
            line_no=10,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("3.000"),
        )
        self.client.force_authenticate(user=self.dispatcher)

    def _grant_module_access(
        self,
        user,
        *,
        module,
        view_scope=ModuleAccessRule.Scope.ALL,
        action_scope=ModuleAccessRule.Scope.ALL,
        can_delete=False,
    ):
        group = AccessGroup.objects.create(
            name=f"{module} access {user.username}",
            code=f"{module}-{user.username}",
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=module,
            view_scope=view_scope,
            action_scope=action_scope,
            can_delete=can_delete,
        )
        UserAccessGroup.objects.create(user=user, group=group)
        return group

    def _grant_production_access(self, user, **kwargs):
        return self._grant_module_access(
            user,
            module=ModuleAccessRule.Module.PRODUCTION,
            **kwargs,
        )

    def _grant_microelectronics_access(self, user, **kwargs):
        return self._grant_module_access(
            user,
            module=ModuleAccessRule.Module.MICROELECTRONICS,
            **kwargs,
        )

    def test_dispatcher_can_list_orders(self):
        response = self.client.get("/api/production/orders/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["number"], "MO-API-100")
        self.assertNotIn("lines", response.data["results"][0])

    def test_production_list_uses_production_access_scope(self):
        owner = User.objects.create_user(
            username="production-owner",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        unrelated = User.objects.create_user(
            username="production-unrelated",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        owned_order = ProductionOrder.objects.create(number="MO-API-OWN", author=owner)
        hidden_order = ProductionOrder.objects.create(number="MO-API-HIDDEN", author=unrelated)
        micro_order, _line = self._create_microelectronics_order(number="ME-API-HIDDEN-FROM-PROD")
        self._grant_production_access(
            owner,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=owner)

        response = self.client.get("/api/production/orders/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(owned_order.id, {row["id"] for row in response.data["results"]})
        self.assertNotIn(hidden_order.id, {row["id"] for row in response.data["results"]})
        self.assertNotIn(micro_order.id, {row["id"] for row in response.data["results"]})

    def test_microelectronics_list_uses_microelectronics_access_scope(self):
        employee = User.objects.create_user(
            username="micro-view-own",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        assigned_order, _line = self._create_microelectronics_order(number="ME-API-VIEW-OWN")
        unassigned_order, _other_line = self._create_microelectronics_order(
            number="ME-API-VIEW-HIDDEN"
        )
        start_microelectronics_batch(
            assigned_order,
            target_stage="smt",
            actor=self.dispatcher,
            assignees=[employee],
        )
        start_microelectronics_batch(
            unassigned_order,
            target_stage="smt",
            actor=self.dispatcher,
        )
        self._grant_microelectronics_access(
            employee,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=employee)

        response = self.client.get("/api/production/orders/?production_area=microelectronics")

        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.data["results"]}, {assigned_order.id})

    def test_production_action_none_cannot_mutate_order(self):
        readonly = User.objects.create_user(
            username="production-readonly",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        self._grant_production_access(
            readonly,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=readonly)

        response = self.client.post(f"/api/production/orders/{self.order.id}/analyze/")

        self.assertEqual(response.status_code, 403)

    def test_microelectronics_transfer_own_requires_source_stage_assignment(self):
        assigned = User.objects.create_user(
            username="micro-assigned",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        unassigned = User.objects.create_user(
            username="micro-unassigned",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        micro_order, _line = self._create_microelectronics_order(number="ME-API-OWN-ACTION")
        start_microelectronics_batch(
            micro_order,
            target_stage="smt",
            actor=self.dispatcher,
            assignees=[assigned],
        )
        for user in (assigned, unassigned):
            self._grant_microelectronics_access(
                user,
                view_scope=ModuleAccessRule.Scope.ALL,
                action_scope=ModuleAccessRule.Scope.OWN,
            )

        self.client.force_authenticate(user=unassigned)
        rejected_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {"source_stage": "smt", "target_stage": "qc", "quantity": "1.000"},
            format="json",
        )
        self.client.force_authenticate(user=assigned)
        allowed_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {"source_stage": "smt", "target_stage": "qc", "quantity": "1.000"},
            format="json",
        )

        self.assertEqual(rejected_response.status_code, 403)
        self.assertEqual(allowed_response.status_code, 200)
        self.assertEqual(allowed_response.data["wip_balances"]["qc"], "1.000")

    def test_microelectronics_defect_report_own_scope_filters_orders(self):
        employee = User.objects.create_user(
            username="micro-defect-own",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        assigned_order, assigned_line = self._create_microelectronics_order(
            number="ME-API-DEFECT-OWN"
        )
        hidden_order, hidden_line = self._create_microelectronics_order(
            number="ME-API-DEFECT-HIDDEN"
        )
        start_microelectronics_batch(
            assigned_order,
            target_stage="smt",
            actor=self.dispatcher,
            assignees=[employee],
        )
        start_microelectronics_batch(hidden_order, target_stage="smt", actor=self.dispatcher)
        record_microelectronics_final_scrap(
            assigned_line,
            source_stage="smt",
            quantity=Decimal("1.000"),
            actor=self.dispatcher,
            reason="owned defect",
        )
        record_microelectronics_final_scrap(
            hidden_line,
            source_stage="smt",
            quantity=Decimal("1.000"),
            actor=self.dispatcher,
            reason="hidden defect",
        )
        self._grant_microelectronics_access(
            employee,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=employee)

        response = self.client.get("/api/production/orders/microelectronics_defects/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["order_id"] for row in response.data], [assigned_order.id])

    def test_dispatcher_regular_create_preserves_general_production_type(self):
        response = self.client.post(
            "/api/production/orders/",
            {
                "number": "MO-API-GENERAL-CREATE",
                "production_area": "general",
                "production_type": "to_order",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        order = ProductionOrder.objects.get(number="MO-API-GENERAL-CREATE")
        self.assertEqual(order.production_area, ProductionOrder.ProductionArea.GENERAL)
        self.assertEqual(order.production_type, ProductionOrder.ProductionType.TO_ORDER)
        self.assertEqual(response.data["production_type"], "to_order")

    def test_dispatcher_regular_create_coerces_microelectronics_to_stock(self):
        response = self.client.post(
            "/api/production/orders/",
            {
                "number": "MO-API-MICRO-CREATE",
                "production_area": "microelectronics",
                "production_type": "to_order",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        order = ProductionOrder.objects.get(number="MO-API-MICRO-CREATE")
        self.assertEqual(order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)
        self.assertEqual(order.production_type, ProductionOrder.ProductionType.TO_STOCK)
        self.assertEqual(response.data["production_type"], "to_stock")

    def test_dispatcher_regular_patch_coerces_effective_microelectronics_to_stock(self):
        self.order.production_area = ProductionOrder.ProductionArea.MICROELECTRONICS
        self.order.production_type = ProductionOrder.ProductionType.TO_STOCK
        self.order.save(update_fields=["production_area", "production_type", "updated_at"])

        response = self.client.patch(
            f"/api/production/orders/{self.order.id}/",
            {"production_type": "to_order"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)
        self.assertEqual(self.order.production_type, ProductionOrder.ProductionType.TO_STOCK)
        self.assertEqual(response.data["production_type"], "to_stock")

    def test_dispatcher_regular_patch_cannot_reclassify_started_microelectronics_order(self):
        micro_order, _line = self._create_microelectronics_order(number="ME-API-PATCH-LOCK")
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)

        response = self.client.patch(
            f"/api/production/orders/{micro_order.id}/",
            {"production_area": "general"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("production_area", response.data)
        micro_order.refresh_from_db()
        self.assertEqual(micro_order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)

    def test_multi_role_dispatcher_can_list_orders(self):
        user = User.objects.create_user(
            username="multi-role-production",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        user.ensure_role(User.ROLE_DISPATCHER)
        self._grant_production_access(
            user,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
        )
        self.client.force_authenticate(user=user)

        response = self.client.get("/api/production/orders/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["number"], "MO-API-100")

    def test_dispatcher_can_filter_orders_by_multiple_statuses(self):
        ready_order = ProductionOrder.objects.create(
            number="MO-API-READY",
            author=self.dispatcher,
            status=ProductionOrder.Status.READY,
        )
        ProductionOrder.objects.create(
            number="MO-API-SHIPPED",
            author=self.dispatcher,
            status=ProductionOrder.Status.SHIPPED,
        )

        response = self.client.get("/api/production/orders/?status=new&status=ready")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {row["id"] for row in response.data["results"]},
            {self.order.id, ready_order.id},
        )

    def test_dispatcher_can_filter_orders_by_production_area(self):
        micro_order = ProductionOrder.objects.create(
            number="MO-API-MICRO",
            author=self.dispatcher,
            production_area=ProductionOrder.ProductionArea.MICROELECTRONICS,
        )

        response = self.client.get("/api/production/orders/?production_area=microelectronics")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {row["id"] for row in response.data["results"]},
            {micro_order.id},
        )

    def test_dispatcher_can_filter_orders_by_production_type(self):
        stock_order = ProductionOrder.objects.create(
            number="MO-API-STOCK",
            author=self.dispatcher,
            production_type=ProductionOrder.ProductionType.TO_STOCK,
        )

        response = self.client.get("/api/production/orders/?production_type=to_stock")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {row["id"] for row in response.data["results"]},
            {stock_order.id},
        )

    def test_dispatcher_can_view_general_production_kpis(self):
        now = timezone.now()

        def create_order(number, **order_fields):
            line_status = order_fields.pop("line_status", ProductionOrderLine.Status.NEW)
            order = ProductionOrder.objects.create(
                number=number,
                author=self.dispatcher,
                **order_fields,
            )
            ProductionOrderLine.objects.create(
                order=order,
                line_no=10,
                item=self.product,
                specification=self.specification,
                warehouse=self.production_warehouse,
                planned_quantity=Decimal("1.000"),
                status=line_status,
            )
            return order

        create_order(
            "MO-API-KPI-WORK",
            status=ProductionOrder.Status.IN_WORK,
            company="ИО Технолоджи",
        )
        create_order(
            "MO-API-KPI-OVERDUE",
            status=ProductionOrder.Status.NEW,
            planned_finish_at=now - timezone.timedelta(days=1),
        )
        create_order(
            "MO-API-KPI-READY",
            status=ProductionOrder.Status.READY,
            line_status=ProductionOrderLine.Status.DONE,
        )
        create_order(
            "MO-API-KPI-SHIPPED-LATE",
            status=ProductionOrder.Status.SHIPPED,
            company="ИО Солар",
            planned_finish_at=now - timezone.timedelta(days=2),
            actual_shipped_at=now - timezone.timedelta(days=1),
            line_status=ProductionOrderLine.Status.SHIPPED,
        )
        create_order(
            "ME-API-KPI-IGNORED",
            status=ProductionOrder.Status.SHIPPED,
            production_area=ProductionOrder.ProductionArea.MICROELECTRONICS,
            company="ИО Солар",
            planned_finish_at=now - timezone.timedelta(days=2),
            actual_shipped_at=now - timezone.timedelta(days=1),
            line_status=ProductionOrderLine.Status.SHIPPED,
        )

        response = self.client.get("/api/production/orders/kpis/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            {
                "in_work": 1,
                "company_io_technology": 1,
                "company_io_solar": 1,
                "overdue": 1,
                "ready": 1,
                "shipped": 1,
                "shipped_late": 1,
            },
        )

    def test_microelectronics_tags_are_exposed_as_colored_directory(self):
        MicroelectronicsTag.objects.create(name="Urgent", color="red", sort_order=20)
        MicroelectronicsTag.objects.create(name="QC watch", color="blue", sort_order=10)
        MicroelectronicsTag.objects.create(
            name="Hidden",
            color="grey",
            is_active=False,
            sort_order=5,
        )

        response = self.client.get("/api/production/microelectronics-tags/?is_active=true")

        self.assertEqual(response.status_code, 200)
        rows = response.data["results"]
        custom_rows = [row for row in rows if row["name"] in {"QC watch", "Urgent"}]
        self.assertEqual([row["name"] for row in custom_rows], ["QC watch", "Urgent"])
        self.assertEqual(custom_rows[0]["color"], "blue")
        self.assertTrue(custom_rows[0]["is_active"])
        self.assertEqual(custom_rows[0]["sort_order"], 10)

    def test_microelectronics_tags_include_logistics_defaults(self):
        response = self.client.get("/api/production/microelectronics-tags/?is_active=true")

        self.assertEqual(response.status_code, 200)
        seeded_tags = {tag["name"]: tag for tag in response.data["results"]}
        self.assertEqual(seeded_tags["Важно"]["color"], "red")
        self.assertEqual(seeded_tags["ИО Солар"]["color"], "purple")
        self.assertEqual(seeded_tags["ИО Технолоджи"]["color"], "green")
        self.assertEqual(seeded_tags["Соларворкс"]["color"], "orange")
        self.assertTrue(all(tag["is_active"] for tag in seeded_tags.values()))

    def test_dispatcher_can_create_microelectronics_order_with_tags(self):
        urgent = MicroelectronicsTag.objects.create(name="Urgent", color="red", sort_order=10)
        qc_watch = MicroelectronicsTag.objects.create(name="QC watch", color="blue", sort_order=20)

        response = self.client.post(
            "/api/production/orders/create_with_lines/",
            {
                "production_area": "microelectronics",
                "production_type": "to_order",
                "microelectronics_tags": [urgent.id, qc_watch.id],
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "2.000",
                        "sale_price": "0.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        order = ProductionOrder.objects.get(pk=response.data["id"])
        self.assertEqual(order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)
        self.assertEqual(
            list(
                order.microelectronics_tags.order_by("sort_order").values_list(
                    "id",
                    flat=True,
                )
            ),
            [urgent.id, qc_watch.id],
        )
        self.assertEqual(response.data["microelectronics_tags"], [urgent.id, qc_watch.id])

    def test_dispatcher_can_update_microelectronics_order_tags_without_changing_lines(self):
        micro_order, micro_line = self._create_microelectronics_order(number="ME-API-TAGS")
        urgent = MicroelectronicsTag.objects.create(name="Urgent", color="red", sort_order=10)
        qc_watch = MicroelectronicsTag.objects.create(name="QC watch", color="blue", sort_order=20)
        micro_order.microelectronics_tags.add(urgent)

        response = self.client.put(
            f"/api/production/orders/{micro_order.id}/update_with_lines/",
            {
                "number": micro_order.number,
                "production_area": "microelectronics",
                "production_type": "to_stock",
                "microelectronics_tags": [qc_watch.id],
                "status": micro_order.status,
                "customer_order_number": "",
                "customer_name": "",
                "pcb_revision": micro_order.pcb_revision,
                "firmware_version": micro_order.firmware_version,
                "defect_notes": micro_order.defect_notes,
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "",
                "lines": [
                    {
                        "line_no": micro_line.line_no,
                        "item": micro_line.item_id,
                        "specification": micro_line.specification_id,
                        "warehouse": micro_line.warehouse_id,
                        "planned_quantity": str(micro_line.planned_quantity),
                        "sale_price": str(micro_line.sale_price),
                        "unit": micro_line.unit_id,
                        "status": micro_line.status,
                        "notes": micro_line.notes,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        micro_order.refresh_from_db()
        self.assertEqual(list(micro_order.microelectronics_tags.values_list("id", flat=True)), [qc_watch.id])
        self.assertEqual(response.data["microelectronics_tags"], [qc_watch.id])

    def test_dispatcher_can_retrieve_order_lines_from_detail(self):
        response = self.client.get(f"/api/production/orders/{self.order.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["lines"][0]["planned_quantity"], "3.000")
        self.assertEqual(response.data["lines"][0]["specification_version"], "v1")

    def test_dispatcher_can_manage_order_files(self):
        upload = SimpleUploadedFile(
            "microelectronics-drawing.pdf",
            b"pdf-content",
            content_type="application/pdf",
        )

        upload_response = self.client.post(
            f"/api/production/orders/{self.order.id}/files/",
            {"files": [upload]},
            format="multipart",
        )

        self.assertEqual(upload_response.status_code, 201)
        self.assertEqual(upload_response.data[0]["original_name"], "microelectronics-drawing.pdf")
        attachment_id = upload_response.data[0]["id"]

        list_response = self.client.get(f"/api/production/orders/{self.order.id}/files/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual([row["id"] for row in list_response.data], [attachment_id])
        self.assertEqual(list_response.data[0]["uploaded_by_username"], self.dispatcher.username)

        delete_response = self.client.delete(
            f"/api/production/orders/{self.order.id}/files/{attachment_id}/"
        )

        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(FileAttachment.objects.filter(id=attachment_id).exists())

    def test_order_line_exposes_cost_sale_price_and_profitability(self):
        self.material.purchase_price = Decimal("25.000")
        self.material.save(update_fields=["purchase_price", "updated_at"])
        self.order_line.sale_price = Decimal("125.000")
        self.order_line.save(update_fields=["sale_price", "updated_at"])

        response = self.client.get(f"/api/production/orders/{self.order.id}/")

        self.assertEqual(response.status_code, 200)
        line = response.data["lines"][0]
        self.assertEqual(line["unit_cost"], "50.000")
        self.assertEqual(line["sale_price"], "125.000")
        self.assertEqual(line["profitability_percent"], "150.000")

    def test_order_list_exposes_dispatcher_summary_fields(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )
        create_tasks_for_order(order=self.order)
        self.order_line.shipped_quantity = Decimal("1.000")
        self.order_line.save(update_fields=["shipped_quantity", "updated_at"])

        response = self.client.get("/api/production/orders/")

        self.assertEqual(response.status_code, 200)
        row = response.data["results"][0]
        self.assertEqual(row["production_area"], "general")
        self.assertEqual(row["pcb_revision"], "")
        self.assertEqual(row["firmware_version"], "")
        self.assertEqual(row["defect_notes"], "")
        self.assertEqual(row["primary_item_name"], self.product.name)
        self.assertEqual(row["primary_unit_symbol"], self.unit.symbol)
        self.assertEqual(row["lines_count"], 1)
        self.assertEqual(row["planned_quantity_total"], "3.000")
        self.assertEqual(row["produced_quantity_total"], "0.000")
        self.assertEqual(row["shipped_quantity_total"], "1.000")
        self.assertEqual(row["availability_status"], "not_checked")
        self.assertEqual(row["tasks_status"], "created")
        self.assertFalse(row["has_shortage"])
        self.assertEqual(row["lines_done_count"], 0)
        self.assertEqual(row["lines_total_count"], 1)
        self.assertEqual(row["lines_readiness_status"], "active")
        self.assertTrue(row["has_unready_lines"])

        detail_response = self.client.get(f"/api/production/orders/{self.order.id}/")
        self.assertEqual(detail_response.status_code, 200)
        self.assertTrue(detail_response.data["has_unready_lines"])

    def _create_microelectronics_order(self, *, number="ME-API-100", planned_quantity=Decimal("4.000")):
        order = ProductionOrder.objects.create(
            number=number,
            author=self.dispatcher,
            production_type=ProductionOrder.ProductionType.TO_STOCK,
            production_area=ProductionOrder.ProductionArea.MICROELECTRONICS,
        )
        line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=planned_quantity,
        )
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=planned_quantity * Decimal("2.000"),
        )
        return order, line

    def test_order_serializers_expose_microelectronics_wip_balances(self):
        micro_order, _line = self._create_microelectronics_order(
            number="ME-API-BAL",
            planned_quantity=Decimal("4.250"),
        )

        general_detail = self.client.get(f"/api/production/orders/{self.order.id}/")
        micro_detail = self.client.get(f"/api/production/orders/{micro_order.id}/")
        micro_list = self.client.get("/api/production/orders/?production_area=microelectronics")

        self.assertEqual(general_detail.status_code, 200)
        self.assertEqual(micro_detail.status_code, 200)
        self.assertEqual(micro_list.status_code, 200)
        self.assertEqual(general_detail.data["wip_balances"], {})
        self.assertEqual(micro_detail.data["wip_balances"]["plan"], "4.250")
        self.assertEqual(micro_detail.data["wip_balances"]["smt"], "0.000")
        row = next(row for row in micro_list.data["results"] if row["id"] == micro_order.id)
        self.assertEqual(row["wip_balances"]["plan"], "4.250")

    def test_dispatcher_can_delete_started_microelectronics_order(self):
        micro_order, _line = self._create_microelectronics_order(number="ME-API-DELETE")
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)

        response = self.client.delete(f"/api/production/orders/{micro_order.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(ProductionOrder.objects.filter(id=micro_order.id).exists())
        self.assertFalse(
            MicroelectronicsWipMovement.objects.filter(order_id=micro_order.id).exists()
        )

    def test_deleting_started_microelectronics_order_releases_open_reserve(self):
        micro_order, _line = self._create_microelectronics_order(number="ME-API-DELETE-RESERVE")
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)

        reserved_balance = StockBalance.objects.get(
            warehouse=self.main_warehouse,
            item=self.material,
        )
        self.assertEqual(reserved_balance.quantity_reserved, Decimal("8.000"))

        response = self.client.delete(f"/api/production/orders/{micro_order.id}/")

        self.assertEqual(response.status_code, 204)
        reserved_balance.refresh_from_db()
        self.assertEqual(reserved_balance.quantity_reserved, Decimal("0.000"))
        self.assertFalse(
            StockReservation.objects.filter(production_order_id=micro_order.id).exists()
        )
        self.assertTrue(
            InventoryMovement.objects.filter(
                warehouse=self.main_warehouse,
                item=self.material,
                movement_type=InventoryMovement.MovementType.CANCEL_RESERVE,
                quantity=Decimal("8.000"),
            ).exists()
        )

    def test_dispatcher_can_start_and_transfer_microelectronics_wip(self):
        micro_order, _line = self._create_microelectronics_order()

        start_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_start/",
            {"target_stage": "smt", "comment": "start SMT"},
            format="json",
        )
        transfer_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {
                "source_stage": "smt",
                "target_stage": "ready_for_stock",
                "quantity": "1.250",
                "comment": "passed QC",
            },
            format="json",
        )

        self.assertEqual(start_response.status_code, 200)
        self.assertEqual(start_response.data["status"], "in_work")
        self.assertEqual(start_response.data["wip_balances"]["plan"], "0.000")
        self.assertEqual(start_response.data["wip_balances"]["smt"], "4.000")
        self.assertEqual(transfer_response.status_code, 200)
        self.assertEqual(transfer_response.data["wip_balances"]["smt"], "2.750")
        self.assertEqual(transfer_response.data["wip_balances"]["ready_for_stock"], "1.250")

    def test_microelectronics_order_responses_expose_open_material_reserve_state(self):
        micro_order, _line = self._create_microelectronics_order(number="ME-API-RESERVE-VISIBLE")

        before_response = self.client.get(f"/api/production/orders/{micro_order.id}/")
        start_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_start/",
            {"target_stage": "smt"},
            format="json",
        )
        list_response = self.client.get("/api/production/orders/?production_area=microelectronics")

        self.assertEqual(before_response.status_code, 200)
        self.assertFalse(before_response.data["has_open_material_reservations"])
        self.assertEqual(before_response.data["open_material_reservations_count"], 0)
        self.assertEqual(start_response.status_code, 200)
        self.assertTrue(start_response.data["has_open_material_reservations"])
        self.assertEqual(start_response.data["open_material_reservations_count"], 1)
        row = next(row for row in list_response.data["results"] if row["id"] == micro_order.id)
        self.assertTrue(row["has_open_material_reservations"])
        self.assertEqual(row["open_material_reservations_count"], 1)

    def test_dispatcher_can_view_microelectronics_material_requirements_without_updating_status(self):
        micro_order, _line = self._create_microelectronics_order(number="ME-API-MATERIALS")
        micro_order.availability_status = ProductionOrder.AvailabilityStatus.NOT_CHECKED
        micro_order.availability_checked_at = None
        micro_order.save(update_fields=["availability_status", "availability_checked_at", "updated_at"])
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)

        response = self.client.get(
            f"/api/production/orders/{micro_order.id}/material_requirements/"
        )

        self.assertEqual(response.status_code, 200)
        requirement = response.data["lines"][0]["required"][0]
        self.assertEqual(requirement["item_id"], self.material.id)
        self.assertEqual(requirement["needed_quantity"], Decimal("8.000"))
        self.assertEqual(requirement["reserved_for_order_quantity"], Decimal("8.000"))
        micro_order.refresh_from_db()
        self.assertEqual(micro_order.availability_status, ProductionOrder.AvailabilityStatus.NOT_CHECKED)
        self.assertIsNone(micro_order.availability_checked_at)

    def test_dispatcher_can_view_microelectronics_wip_history_comments(self):
        micro_order, _line = self._create_microelectronics_order(number="ME-API-HIST")
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)
        transfer_microelectronics_wip(
            micro_order,
            source_stage="smt",
            target_stage="qc",
            quantity=Decimal("2.000"),
            actor=self.dispatcher,
        )
        transfer_microelectronics_wip(
            micro_order,
            source_stage="qc",
            target_stage="rework",
            quantity=Decimal("1.000"),
            actor=self.dispatcher,
            comment="bad joint under U12",
        )

        response = self.client.get(
            f"/api/production/orders/{micro_order.id}/microelectronics_history/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 3)
        rework_row = response.data[2]
        self.assertEqual(rework_row["order"], micro_order.id)
        self.assertEqual(rework_row["order_line_no"], 10)
        self.assertEqual(rework_row["item_name"], self.product.name)
        self.assertEqual(rework_row["source_stage"], "qc")
        self.assertEqual(rework_row["target_stage"], "rework")
        self.assertEqual(rework_row["quantity"], "1.000")
        self.assertEqual(rework_row["comment"], "bad joint under U12")
        self.assertEqual(rework_row["defect_reason"], "bad joint under U12")
        self.assertEqual(rework_row["actor_username"], self.dispatcher.username)
        self.assertEqual(rework_row["actor_full_name"], self.dispatcher.full_name)

    def test_microelectronics_stage_transfer_assigns_responsible_employees(self):
        assembler_one = User.objects.create_user(
            username="assembler-one",
            password="password",
            role=User.ROLE_EMPLOYEE,
            full_name="Assembler One",
        )
        assembler_two = User.objects.create_user(
            username="assembler-two",
            password="password",
            role=User.ROLE_EMPLOYEE,
            full_name="Assembler Two",
        )
        assignments_model = django_apps.get_model("production", "MicroelectronicsStageAssignment")
        micro_order, _line = self._create_microelectronics_order(number="ME-API-ASSIGN")

        start_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_start/",
            {
                "target_stage": "smt",
                "comment": "start SMT",
                "assignees": [assembler_one.id, assembler_two.id],
            },
            format="json",
        )
        transfer_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {
                "source_stage": "smt",
                "target_stage": "qc",
                "quantity": "1.500",
                "comment": "AOI ready",
                "assignees": [assembler_two.id],
            },
            format="json",
        )
        history_response = self.client.get(
            f"/api/production/orders/{micro_order.id}/microelectronics_history/"
        )

        self.assertEqual(start_response.status_code, 200)
        self.assertEqual(transfer_response.status_code, 200)
        smt_assignments = transfer_response.data["wip_assignments"]["smt"]
        qc_assignments = transfer_response.data["wip_assignments"]["qc"]
        self.assertEqual(smt_assignments[0]["quantity"], "2.500")
        self.assertEqual(
            [assignee["full_name"] for assignee in smt_assignments[0]["assignees"]],
            ["Assembler One", "Assembler Two"],
        )
        self.assertEqual(qc_assignments[0]["quantity"], "1.500")
        self.assertEqual(
            [assignee["full_name"] for assignee in qc_assignments[0]["assignees"]],
            ["Assembler Two"],
        )
        self.assertEqual(
            assignments_model.objects.filter(order=micro_order, status="active").count(),
            2,
        )
        transfer_history_row = history_response.data[1]
        self.assertEqual(
            [assignee["full_name"] for assignee in transfer_history_row["assignees"]],
            ["Assembler Two"],
        )

    def test_employee_can_work_microelectronics_queue_only(self):
        employee = User.objects.create_user(
            username="employee-microelectronics-api",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_microelectronics_access(
            employee,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.OWN,
        )
        micro_order, _line = self._create_microelectronics_order(number="ME-API-EMP")
        start_microelectronics_batch(
            micro_order,
            target_stage="smt",
            actor=self.dispatcher,
            assignees=[employee],
        )
        self.client.force_authenticate(user=employee)

        list_response = self.client.get("/api/production/orders/?production_area=microelectronics")
        detail_response = self.client.get(f"/api/production/orders/{micro_order.id}/")
        transfer_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {
                "source_stage": "smt",
                "target_stage": "qc",
                "quantity": "1.000",
            },
            format="json",
        )
        general_detail_response = self.client.get(f"/api/production/orders/{self.order.id}/")
        start_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_start/",
            {"target_stage": "smt"},
            format="json",
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual([row["id"] for row in list_response.data["results"]], [micro_order.id])
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(transfer_response.status_code, 200)
        self.assertEqual(transfer_response.data["wip_balances"]["qc"], "1.000")
        self.assertEqual(general_detail_response.status_code, 404)
        self.assertEqual(start_response.status_code, 403)

    def test_dispatcher_can_receive_microelectronics_ready_quantity(self):
        micro_order, line = self._create_microelectronics_order()
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)
        transfer_microelectronics_wip(
            micro_order,
            source_stage="smt",
            target_stage="ready_for_stock",
            quantity=Decimal("2.000"),
            actor=self.dispatcher,
            comment="ready",
        )

        response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_receive/",
            {"quantity": "1.000", "comment": "receipt"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        line.refresh_from_db()
        self.assertEqual(line.produced_quantity, Decimal("1.000"))
        self.assertEqual(response.data["lines"][0]["produced_quantity"], "1.000")
        self.assertEqual(response.data["wip_balances"]["ready_for_stock"], "1.000")

    def test_microelectronics_defect_report_endpoint_returns_rework_and_scrap_rows(self):
        micro_order, _line = self._create_microelectronics_order()
        self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_start/",
            {"target_stage": "smt"},
            format="json",
        )
        self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {
                "source_stage": "smt",
                "target_stage": "qc",
                "quantity": "2.000",
            },
            format="json",
        )
        self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {
                "source_stage": "qc",
                "target_stage": "rework",
                "quantity": "1.000",
                "comment": "bad joint",
            },
            format="json",
        )
        self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_transfer/",
            {
                "source_stage": "rework",
                "target_stage": "qc",
                "quantity": "1.000",
            },
            format="json",
        )
        scrap_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_scrap/",
            {
                "source_stage": "qc",
                "quantity": "0.500",
                "reason": "pad lifted",
            },
            format="json",
        )

        response = self.client.get("/api/production/orders/microelectronics_defects/")

        self.assertEqual(scrap_response.status_code, 200)
        self.assertEqual(scrap_response.data["wip_balances"]["scrap"], "0.500")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        row = response.data[0]
        self.assertEqual(row["order_id"], micro_order.id)
        self.assertEqual(row["rework_quantity"], Decimal("1.000"))
        self.assertEqual(row["scrap_quantity"], Decimal("0.500"))
        self.assertEqual(row["latest_defect_reason"], "pad lifted")

    def test_cancelled_tasks_do_not_make_order_task_status_mixed(self):
        second_operation = Operation.objects.create(code="API-QC", name="Quality control")
        RoutingStep.objects.create(
            specification=self.specification,
            step_no=20,
            operation=second_operation,
        )
        tasks = create_tasks_for_order(order=self.order)
        tasks[0].status = ProductionTask.Status.CANCELLED
        tasks[0].save(update_fields=["status", "updated_at"])

        list_response = self.client.get("/api/production/orders/")
        detail_response = self.client.get(f"/api/production/orders/{self.order.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(list_response.data["results"][0]["tasks_status"], "created")
        self.assertEqual(detail_response.data["tasks_status"], "created")

    def test_order_list_does_not_run_full_availability_analysis(self):
        with patch("apps.production.serializers.analyze_order_availability") as analyze:
            response = self.client.get("/api/production/orders/")

        self.assertEqual(response.status_code, 200)
        analyze.assert_not_called()

    def test_analyze_persists_availability_summary_for_fast_list(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )

        analyze_response = self.client.post(f"/api/production/orders/{self.order.id}/analyze/")
        self.order.refresh_from_db()
        list_response = self.client.get("/api/production/orders/")

        self.assertEqual(analyze_response.status_code, 200)
        self.assertEqual(self.order.availability_status, "shortage")
        self.assertIsNotNone(self.order.availability_checked_at)
        row = list_response.data["results"][0]
        self.assertEqual(row["availability_status"], "shortage")
        self.assertTrue(row["has_shortage"])
        self.assertIsNotNone(row["availability_checked_at"])

    def test_order_detail_reuses_availability_analysis_for_shortage_fields(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )

        with patch(
            "apps.production.serializers.analyze_order_availability",
            wraps=analyze_order_availability,
        ) as analyze:
            response = self.client.get(f"/api/production/orders/{self.order.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["availability_status"], "shortage")
        self.assertTrue(response.data["has_shortage"])
        self.assertEqual(analyze.call_count, 1)

    def test_order_serializer_exposes_source_traceability(self):
        child = ProductionOrder.objects.create(
            number="MO-API-SOURCE-CHILD",
            production_type=ProductionOrder.ProductionType.TO_STOCK,
            source_order=self.order,
            source_order_line=self.order_line,
            source_component=self.material,
            source_shortage_quantity=Decimal("6.000"),
            author=self.dispatcher,
        )

        response = self.client.get(f"/api/production/orders/{child.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["source_order"], self.order.id)
        self.assertEqual(response.data["source_order_number"], self.order.number)
        self.assertEqual(response.data["source_order_line"], self.order_line.id)
        self.assertEqual(response.data["source_component"], self.material.id)
        self.assertEqual(response.data["source_component_name"], self.material.name)
        self.assertEqual(response.data["source_shortage_quantity"], "6.000")

    def test_dispatcher_can_list_sub_productions_for_order(self):
        other_order = ProductionOrder.objects.create(number="MO-API-OTHER", author=self.dispatcher)
        child = ProductionOrder.objects.create(
            number="PP-MO-API-100-01",
            production_type=ProductionOrder.ProductionType.TO_STOCK,
            source_order=self.order,
            source_order_line=self.order_line,
            source_component=self.material,
            source_shortage_quantity=Decimal("6.000"),
            author=self.dispatcher,
        )
        ProductionOrder.objects.create(
            number="PP-MO-API-OTHER-01",
            production_type=ProductionOrder.ProductionType.TO_STOCK,
            source_order=other_order,
            source_component=self.material,
            source_shortage_quantity=Decimal("2.000"),
            author=self.dispatcher,
        )

        response = self.client.get(f"/api/production/orders/{self.order.id}/sub_productions/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data], [child.id])
        self.assertEqual(response.data[0]["source_order"], self.order.id)
        self.assertEqual(response.data[0]["source_order_line"], self.order_line.id)
        self.assertEqual(response.data[0]["source_order_line_no"], self.order_line.line_no)
        self.assertEqual(response.data[0]["source_component"], self.material.id)
        self.assertNotIn("lines", response.data[0])

    def _create_soft_reserved_component_for_sub_production(self):
        component = Item.objects.create(
            sku="SUB-API-SOFT",
            name="Soft reserved API sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
            minimum_production_quantity=Decimal("10.000"),
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-API-SOFT-V1",
            product=component,
            version="v1",
            is_active=True,
        )
        RoutingStep.objects.create(
            specification=component_specification,
            step_no=10,
            operation=self.operation,
        )
        self.specification.lines.create(
            line_no=20,
            component=component,
            quantity=Decimal("1.000"),
            component_type="semi_finished",
        )
        return component, component_specification

    def test_dispatcher_can_create_stock_production_from_shortage(self):
        component = Item.objects.create(
            sku="SUB-API-100",
            name="API sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
            minimum_production_quantity=Decimal("10.000"),
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-API-100-V1",
            product=component,
            version="v1",
            is_active=True,
        )
        RoutingStep.objects.create(
            specification=component_specification,
            step_no=10,
            operation=self.operation,
        )
        self.specification.lines.create(
            line_no=20,
            component=component,
            quantity=Decimal("1.000"),
            component_type="semi_finished",
        )

        response = self.client.post(
            f"/api/production/orders/{self.order.id}/create_sub_production/",
            {
                "source_order_line": self.order_line.id,
                "component": component.id,
                "specification": component_specification.id,
                "warehouse": self.production_warehouse.id,
                "shortage_quantity": "3.000",
                "planned_quantity": "12.000",
                "notes": "Stock batch for parent shortage",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["production_type"], "to_stock")
        self.assertEqual(response.data["source_order"], self.order.id)
        self.assertEqual(response.data["source_order_line"], self.order_line.id)
        self.assertEqual(response.data["source_component"], component.id)
        self.assertEqual(response.data["source_shortage_quantity"], "3.000")
        self.assertEqual(response.data["lines"][0]["planned_quantity"], "12.000")

    def test_dispatcher_can_create_sub_production_after_soft_reserve(self):
        component, component_specification = self._create_soft_reserved_component_for_sub_production()
        self.client.post(f"/api/production/order-lines/{self.order_line.id}/reserve/")

        response = self.client.post(
            f"/api/production/orders/{self.order.id}/create_sub_production/",
            {
                "source_order_line": self.order_line.id,
                "component": component.id,
                "specification": component_specification.id,
                "warehouse": self.production_warehouse.id,
                "shortage_quantity": "3.000",
                "planned_quantity": "12.000",
                "notes": "Stock batch after soft reserve",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["production_type"], "to_stock")
        self.assertEqual(response.data["source_shortage_quantity"], "3.000")

    def test_dispatcher_cannot_create_sub_production_above_physical_shortage_after_soft_reserve(self):
        component, component_specification = self._create_soft_reserved_component_for_sub_production()
        self.client.post(f"/api/production/order-lines/{self.order_line.id}/reserve/")

        response = self.client.post(
            f"/api/production/orders/{self.order.id}/create_sub_production/",
            {
                "source_order_line": self.order_line.id,
                "component": component.id,
                "specification": component_specification.id,
                "warehouse": self.production_warehouse.id,
                "shortage_quantity": "4.000",
                "planned_quantity": "12.000",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("shortage_quantity", response.data)

    def test_dispatcher_cannot_create_sub_production_for_component_outside_bom(self):
        component = Item.objects.create(
            sku="SUB-API-OUTSIDE",
            name="Outside API sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-API-OUTSIDE-V1",
            product=component,
            version="v1",
            is_active=True,
        )

        response = self.client.post(
            f"/api/production/orders/{self.order.id}/create_sub_production/",
            {
                "source_order_line": self.order_line.id,
                "component": component.id,
                "specification": component_specification.id,
                "warehouse": self.production_warehouse.id,
                "shortage_quantity": "1.000",
                "planned_quantity": "1.000",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("component", response.data)

    def test_dispatcher_cannot_create_sub_production_above_remaining_shortage(self):
        component = Item.objects.create(
            sku="SUB-API-LIMIT",
            name="Limited API sub assembly",
            item_type=Item.ItemType.SEMI_FINISHED,
            category=self.product_category,
            base_unit=self.unit,
        )
        component_specification = Specification.objects.create(
            code="BOM-SUB-API-LIMIT-V1",
            product=component,
            version="v1",
            is_active=True,
        )
        self.specification.lines.create(
            line_no=20,
            component=component,
            quantity=Decimal("1.000"),
            component_type="semi_finished",
        )
        receive_stock(
            warehouse=self.production_warehouse,
            item=component,
            quantity=Decimal("1.000"),
        )

        response = self.client.post(
            f"/api/production/orders/{self.order.id}/create_sub_production/",
            {
                "source_order_line": self.order_line.id,
                "component": component.id,
                "specification": component_specification.id,
                "warehouse": self.production_warehouse.id,
                "shortage_quantity": "3.000",
                "planned_quantity": "3.000",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("shortage_quantity", response.data)

    def test_dispatcher_can_create_order_with_lines_atomically(self):
        response = self.client.post(
            "/api/production/orders/create_with_lines/",
            {
                "number": "MO-API-NEW",
                "customer_order_number": "CO-1",
                "customer_name": "Customer",
                "company": "ИО Технолоджи",
                "delivery": "ТК Деловые Линии",
                "responsible": "Иван Иванов",
                "packaging": "Короб 40x30",
                "status": "new",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "from api",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "2.000",
                        "sale_price": "125.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        order = ProductionOrder.objects.get(number="MO-API-NEW")
        self.assertEqual(order.lines.count(), 1)
        self.assertEqual(order.company, "ИО Технолоджи")
        self.assertEqual(order.delivery, "ТК Деловые Линии")
        self.assertEqual(order.responsible, "Иван Иванов")
        self.assertEqual(order.packaging, "Короб 40x30")
        self.assertEqual(response.data["company"], "ИО Технолоджи")
        self.assertEqual(response.data["delivery"], "ТК Деловые Линии")
        self.assertEqual(response.data["responsible"], "Иван Иванов")
        self.assertEqual(response.data["packaging"], "Короб 40x30")
        self.assertEqual(order.lines.get().planned_quantity, Decimal("2.000"))
        self.assertEqual(order.lines.get().sale_price, Decimal("125.000"))
        self.assertEqual(order.lines.get().status, ProductionOrderLine.Status.NEW)

    def test_dispatcher_can_create_microelectronics_order_with_metadata(self):
        response = self.client.post(
            "/api/production/orders/create_with_lines/",
            {
                "number": "MO-API-MICRO-NEW",
                "customer_order_number": "CO-MICRO",
                "customer_name": "Electronics customer",
                "status": "new",
                "production_type": "to_order",
                "production_area": "microelectronics",
                "pcb_revision": "PCB-A2",
                "firmware_version": "FW-1.4.0",
                "defect_notes": "AOI recheck required",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "2.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        order = ProductionOrder.objects.get(number="MO-API-MICRO-NEW")
        self.assertEqual(order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)
        self.assertEqual(order.production_type, ProductionOrder.ProductionType.TO_STOCK)
        self.assertEqual(order.pcb_revision, "PCB-A2")
        self.assertEqual(order.firmware_version, "FW-1.4.0")
        self.assertEqual(order.defect_notes, "AOI recheck required")
        self.assertEqual(response.data["production_area"], "microelectronics")
        self.assertEqual(response.data["production_type"], "to_stock")
        self.assertEqual(response.data["pcb_revision"], "PCB-A2")
        self.assertEqual(response.data["firmware_version"], "FW-1.4.0")
        self.assertEqual(response.data["defect_notes"], "AOI recheck required")

    def test_dispatcher_can_create_microelectronics_order_without_manual_number(self):
        ProductionOrder.objects.create(number="МЭ-0001", author=self.dispatcher)
        ProductionOrder.objects.create(number="МЭ-DRAFT", author=self.dispatcher)

        response = self.client.post(
            "/api/production/orders/create_with_lines/",
            {
                "customer_order_number": "",
                "customer_name": "",
                "status": "new",
                "production_type": "to_stock",
                "production_area": "microelectronics",
                "pcb_revision": "PCB-A2",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "2.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["number"], "МЭ-0002")
        order = ProductionOrder.objects.get(number="МЭ-0002")
        self.assertEqual(order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)
        self.assertEqual(order.production_type, ProductionOrder.ProductionType.TO_STOCK)

    def test_dispatcher_can_create_mixed_order_with_material_line_without_specification(self):
        response = self.client.post(
            "/api/production/orders/create_with_lines/",
            {
                "number": "MO-API-MIXED",
                "customer_order_number": "CO-MIXED",
                "customer_name": "Mixed customer",
                "status": "new",
                "production_type": "to_order",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "2.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    },
                    {
                        "line_no": 20,
                        "item": self.material.id,
                        "specification": None,
                        "warehouse": self.main_warehouse.id,
                        "planned_quantity": "5.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "spare material",
                    },
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        order = ProductionOrder.objects.get(number="MO-API-MIXED")
        material_line = order.lines.get(line_no=20)
        self.assertIsNone(material_line.specification)
        self.assertEqual(material_line.item, self.material)

    def test_dispatcher_cannot_create_product_line_without_specification(self):
        response = self.client.post(
            "/api/production/orders/create_with_lines/",
            {
                "number": "MO-API-NO-SPEC",
                "customer_order_number": "",
                "customer_name": "",
                "status": "new",
                "production_type": "to_order",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": None,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "2.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("lines", response.data)

    def test_create_order_with_lines_rolls_back_invalid_lines(self):
        response = self.client.post(
            "/api/production/orders/create_with_lines/",
            {
                "number": "MO-API-BAD",
                "customer_order_number": "",
                "customer_name": "",
                "status": "new",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "0.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(ProductionOrder.objects.filter(number="MO-API-BAD").exists())

    def test_dispatcher_can_update_order_with_lines_atomically(self):
        response = self.client.put(
            f"/api/production/orders/{self.order.id}/update_with_lines/",
            {
                "number": "MO-API-100-EDIT",
                "customer_order_number": "CO-EDIT",
                "customer_name": "Edited customer",
                "company": "ИО Солар",
                "delivery": "Самовывоз",
                "responsible": "Петр Петров",
                "packaging": "Паллет",
                "status": "new",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "edited",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "5.000",
                        "unit": self.unit.id,
                        "status": "assigned",
                        "notes": "edited line",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.number, "MO-API-100-EDIT")
        self.assertEqual(self.order.customer_name, "Edited customer")
        self.assertEqual(self.order.company, "ИО Солар")
        self.assertEqual(self.order.delivery, "Самовывоз")
        self.assertEqual(self.order.responsible, "Петр Петров")
        self.assertEqual(self.order.packaging, "Паллет")
        self.assertEqual(self.order.lines.count(), 1)
        line = self.order.lines.get()
        self.assertEqual(line.planned_quantity, Decimal("5.000"))
        self.assertEqual(line.status, ProductionOrderLine.Status.ASSIGNED)

    def test_user_without_delete_access_cannot_delete_production_order_line(self):
        sales = User.objects.create_user(
            username="sales-no-line-delete",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_production_access(
            sales,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=False,
        )
        self.client.force_authenticate(user=sales)

        response = self.client.delete(f"/api/production/order-lines/{self.order_line.id}/")

        self.assertEqual(response.status_code, 403)
        self.assertTrue(ProductionOrderLine.objects.filter(id=self.order_line.id).exists())

    def test_user_without_delete_access_cannot_remove_line_through_order_update(self):
        second_line = ProductionOrderLine.objects.create(
            order=self.order,
            line_no=20,
            item=self.product,
            specification=self.specification,
            warehouse=self.production_warehouse,
            planned_quantity=Decimal("2.000"),
        )
        sales = User.objects.create_user(
            username="sales-no-update-line-delete",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_production_access(
            sales,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=False,
        )
        self.client.force_authenticate(user=sales)

        response = self.client.put(
            f"/api/production/orders/{self.order.id}/update_with_lines/",
            {
                "number": self.order.number,
                "customer_order_number": self.order.customer_order_number,
                "customer_name": self.order.customer_name,
                "status": self.order.status,
                "production_type": self.order.production_type,
                "production_area": self.order.production_area,
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": self.order.notes,
                "lines": [
                    {
                        "line_no": self.order_line.line_no,
                        "item": self.order_line.item_id,
                        "specification": self.order_line.specification_id,
                        "warehouse": self.order_line.warehouse_id,
                        "planned_quantity": self.order_line.planned_quantity,
                        "unit": self.order_line.unit_id,
                        "status": self.order_line.status,
                        "notes": self.order_line.notes,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(ProductionOrderLine.objects.filter(id=second_line.id).exists())

    def test_dispatcher_can_update_microelectronics_metadata_and_type_is_stock(self):
        response = self.client.put(
            f"/api/production/orders/{self.order.id}/update_with_lines/",
            {
                "number": self.order.number,
                "customer_order_number": self.order.customer_order_number,
                "customer_name": self.order.customer_name,
                "status": self.order.status,
                "production_type": "to_order",
                "production_area": "microelectronics",
                "pcb_revision": "PCB-B1",
                "firmware_version": "FW-2.0.0",
                "defect_notes": "Burn-in failed once",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": self.order.notes,
                "lines": [
                    {
                        "line_no": self.order_line.line_no,
                        "item": self.order_line.item_id,
                        "specification": self.order_line.specification_id,
                        "warehouse": self.order_line.warehouse_id,
                        "planned_quantity": "3.000",
                        "unit": self.order_line.unit_id,
                        "status": self.order_line.status,
                        "notes": self.order_line.notes,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)
        self.assertEqual(self.order.production_type, ProductionOrder.ProductionType.TO_STOCK)
        self.assertEqual(self.order.pcb_revision, "PCB-B1")
        self.assertEqual(self.order.firmware_version, "FW-2.0.0")
        self.assertEqual(self.order.defect_notes, "Burn-in failed once")
        self.assertEqual(response.data["production_type"], "to_stock")

    def test_dispatcher_cannot_change_started_microelectronics_lines(self):
        micro_order, micro_line = self._create_microelectronics_order(number="ME-API-LOCK")
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)

        response = self.client.put(
            f"/api/production/orders/{micro_order.id}/update_with_lines/",
            {
                "number": micro_order.number,
                "customer_order_number": micro_order.customer_order_number,
                "customer_name": micro_order.customer_name,
                "status": micro_order.status,
                "production_type": micro_order.production_type,
                "production_area": micro_order.production_area,
                "pcb_revision": "PCB-C1",
                "firmware_version": "FW-3.0.0",
                "defect_notes": micro_order.defect_notes,
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": micro_order.notes,
                "lines": [
                    {
                        "line_no": micro_line.line_no,
                        "item": micro_line.item_id,
                        "specification": micro_line.specification_id,
                        "warehouse": micro_line.warehouse_id,
                        "planned_quantity": "5.000",
                        "unit": micro_line.unit_id,
                        "status": micro_line.status,
                        "notes": micro_line.notes,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("lines", response.data)
        micro_line.refresh_from_db()
        self.assertEqual(micro_line.planned_quantity, Decimal("4.000"))

    def test_dispatcher_cannot_reclassify_started_microelectronics_order(self):
        micro_order, micro_line = self._create_microelectronics_order(number="ME-API-AREA-LOCK")
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)
        micro_order.refresh_from_db()
        micro_line.refresh_from_db()

        response = self.client.put(
            f"/api/production/orders/{micro_order.id}/update_with_lines/",
            {
                "number": micro_order.number,
                "customer_order_number": micro_order.customer_order_number,
                "customer_name": micro_order.customer_name,
                "status": micro_order.status,
                "production_type": micro_order.production_type,
                "production_area": "general",
                "pcb_revision": micro_order.pcb_revision,
                "firmware_version": micro_order.firmware_version,
                "defect_notes": micro_order.defect_notes,
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": micro_order.notes,
                "lines": [
                    {
                        "line_no": micro_line.line_no,
                        "item": micro_line.item_id,
                        "specification": micro_line.specification_id,
                        "warehouse": micro_line.warehouse_id,
                        "planned_quantity": "4.000",
                        "unit": micro_line.unit_id,
                        "status": micro_line.status,
                        "notes": micro_line.notes,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("production_area", response.data)
        micro_order.refresh_from_db()
        self.assertEqual(micro_order.production_area, ProductionOrder.ProductionArea.MICROELECTRONICS)

    def test_updating_order_header_preserves_lines_reservations_and_availability(self):
        self.order.availability_status = ProductionOrder.AvailabilityStatus.SHORTAGE
        self.order.availability_checked_at = timezone.now()
        self.order.save(update_fields=["availability_status", "availability_checked_at", "updated_at"])
        self.order_line.status = ProductionOrderLine.Status.DONE
        self.order_line.save(update_fields=["status", "updated_at"])
        reservation = StockReservation.objects.create(
            warehouse=self.production_warehouse,
            item=self.product,
            quantity=Decimal("3.000"),
            production_order=self.order,
            production_order_line=self.order_line,
        )

        response = self.client.put(
            f"/api/production/orders/{self.order.id}/update_with_lines/",
            {
                "number": self.order.number,
                "customer_order_number": self.order.customer_order_number,
                "customer_name": self.order.customer_name,
                "status": self.order.status,
                "production_type": self.order.production_type,
                "planned_start_at": None,
                "planned_finish_at": "2026-05-30T12:00:00",
                "notes": self.order.notes,
                "lines": [
                    {
                        "line_no": self.order_line.line_no,
                        "item": self.order_line.item_id,
                        "specification": self.order_line.specification_id,
                        "warehouse": self.order_line.warehouse_id,
                        "planned_quantity": "3.000",
                        "unit": self.order_line.unit_id,
                        "status": self.order_line.status,
                        "notes": self.order_line.notes,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        reservation.refresh_from_db()
        self.order_line.refresh_from_db()
        self.assertEqual(self.order.availability_status, ProductionOrder.AvailabilityStatus.SHORTAGE)
        self.assertIsNotNone(self.order.availability_checked_at)
        self.assertEqual(self.order.lines.get().id, self.order_line.id)
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(reservation.production_order_line_id, self.order_line.id)

    def test_update_order_with_lines_rolls_back_invalid_lines(self):
        response = self.client.put(
            f"/api/production/orders/{self.order.id}/update_with_lines/",
            {
                "number": "MO-API-100-BAD",
                "customer_order_number": "",
                "customer_name": "Bad customer",
                "status": "new",
                "planned_start_at": None,
                "planned_finish_at": None,
                "notes": "",
                "lines": [
                    {
                        "line_no": 10,
                        "item": self.product.id,
                        "specification": self.specification.id,
                        "warehouse": self.production_warehouse.id,
                        "planned_quantity": "0.000",
                        "unit": self.unit.id,
                        "status": "new",
                        "notes": "",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.order.refresh_from_db()
        self.order_line.refresh_from_db()
        self.assertEqual(self.order.number, "MO-API-100")
        self.assertEqual(self.order_line.planned_quantity, Decimal("3.000"))

    def test_dispatcher_can_analyze_order_and_generate_tasks(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("4.000"),
        )

        analyze_response = self.client.post(f"/api/production/orders/{self.order.id}/analyze/")
        tasks_response = self.client.post(
            f"/api/production/orders/{self.order.id}/generate_tasks/"
        )

        self.assertEqual(analyze_response.status_code, 200)
        self.assertEqual(
            analyze_response.data["lines"][0]["required"][0]["needed_quantity"],
            Decimal("6.000"),
        )
        self.assertEqual(tasks_response.status_code, 200)
        self.assertEqual(tasks_response.data["created"], 1)

    def test_dispatcher_status_actions_keep_order_manual(self):
        self.order_line.status = ProductionOrderLine.Status.DONE
        self.order_line.save(update_fields=["status", "updated_at"])

        list_response = self.client.get("/api/production/orders/")
        self.assertEqual(list_response.data["results"][0]["lines_readiness_status"], "done")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, ProductionOrder.Status.NEW)

        missing_places_response = self.client.post(f"/api/production/orders/{self.order.id}/mark_ready/")
        self.assertEqual(missing_places_response.status_code, 400)
        self.assertEqual(missing_places_response.data["detail"], "Укажите количество мест.")

        ready_response = self.client.post(
            f"/api/production/orders/{self.order.id}/mark_ready/",
            {"places_count": 3},
            format="json",
        )
        self.assertEqual(ready_response.status_code, 200)
        self.assertEqual(ready_response.data["status"], "ready")
        self.assertEqual(ready_response.data["places_count"], 3)

        ship_response = self.client.post(f"/api/production/orders/{self.order.id}/ship/")
        self.assertEqual(ship_response.status_code, 200)
        self.assertEqual(ship_response.data["status"], "shipped")

    def test_standard_ready_actions_reject_microelectronics_orders(self):
        micro_order, micro_line = self._create_microelectronics_order(number="ME-API-READY")
        micro_line.status = ProductionOrderLine.Status.DONE
        micro_line.save(update_fields=["status", "updated_at"])
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("8.000"),
        )

        order_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/mark_ready/",
            {"places_count": 1},
            format="json",
        )
        line_response = self.client.post(
            f"/api/production/order-lines/{micro_line.id}/mark_ready/",
            {"places_count": 1},
            format="json",
        )

        self.assertEqual(order_response.status_code, 400)
        self.assertEqual(line_response.status_code, 400)
        self.assertIn("microelectronics", order_response.data["detail"])
        self.assertIn("microelectronics", line_response.data["detail"])

    def test_standard_reverse_ready_actions_reject_microelectronics_orders(self):
        micro_order, micro_line = self._create_microelectronics_order(number="ME-API-REVERSE")
        start_microelectronics_batch(micro_order, target_stage="smt", actor=self.dispatcher)
        transfer_microelectronics_wip(
            micro_order,
            source_stage="smt",
            target_stage="ready_for_stock",
            quantity=Decimal("1.000"),
            actor=self.dispatcher,
            comment="ready",
        )
        receive_response = self.client.post(
            f"/api/production/orders/{micro_order.id}/microelectronics_receive/",
            {"quantity": "1.000"},
            format="json",
        )

        preview_response = self.client.post(
            f"/api/production/order-lines/{micro_line.id}/reverse_ready_preview/",
            {},
            format="json",
        )
        reverse_response = self.client.post(
            f"/api/production/order-lines/{micro_line.id}/reverse_ready/",
            {},
            format="json",
        )

        self.assertEqual(receive_response.status_code, 200)
        self.assertEqual(preview_response.status_code, 400)
        self.assertEqual(reverse_response.status_code, 400)
        self.assertIn("microelectronics", preview_response.data["detail"])
        self.assertIn("microelectronics", reverse_response.data["detail"])

    def test_dispatcher_can_change_line_status(self):
        response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/status/",
            {"status": "done"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.order_line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.DONE)
        self.assertEqual(self.order.status, ProductionOrder.Status.NEW)

    def test_dispatcher_can_run_line_workflow_actions(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("6.000"),
        )

        reserve_response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/reserve/"
        )
        tasks_response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/generate_tasks/"
        )
        missing_places_response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/mark_ready/"
        )
        ready_response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/mark_ready/",
            {"places_count": 2},
            format="json",
        )

        self.assertEqual(reserve_response.status_code, 200)
        self.assertEqual(tasks_response.status_code, 200)
        self.assertEqual(tasks_response.data["created"], 1)
        self.assertEqual(missing_places_response.status_code, 400)
        self.assertEqual(missing_places_response.data["detail"], "Укажите количество мест.")
        self.assertEqual(ready_response.status_code, 200)
        self.assertEqual(ready_response.data["status"], "done")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, ProductionOrder.Status.READY)
        self.assertEqual(self.order.places_count, 2)

    def test_dispatcher_can_partially_mark_line_ready(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("6.000"),
        )
        self.client.post(f"/api/production/order-lines/{self.order_line.id}/reserve/")

        response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/mark_ready/",
            {"quantity": "1.000"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.order_line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(response.data["produced_quantity"], "1.000")
        self.assertEqual(response.data["status"], "partially_ready")
        self.assertEqual(self.order_line.produced_quantity, Decimal("1.000"))
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.PARTIALLY_READY)
        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)

    def test_dispatcher_can_partially_ship_line(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("6.000"),
        )
        self.client.post(f"/api/production/order-lines/{self.order_line.id}/reserve/")
        self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/mark_ready/",
            {"places_count": 2},
            format="json",
        )

        response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/ship/",
            {"quantity": "1.000"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.order_line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(response.data["lines"][0]["quantity"], "1.000")
        self.assertEqual(self.order_line.shipped_quantity, Decimal("1.000"))
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.PARTIALLY_SHIPPED)
        self.assertEqual(self.order.status, ProductionOrder.Status.PARTIALLY_SHIPPED)

    def test_line_ship_defaults_to_remaining_quantity(self):
        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("6.000"),
        )
        self.client.post(f"/api/production/order-lines/{self.order_line.id}/reserve/")
        self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/mark_ready/",
            {"places_count": 2},
            format="json",
        )

        response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/ship/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.order_line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(response.data["lines"][0]["quantity"], "3.000")
        self.assertEqual(self.order_line.shipped_quantity, Decimal("3.000"))
        self.assertEqual(self.order_line.status, ProductionOrderLine.Status.SHIPPED)
        self.assertEqual(self.order.status, ProductionOrder.Status.SHIPPED)
        self.assertIsNotNone(self.order.actual_shipped_at)

    def test_dispatcher_can_change_order_status_for_dropdown(self):
        response = self.client.post(
            f"/api/production/orders/{self.order.id}/status/",
            {"status": "in_work"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, ProductionOrder.Status.IN_WORK)

    def test_dispatcher_can_preview_order_status_effects(self):
        order_response = self.client.post(
            f"/api/production/orders/{self.order.id}/status_preview/",
            {"status": "ready"},
            format="json",
        )

        self.assertEqual(order_response.status_code, 200)
        self.assertEqual(order_response.data["status"], "ready")
        self.assertEqual(order_response.data["operations"][0]["direction"], "out")
        self.assertEqual(order_response.data["operations"][1]["direction"], "in")

    def test_dispatcher_can_preview_line_reserve_and_ready_effects(self):
        reserve_response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/reserve_preview/",
            {},
            format="json",
        )

        receive_stock(
            warehouse=self.main_warehouse,
            item=self.material,
            quantity=Decimal("6.000"),
        )
        self.client.post(f"/api/production/order-lines/{self.order_line.id}/reserve/")
        ready_response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/mark_ready_preview/",
            {"quantity": "1.500"},
            format="json",
        )

        self.assertEqual(reserve_response.status_code, 200)
        self.assertEqual(reserve_response.data["action"], "reserve")
        self.assertTrue(reserve_response.data["operations"])
        self.assertEqual(ready_response.status_code, 200)
        self.assertEqual(ready_response.data["action"], "mark_ready")
        self.assertEqual(ready_response.data["operations"][0]["quantity"], Decimal("3.000"))

    def test_order_line_status_preview_endpoint_is_not_exposed(self):
        response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/status_preview/",
            {"status": "done"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)

    def test_employee_cannot_update_production_order_or_line_status(self):
        employee = User.objects.create_user(
            username="employee-production-api",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_production_access(
            employee,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=employee)

        order_response = self.client.post(f"/api/production/orders/{self.order.id}/mark_ready/")
        line_response = self.client.post(
            f"/api/production/order-lines/{self.order_line.id}/status/",
            {"status": "done"},
            format="json",
        )

        self.assertEqual(order_response.status_code, 403)
        self.assertEqual(line_response.status_code, 403)
