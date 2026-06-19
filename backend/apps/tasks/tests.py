from datetime import timedelta
from decimal import Decimal

from django.apps import apps as django_apps
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.repairs.models import RepairRequest, RepairRequestLine, RepairTask
from apps.tasks.models import ProductionTask, SoftwareDevelopmentTask, TaskExecution
from apps.warehouses.models import Warehouse


class TaskModelTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Products")
        self.product = Item.objects.create(
            sku="FG-001",
            name="Finished product",
            category=self.category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="FG", name="Finished goods")
        self.employee = User.objects.create_user(
            username="employee",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.dispatcher = User.objects.create_user(
            username="dispatcher",
            password="password",
            role=User.ROLE_DISPATCHER,
        )

    def _get_model(self, app_label, model_name):
        model = django_apps.get_model(app_label, model_name, require_ready=False)
        self.assertIsNotNone(model, f"{app_label}.{model_name} must be registered")
        return model

    def _build_order_context(self):
        specification_model = self._get_model("bom", "Specification")
        operation_model = self._get_model("operations", "Operation")
        routing_step_model = self._get_model("operations", "RoutingStep")
        order_model = self._get_model("production", "ProductionOrder")
        line_model = self._get_model("production", "ProductionOrderLine")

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
        return specification, operation, routing_step, order, line

    def test_production_task_defaults_to_new_status_and_priority_100(self):
        task_model = self._get_model("tasks", "ProductionTask")
        _, operation, routing_step, order, line = self._build_order_context()

        task = task_model.objects.create(
            order=order,
            order_line=line,
            routing_step=routing_step,
            operation=operation,
        )

        self.assertEqual(task.status, task_model.Status.NEW)
        self.assertEqual(task.priority, 100)
        self.assertIsNone(task.assignee)

    def test_production_task_accepts_dispatcher_assignee(self):
        task_model = self._get_model("tasks", "ProductionTask")
        _, operation, routing_step, order, line = self._build_order_context()

        task = task_model(
            order=order,
            order_line=line,
            routing_step=routing_step,
            operation=operation,
            assignee=self.dispatcher,
        )

        task.full_clean()

    def test_production_task_accepts_multi_role_employee_assignee(self):
        task_model = self._get_model("tasks", "ProductionTask")
        _, operation, routing_step, order, line = self._build_order_context()
        self.dispatcher.ensure_role(User.ROLE_EMPLOYEE)

        task = task_model(
            order=order,
            order_line=line,
            routing_step=routing_step,
            operation=operation,
            assignee=self.dispatcher,
        )

        task.full_clean()

    def test_production_task_rejects_mismatched_order_context(self):
        specification_model = self._get_model("bom", "Specification")
        task_model = self._get_model("tasks", "ProductionTask")
        _, operation, routing_step, order, line = self._build_order_context()
        another_order = self._get_model("production", "ProductionOrder").objects.create(
            number="MO-002"
        )
        another_specification = specification_model.objects.create(
            code="BOM-FG-001-V2",
            product=self.product,
            version="v2",
        )
        mismatched_line = self._get_model(
            "production", "ProductionOrderLine"
        ).objects.create(
            order=another_order,
            line_no=10,
            item=self.product,
            specification=another_specification,
            warehouse=self.warehouse,
            planned_quantity=Decimal("1.000"),
        )

        task = task_model(
            order=order,
            order_line=mismatched_line,
            routing_step=routing_step,
            operation=operation,
        )

        with self.assertRaises(ValidationError):
            task.full_clean()

    def test_task_execution_accepts_dispatcher_and_validates_time_range(self):
        task_model = self._get_model("tasks", "ProductionTask")
        execution_model = self._get_model("tasks", "TaskExecution")
        _, operation, routing_step, order, line = self._build_order_context()
        task = task_model.objects.create(
            order=order,
            order_line=line,
            routing_step=routing_step,
            operation=operation,
            assignee=self.employee,
        )
        started_at = timezone.now()

        dispatcher_execution = execution_model(
            task=task,
            employee=self.dispatcher,
            started_at=started_at,
            finished_at=started_at + timedelta(minutes=15),
            quantity_done=Decimal("2.000"),
        )

        dispatcher_execution.full_clean()

        invalid_time_execution = execution_model(
            task=task,
            employee=self.employee,
            started_at=started_at,
            finished_at=started_at - timedelta(minutes=15),
            quantity_done=Decimal("2.000"),
        )

        with self.assertRaises(ValidationError):
            invalid_time_execution.full_clean()


class TaskAdminTests(TestCase):
    def test_task_models_are_registered_in_admin(self):
        self.assertIn(ProductionTask, admin.site._registry)
        self.assertIn(TaskExecution, admin.site._registry)
        self.assertIn(SoftwareDevelopmentTask, admin.site._registry)

    def test_production_task_admin_exposes_work_queue_fields(self):
        task_admin = admin.site._registry[ProductionTask]

        self.assertIn("status", task_admin.list_filter)
        self.assertIn("priority", task_admin.list_display)
        self.assertIn("department", task_admin.list_display)


class EmployeeTaskApiTests(APITestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="API Piece", symbol="api-pc")
        self.category = ItemCategory.objects.create(name="API Products")
        self.product = Item.objects.create(
            sku="FG-TASK-API-001",
            name="Task API finished product",
            category=self.category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="TASK-API-FG", name="Finished goods")
        self.employee = User.objects.create_user(
            username="employee-api",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.other_employee = User.objects.create_user(
            username="other-employee-api",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.dispatcher = User.objects.create_user(
            username="dispatcher-task-api",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        self._grant_production_access(
            self.employee,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.OWN,
        )
        self._grant_production_access(
            self.other_employee,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.OWN,
        )
        self._grant_production_access(
            self.dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
        )

        specification = django_apps.get_model("bom", "Specification").objects.create(
            code="BOM-TASK-API-001",
            product=self.product,
            version="v1",
        )
        operation = django_apps.get_model("operations", "Operation").objects.create(
            code="TASK-API-CUT",
            name="Cutting",
        )
        routing_step = django_apps.get_model("operations", "RoutingStep").objects.create(
            specification=specification,
            step_no=10,
            operation=operation,
        )
        self.order = django_apps.get_model("production", "ProductionOrder").objects.create(
            number="MO-TASK-API-001"
        )
        self.line = django_apps.get_model("production", "ProductionOrderLine").objects.create(
            order=self.order,
            line_no=10,
            item=self.product,
            specification=specification,
            warehouse=self.warehouse,
            planned_quantity=Decimal("5.000"),
        )
        self.task = self._get_model("tasks", "ProductionTask").objects.create(
            order=self.order,
            order_line=self.line,
            routing_step=routing_step,
            operation=operation,
            assignee=self.employee,
            planned_quantity=Decimal("5.000"),
        )
        self.second_task = self._get_model("tasks", "ProductionTask").objects.create(
            order=self.order,
            order_line=self.line,
            routing_step=routing_step,
            operation=operation,
            assignee=self.employee,
            priority=120,
            planned_quantity=Decimal("5.000"),
        )
        self.client.force_authenticate(user=self.employee)

    def _grant_production_access(
        self,
        user,
        *,
        view_scope=ModuleAccessRule.Scope.ALL,
        action_scope=ModuleAccessRule.Scope.ALL,
        can_delete=False,
    ):
        group = AccessGroup.objects.create(
            name=f"production access {user.username}",
            code=f"production-{user.username}",
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.PRODUCTION,
            view_scope=view_scope,
            action_scope=action_scope,
            can_delete=can_delete,
        )
        UserAccessGroup.objects.create(user=user, group=group)
        return group

    def _get_model(self, app_label, model_name):
        return django_apps.get_model(app_label, model_name)

    def test_employee_can_list_own_tasks(self):
        response = self.client.get("/api/tasks/my/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["id"], self.task.id)
        self.assertEqual(response.data["results"][0]["order_number"], "MO-TASK-API-001")

    def test_employee_can_update_status_of_own_task(self):
        response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "in_progress")
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, "in_progress")
        self.assertIsNotNone(self.task.actual_start_at)
        self.assertEqual(self.task.executions.count(), 1)
        execution = self.task.executions.get()
        self.assertEqual(execution.employee, self.employee)
        self.assertEqual(execution.result, "in_progress")
        self.assertIsNone(execution.finished_at)

    def test_employee_needs_production_action_scope_to_update_assigned_task(self):
        readonly_employee = User.objects.create_user(
            username="readonly-task-employee",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_production_access(
            readonly_employee,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.task.assignee = readonly_employee
        self.task.save(update_fields=["assignee", "updated_at"])
        self.client.force_authenticate(user=readonly_employee)

        response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, ProductionTask.Status.NEW)

    def test_employee_status_history_closes_work_interval_on_done(self):
        start_response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )
        done_response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "done"},
            format="json",
        )

        self.assertEqual(start_response.status_code, 200)
        self.assertEqual(done_response.status_code, 200)
        self.task.refresh_from_db()
        execution = self.task.executions.get()
        self.assertEqual(self.task.status, "done")
        self.assertIsNotNone(self.task.actual_start_at)
        self.assertIsNotNone(self.task.actual_finish_at)
        self.assertEqual(execution.result, "done")
        self.assertIsNotNone(execution.finished_at)
        self.assertGreaterEqual(done_response.data["actual_duration_minutes"], 0)
        self.assertEqual(done_response.data["executions"][0]["result"], "done")

    def test_employee_can_partially_complete_task_quantity(self):
        self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )

        response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "done", "quantity_done": "2.000"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.line.refresh_from_db()
        execution = self.task.executions.order_by("-finished_at").first()
        self.assertEqual(self.task.status, "in_progress")
        self.assertEqual(self.task.actual_quantity, Decimal("2.000"))
        self.assertIsNone(self.task.actual_finish_at)
        self.assertEqual(self.line.status, "in_progress")
        self.assertEqual(execution.quantity_done, Decimal("2.000"))

    def test_employee_cannot_complete_more_than_remaining_task_quantity(self):
        self.task.actual_quantity = Decimal("4.000")
        self.task.status = "in_progress"
        self.task.save(update_fields=["actual_quantity", "status", "updated_at"])

        response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "done", "quantity_done": "2.000"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("quantity_done", response.data)
        self.task.refresh_from_db()
        self.assertEqual(self.task.actual_quantity, Decimal("4.000"))
        self.assertEqual(self.task.status, "in_progress")

    def test_employee_can_reopen_done_task_in_work(self):
        self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )
        self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "done"},
            format="json",
        )

        response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.line.refresh_from_db()
        self.assertEqual(self.task.status, "in_progress")
        self.assertIsNone(self.task.actual_finish_at)
        self.assertEqual(self.line.status, "in_progress")
        self.assertEqual(self.task.executions.count(), 2)
        self.assertTrue(
            self.task.executions.filter(finished_at__isnull=True, result="in_progress").exists()
        )
        self.assertIsNone(response.data["actual_finish_at"])

    def test_employee_can_list_completed_tasks_with_history(self):
        self.task.status = "done"
        self.task.save(update_fields=["status", "updated_at"])
        TaskExecution = self._get_model("tasks", "TaskExecution")
        TaskExecution.objects.create(
            task=self.task,
            employee=self.employee,
            started_at=self.task.created_at,
            finished_at=self.task.updated_at,
            result="done",
        )

        response = self.client.get("/api/tasks/my/")

        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["results"] if item["id"] == self.task.id)
        self.assertEqual(row["status"], "done")
        self.assertEqual(row["executions"][0]["result"], "done")
        self.assertIn("actual_duration_minutes", row)

    def test_employee_task_status_updates_line_without_changing_order(self):
        response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.line.status, "in_progress")
        self.assertEqual(self.order.status, "new")

    def test_line_done_only_after_all_active_tasks_are_done(self):
        first_response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "done"},
            format="json",
        )
        self.line.refresh_from_db()

        second_response = self.client.post(
            f"/api/tasks/{self.second_task.id}/status/",
            {"status": "done"},
            format="json",
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.line.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.line.status, "done")
        self.assertEqual(self.order.status, "new")

    def test_dispatcher_assignment_sets_task_and_line_assigned(self):
        self.task.assignee = None
        self.task.status = "new"
        self.task.save()
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.patch(
            f"/api/tasks/all/{self.task.id}/",
            {"assignee": self.employee.id},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.line.refresh_from_db()
        self.assertEqual(self.task.status, "assigned")
        self.assertEqual(self.line.status, "assigned")

    def test_dispatcher_can_assign_themselves_and_update_task_status(self):
        self.task.assignee = None
        self.task.status = ProductionTask.Status.NEW
        self.task.save()
        self.client.force_authenticate(user=self.dispatcher)

        assign_response = self.client.patch(
            f"/api/tasks/all/{self.task.id}/",
            {"assignee": self.dispatcher.id},
            format="json",
        )
        status_response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": ProductionTask.Status.IN_PROGRESS},
            format="json",
        )

        self.assertEqual(assign_response.status_code, 200)
        self.assertEqual(status_response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.assignee, self.dispatcher)
        self.assertEqual(self.task.status, ProductionTask.Status.IN_PROGRESS)
        execution = self.task.executions.get()
        self.assertEqual(execution.employee, self.dispatcher)
        self.assertEqual(execution.result, ProductionTask.Status.IN_PROGRESS)

    def test_dispatcher_task_list_is_ordered_by_line_then_route_step(self):
        second_line = django_apps.get_model("production", "ProductionOrderLine").objects.create(
            order=self.order,
            line_no=20,
            item=self.product,
            specification=self.line.specification,
            warehouse=self.warehouse,
            planned_quantity=Decimal("2.000"),
        )
        late_line_task = self._get_model("tasks", "ProductionTask").objects.create(
            order=self.order,
            order_line=second_line,
            routing_step=self.task.routing_step,
            operation=self.task.operation,
            priority=1,
            planned_quantity=Decimal("2.000"),
        )
        self.second_task.priority = 500
        self.second_task.save(update_fields=["priority", "updated_at"])
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.get(f"/api/tasks/all/?order={self.order.id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row["id"] for row in response.data["results"][:3]],
            [self.task.id, self.second_task.id, late_line_task.id],
        )

    def test_multi_role_dispatcher_can_use_dispatcher_task_endpoint(self):
        self.employee.ensure_role(User.ROLE_DISPATCHER)
        self.client.force_authenticate(user=self.employee)

        response = self.client.get(f"/api/tasks/all/?order={self.order.id}")

        self.assertEqual(response.status_code, 200)

    def test_production_read_only_user_can_list_visible_order_tasks(self):
        readonly_user = User.objects.create_user(
            username="production-task-readonly",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_production_access(
            readonly_user,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=readonly_user)

        response = self.client.get(f"/api/tasks/all/?order={self.order.id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data["results"]], [self.task.id, self.second_task.id])

    def test_production_read_only_dispatcher_cannot_update_task_from_order_card(self):
        readonly_dispatcher = User.objects.create_user(
            username="production-task-readonly-dispatcher",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        self._grant_production_access(
            readonly_dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=readonly_dispatcher)

        response = self.client.patch(
            f"/api/tasks/all/{self.task.id}/",
            {"status": "cancelled"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, ProductionTask.Status.NEW)

    def test_dispatcher_can_cancel_task(self):
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.patch(
            f"/api/tasks/all/{self.task.id}/",
            {"status": "cancelled"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, "cancelled")

    def test_employee_cannot_use_dispatcher_task_endpoint(self):
        response = self.client.patch(
            f"/api/tasks/all/{self.task.id}/",
            {"status": "done"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_employee_cannot_update_another_employee_task(self):
        self.task.assignee = self.other_employee
        self.task.save()

        response = self.client.post(
            f"/api/tasks/{self.task.id}/status/",
            {"status": "in_progress"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)

    def test_dispatcher_can_create_software_development_task_for_whole_order(self):
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/tasks/software/",
            {
                "order": self.order.id,
                "order_line": None,
                "assignee": self.employee.id,
                "due_date": "2026-06-24",
                "power_supply": "24V",
                "controller": "KAP controller",
                "has_telemetry": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["order"], self.order.id)
        self.assertIsNone(response.data["order_line"])
        self.assertEqual(response.data["assignee"], self.employee.id)
        self.assertEqual(response.data["status"], "new")
        self.assertEqual(response.data["created_by"], self.dispatcher.id)

    def test_employee_sees_assigned_software_task_in_my_queue(self):
        software_task = self._get_model("tasks", "SoftwareDevelopmentTask").objects.create(
            order=self.order,
            assignee=self.employee,
            due_date="2026-06-24",
            power_supply="24V",
        )

        response = self.client.get("/api/tasks/software/my/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["id"], software_task.id)
        self.assertEqual(response.data["results"][0]["order_number"], self.order.number)
        self.assertEqual(response.data["results"][0]["power_supply"], "24V")

    def test_employee_can_update_own_software_task_status_and_result(self):
        software_task = self._get_model("tasks", "SoftwareDevelopmentTask").objects.create(
            order=self.order,
            order_line=self.line,
            assignee=self.employee,
        )

        response = self.client.post(
            f"/api/tasks/software/{software_task.id}/status/",
            {
                "status": "done",
                "software_version": "v1.2.3",
                "result_comment": "Ready",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "done")
        self.assertEqual(response.data["software_version"], "v1.2.3")
        software_task.refresh_from_db()
        self.assertIsNotNone(software_task.actual_start_at)
        self.assertIsNotNone(software_task.actual_finish_at)

    def test_employee_cannot_update_another_employee_software_task(self):
        software_task = self._get_model("tasks", "SoftwareDevelopmentTask").objects.create(
            order=self.order,
            assignee=self.other_employee,
        )

        response = self.client.post(
            f"/api/tasks/software/{software_task.id}/status/",
            {"status": "in_work"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_dispatcher_works_list_combines_production_repair_and_software_tasks(self):
        self._grant_module_access(self.dispatcher, ModuleAccessRule.Module.REPAIRS)
        software_task = self._get_model("tasks", "SoftwareDevelopmentTask").objects.create(
            order=self.order,
            order_line=self.line,
            assignee=self.employee,
            due_date="2026-06-24",
            controller="KAP controller",
        )
        repair_request = RepairRequest.objects.create(
            display_number="R-1048",
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Repair client",
        )
        repair_line = RepairRequestLine.objects.create(
            repair_request=repair_request,
            line_no=1,
            equipment_name="Control unit X2",
            quantity=Decimal("3.000"),
        )
        repair_task = RepairTask.objects.create(
            repair_line=repair_line,
            assignee=self.employee,
            planned_quantity=Decimal("3.000"),
        )
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.get("/api/tasks/dispatcher-works/?page_size=20")

        self.assertEqual(response.status_code, 200)
        rows = response.data["results"]
        source_keys = {(row["source_type"], row["source_id"]) for row in rows}
        self.assertIn(("production", self.task.id), source_keys)
        self.assertIn(("repair", repair_task.id), source_keys)
        self.assertIn(("software", software_task.id), source_keys)
        software_row = next(row for row in rows if row["source_type"] == "software")
        self.assertEqual(software_row["work_title"], "Прошивка и тест")
        self.assertEqual(software_row["assignee_full_name"], self.employee.full_name)
        repair_row = next(row for row in rows if row["source_type"] == "repair")
        self.assertEqual(repair_row["request_display_number"], "R-1048")
        self.assertEqual(repair_row["item_label"], "Control unit X2")

    def test_dispatcher_works_list_filters_by_source_type_and_search(self):
        self._grant_module_access(self.dispatcher, ModuleAccessRule.Module.REPAIRS)
        SoftwareDevelopmentTask.objects.create(
            order=self.order,
            order_line=self.line,
            assignee=self.employee,
            controller="KAP controller",
        )
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.get("/api/tasks/dispatcher-works/?source_type=software&search=KAP")

        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.data["count"], 1)
        self.assertTrue(all(row["source_type"] == "software" for row in response.data["results"]))
        self.assertTrue(any(row["request_number"] == self.order.number for row in response.data["results"]))

    def test_dispatcher_works_list_uses_context_title_and_returns_assignee_summary(self):
        self.order.customer_order_number = "ZK-777"
        self.order.customer_name = "Customer A"
        self.order.company = "IO Tech"
        self.order.save(update_fields=["customer_order_number", "customer_name", "company", "updated_at"])
        self.second_task.assignee = self.other_employee
        self.second_task.save(update_fields=["assignee", "updated_at"])
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.get("/api/tasks/dispatcher-works/?source_type=production&page_size=20")

        self.assertEqual(response.status_code, 200)
        order_rows = [row for row in response.data["results"] if row["request_number"] == self.order.number]
        self.assertTrue(order_rows)
        self.assertEqual(order_rows[0]["request_display_number"], self.order.number)
        self.assertEqual(order_rows[0]["request_title"], "ZK-777 · Customer A · IO Tech")
        self.assertNotEqual(order_rows[0]["request_title"], self.order.number)
        summary = response.data["assignee_summary"]
        self.assertTrue(any(row["assignee"] == self.employee.id and row["count"] >= 1 for row in summary))
        self.assertTrue(any(row["assignee"] == self.other_employee.id and row["count"] >= 1 for row in summary))

    def _grant_module_access(
        self,
        user,
        module,
        *,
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
