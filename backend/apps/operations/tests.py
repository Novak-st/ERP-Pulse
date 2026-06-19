from django.apps import apps as django_apps
from django.contrib import admin
from django.db import IntegrityError
from django.test import TestCase
from rest_framework.test import APITestCase

from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.operations.models import Operation, RoutingStep


class OperationsModelTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Products")
        self.product = Item.objects.create(
            sku="FG-001",
            name="Finished product",
            category=self.category,
            base_unit=self.unit,
        )

    def _get_model(self, app_label, model_name):
        model = django_apps.get_model(app_label, model_name, require_ready=False)
        self.assertIsNotNone(model, f"{app_label}.{model_name} must be registered")
        return model

    def test_operation_code_is_unique(self):
        operation_model = self._get_model("operations", "Operation")

        operation_model.objects.create(code="CUT", name="Cutting")

        with self.assertRaises(IntegrityError):
            operation_model.objects.create(code="CUT", name="Duplicate cutting")

    def test_routing_step_defaults_to_active_and_is_unique_per_specification_step(self):
        specification_model = self._get_model("bom", "Specification")
        operation_model = self._get_model("operations", "Operation")
        routing_step_model = self._get_model("operations", "RoutingStep")

        specification = specification_model.objects.create(
            code="BOM-FG-001-V1",
            product=self.product,
            version="v1",
        )
        operation = operation_model.objects.create(code="CUT", name="Cutting")

        routing_step = routing_step_model.objects.create(
            specification=specification,
            step_no=10,
            operation=operation,
            planned_minutes=25,
        )

        self.assertTrue(routing_step.is_active)
        self.assertEqual(routing_step.planned_minutes, 25)

        with self.assertRaises(IntegrityError):
            routing_step_model.objects.create(
                specification=specification,
                step_no=10,
                operation=operation,
            )


class OperationsAdminTests(TestCase):
    def test_operations_models_are_registered_in_admin(self):
        self.assertIn(Operation, admin.site._registry)
        self.assertIn(RoutingStep, admin.site._registry)

    def test_operation_admin_exposes_code_and_active_filters(self):
        operation_admin = admin.site._registry[Operation]

        self.assertIn("code", operation_admin.list_display)
        self.assertIn("is_active", operation_admin.list_filter)


class OperationsApiTests(APITestCase):
    def setUp(self):
        user_model = django_apps.get_model("accounts", "User")
        self.dispatcher = user_model.objects.create_user(
            username="dispatcher-ops",
            password="password",
            role=user_model.ROLE_DISPATCHER,
        )
        self.client.force_authenticate(user=self.dispatcher)
        self.unit = UnitOfMeasure.objects.create(name="API Piece", symbol="api-pc")
        self.category = ItemCategory.objects.create(name="API Products")
        self.product = Item.objects.create(
            sku="OPS-FG-001",
            name="Operations product",
            category=self.category,
            base_unit=self.unit,
        )
        self.specification = django_apps.get_model("bom", "Specification").objects.create(
            code="BOM-OPS-FG-001",
            product=self.product,
            version="v1",
        )
        self.operation = Operation.objects.create(
            code="OPS-ASSY",
            name="Assembly",
            department="Production",
        )

    def test_dispatcher_can_list_operations(self):
        response = self.client.get("/api/operations/operations/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["code"], "OPS-ASSY")

    def test_dispatcher_can_manage_routing_steps_for_specification(self):
        create_response = self.client.post(
            "/api/operations/routing-steps/",
            {
                "specification": self.specification.id,
                "step_no": 10,
                "operation": self.operation.id,
                "planned_minutes": 35,
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(create_response.data["operation_code"], "OPS-ASSY")
        self.assertEqual(create_response.data["operation_name"], "Assembly")
        self.assertEqual(create_response.data["department"], "Production")
        self.assertEqual(create_response.data["planned_minutes"], 35)
        self.assertNotIn("planned_time", create_response.data)

        list_response = self.client.get(
            f"/api/operations/routing-steps/?specification={self.specification.id}"
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["results"][0]["step_no"], 10)
        self.assertEqual(list_response.data["results"][0]["planned_minutes"], 35)
