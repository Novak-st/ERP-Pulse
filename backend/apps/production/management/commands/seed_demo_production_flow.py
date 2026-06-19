from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.bom.models import Specification, SpecificationLine
from apps.catalog.models import Item
from apps.inventory.models import StockBalance
from apps.operations.models import Operation, RoutingStep
from apps.production.models import ProductionOrder, ProductionOrderLine
from apps.warehouses.models import Warehouse


class Command(BaseCommand):
    help = "Seed deterministic demo data for the end-to-end production workflow."

    def handle(self, *args, **options):
        products = self._select_products()
        material_balances = self._select_material_balances()

        with transaction.atomic():
            Warehouse.objects.get_or_create(
                code="ГП",
                defaults={"name": "Finished goods"},
            )
            dispatcher = self._upsert_dispatcher()
            employees = self._upsert_employees()
            operations = self._upsert_operations()
            specs = self._upsert_specs(products, material_balances, operations)
            orders = self._upsert_orders(products, specs, material_balances, dispatcher)

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded demo production flow: "
                f"products={len(products)}, materials={len(material_balances)}, "
                f"employees={len(employees)}, operations={len(operations)}, "
                f"specifications={len(specs)}, orders={len(orders)}"
            )
        )

    def _select_products(self):
        products = list(
            Item.objects.filter(item_type=Item.ItemType.PRODUCT)
            .select_related("base_unit")
            .order_by("sku")[:3]
        )
        if len(products) < 3:
            raise CommandError("At least 3 product items are required before seeding demo flow.")
        return products

    def _select_material_balances(self):
        balances = list(
            StockBalance.objects.filter(
                quantity_on_hand__gt=0,
                item__item_type=Item.ItemType.MATERIAL,
            )
            .select_related("warehouse", "item", "item__base_unit")
            .order_by("item__sku", "warehouse__code")[:4]
        )
        if len(balances) < 4:
            raise CommandError("At least 4 stocked material balances are required before seeding demo flow.")
        return balances

    def _upsert_dispatcher(self):
        dispatcher, _ = User.objects.update_or_create(
            username="demo-dispatcher",
            defaults={
                "role": User.ROLE_DISPATCHER,
                "full_name": "Demo Dispatcher",
                "is_staff": True,
                "is_active": True,
            },
        )
        dispatcher.set_password("demo")
        dispatcher.save()
        return dispatcher

    def _upsert_employees(self):
        employees = []
        for index, full_name in enumerate(
            ("Demo Cutter", "Demo Assembler", "Demo Quality Inspector"),
            start=1,
        ):
            employee, _ = User.objects.update_or_create(
                username=f"demo-employee-{index}",
                defaults={
                    "role": User.ROLE_EMPLOYEE,
                    "full_name": full_name,
                    "is_active": True,
                },
            )
            employee.set_password("demo")
            employee.save()
            employees.append(employee)
        return employees

    def _upsert_operations(self):
        operation_specs = (
            ("DEMO-CUT", "Cutting", "Production"),
            ("DEMO-ASSY", "Assembly", "Production"),
            ("DEMO-QC", "Quality control", "Quality"),
        )
        operations = []
        for code, name, department in operation_specs:
            operation, _ = Operation.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "department": department,
                    "is_active": True,
                },
            )
            operations.append(operation)
        return operations

    def _upsert_specs(self, products, material_balances, operations):
        specs = []
        for product_index, product in enumerate(products, start=1):
            spec, _ = Specification.objects.update_or_create(
                code=f"DEMO-BOM-{product_index:03d}",
                defaults={
                    "product": product,
                    "version": "demo-v1",
                    "is_active": True,
                },
            )
            specs.append(spec)

            for line_index in range(2):
                balance = material_balances[(product_index + line_index - 1) % len(material_balances)]
                SpecificationLine.objects.update_or_create(
                    specification=spec,
                    line_no=(line_index + 1) * 10,
                    defaults={
                        "component": balance.item,
                        "quantity": Decimal(str(product_index + line_index)),
                        "unit": balance.item.base_unit,
                        "component_type": SpecificationLine.ComponentType.MATERIAL,
                        "note": "Demo production component",
                    },
                )

            for step_index, operation in enumerate(operations, start=1):
                RoutingStep.objects.update_or_create(
                    specification=spec,
                    step_no=step_index * 10,
                    defaults={
                        "operation": operation,
                        "is_active": True,
                    },
                )

        return specs

    def _upsert_orders(self, products, specs, material_balances, dispatcher):
        orders = []
        quantities = (Decimal("3.000"), Decimal("5.000"), Decimal("2.000"))
        warehouse = material_balances[0].warehouse

        for index, product in enumerate(products, start=1):
            order, _ = ProductionOrder.objects.update_or_create(
                number=f"DEMO-MO-{index:03d}",
                defaults={
                    "customer_order_number": f"DEMO-SO-{index:03d}",
                    "customer_name": "Demo Customer",
                    "author": dispatcher,
                    "notes": "Seeded demo order for end-to-end production flow.",
                },
            )
            ProductionOrderLine.objects.update_or_create(
                order=order,
                line_no=10,
                defaults={
                    "item": product,
                    "specification": specs[index - 1],
                    "warehouse": warehouse,
                    "planned_quantity": quantities[index - 1],
                    "unit": product.base_unit,
                    "status": ProductionOrderLine.Status.NEW,
                    "notes": "Seeded demo production line.",
                },
            )
            orders.append(order)

        return orders
