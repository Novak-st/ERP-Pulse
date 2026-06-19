from decimal import Decimal
from io import BytesIO
from zipfile import is_zipfile

from docx import Document
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.common.models import FileAttachment
from apps.repairs.models import (
    RepairRequest,
    RepairRequestEvent,
    RepairRequestLine,
    RepairUnit,
    RepairTask,
    RepairTaskExecution,
)
from apps.repairs.services import (
    sync_repair_line_status_from_units,
    sync_repair_request_status,
)


class RepairModelTests(TestCase):
    def setUp(self):
        self.dispatcher = User.objects.create_user(
            username="repair-dispatcher",
            password="pass",
            role=User.ROLE_DISPATCHER,
        )
        self.employee = User.objects.create_user(
            username="repair-employee",
            password="pass",
            role=User.ROLE_EMPLOYEE,
        )
        self.sales = User.objects.create_user(
            username="repair-sales",
            password="pass",
            role=User.ROLE_SALES,
        )

    def test_request_number_is_generated(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
            client_contact="+7 999 000-00-00",
            sales_assignee=self.sales,
        )

        self.assertEqual(request.number, f"RR-{request.pk:06d}")
        self.assertEqual(request.status, RepairRequest.Status.RECEIVED)

    def test_line_requires_positive_quantity_and_item_or_name(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line = RepairRequestLine(
            repair_request=request,
            line_no=1,
            quantity=Decimal("0.000"),
        )

        with self.assertRaises(ValidationError):
            line.full_clean()

        line.quantity = Decimal("1.000")
        line.equipment_name = "Power supply"
        line.full_clean()

    def test_line_number_must_be_positive(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line = RepairRequestLine(
            repair_request=request,
            line_no=0,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )

        with self.assertRaises(ValidationError):
            line.full_clean()

    def test_line_missing_numeric_values_raise_validation_error(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line = RepairRequestLine(
            repair_request=request,
            line_no=None,
            equipment_name="Power supply",
            quantity=None,
        )

        with self.assertRaises(ValidationError):
            line.full_clean()

    def test_repair_task_assignee_must_be_employee(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )

        invalid_task = RepairTask(repair_line=line, assignee=self.sales)
        with self.assertRaises(ValidationError):
            invalid_task.full_clean()

        valid_task = RepairTask(repair_line=line, assignee=self.employee)
        valid_task.full_clean()

    def test_task_missing_numeric_values_raise_validation_error(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )
        task = RepairTask(
            repair_line=line,
            assignee=self.employee,
            planned_quantity=None,
            actual_quantity=None,
        )

        with self.assertRaises(ValidationError):
            task.full_clean()

    def test_task_execution_quantity_done_cannot_be_negative(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )
        task = RepairTask.objects.create(repair_line=line, assignee=self.employee)
        execution = RepairTaskExecution(
            task=task,
            employee=self.employee,
            started_at=timezone.now(),
            quantity_done=Decimal("-1.000"),
        )

        with self.assertRaises(ValidationError):
            execution.full_clean()

    def test_task_execution_missing_quantity_done_raises_validation_error(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )
        task = RepairTask.objects.create(repair_line=line, assignee=self.employee)
        execution = RepairTaskExecution(
            task=task,
            employee=self.employee,
            started_at=timezone.now(),
            quantity_done=None,
        )

        with self.assertRaises(ValidationError):
            execution.full_clean()

    def test_event_repair_line_must_belong_to_repair_request(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        other_request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Beta",
        )
        other_line = RepairRequestLine.objects.create(
            repair_request=other_request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )
        event = RepairRequestEvent(
            repair_request=request,
            repair_line=other_line,
            event_type=RepairRequestEvent.EventType.LINE_UPDATED,
            summary="Line updated",
        )

        with self.assertRaises(ValidationError):
            event.save()

    def test_event_repair_task_must_belong_to_repair_request(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        other_request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Beta",
        )
        other_line = RepairRequestLine.objects.create(
            repair_request=other_request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )
        other_task = RepairTask.objects.create(
            repair_line=other_line,
            assignee=self.employee,
        )
        event = RepairRequestEvent(
            repair_request=request,
            repair_task=other_task,
            event_type=RepairRequestEvent.EventType.REPAIR_TASK_STATUS_CHANGED,
            summary="Task updated",
        )

        with self.assertRaises(ValidationError):
            event.save()

    def test_event_repair_task_must_belong_to_repair_line_when_both_are_set(self):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name="Alpha",
        )
        line_1 = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )
        line_2 = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=2,
            equipment_name="Control board",
            quantity=Decimal("1.000"),
        )
        task = RepairTask.objects.create(
            repair_line=line_2,
            assignee=self.employee,
        )
        event = RepairRequestEvent(
            repair_request=request,
            repair_line=line_1,
            repair_task=task,
            event_type=RepairRequestEvent.EventType.REPAIR_TASK_STATUS_CHANGED,
            summary="Task updated",
        )

        with self.assertRaises(ValidationError):
            event.save()


class RepairApiTests(APITestCase):
    def setUp(self):
        self.dispatcher = User.objects.create_user(
            username="repair-api-dispatcher",
            password="pass",
            role=User.ROLE_DISPATCHER,
        )
        self.sales = User.objects.create_user(
            username="repair-api-sales",
            password="pass",
            role=User.ROLE_SALES,
        )
        self.other_sales = User.objects.create_user(
            username="repair-api-other-sales",
            password="pass",
            role=User.ROLE_SALES,
        )
        self.employee = User.objects.create_user(
            username="repair-api-employee",
            password="pass",
            role=User.ROLE_EMPLOYEE,
        )
        self.other_employee = User.objects.create_user(
            username="repair-api-other-employee",
            password="pass",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_repairs_access(
            self.dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        for user in (self.sales, self.other_sales):
            self._grant_repairs_access(
                user,
                view_scope=ModuleAccessRule.Scope.ALL,
                action_scope=ModuleAccessRule.Scope.OWN,
            )
        for user in (self.employee, self.other_employee):
            self._grant_repairs_access(
                user,
                view_scope=ModuleAccessRule.Scope.OWN,
                action_scope=ModuleAccessRule.Scope.OWN,
            )

    def _grant_repairs_access(
        self,
        user,
        *,
        view_scope=ModuleAccessRule.Scope.ALL,
        action_scope=ModuleAccessRule.Scope.ALL,
        can_delete=False,
    ):
        group = AccessGroup.objects.create(
            name=f"repairs access {user.username}",
            code=f"repairs-{user.username}",
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.REPAIRS,
            view_scope=view_scope,
            action_scope=action_scope,
            can_delete=can_delete,
        )
        UserAccessGroup.objects.create(user=user, group=group)
        return group

    def _create_request(self, *, sales_assignee=None, client_name="Alpha"):
        request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            client_name=client_name,
            sales_assignee=sales_assignee,
        )
        line = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=1,
            equipment_name="Power supply",
            quantity=Decimal("1.000"),
        )
        return request, line

    def test_dispatcher_can_create_request_with_nested_lines(self):
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/repairs/requests/",
            {
                "display_number": "SRV-24/15",
                "client_name": "Acme",
                "client_contact": "+1 555 0100",
                "sales_assignee": self.sales.id,
                "lines": [
                    {
                        "line_no": 7,
                        "equipment_name": "Laser cutter",
                        "quantity": "2.000",
                        "customer_issue": "Does not start",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        repair_request = RepairRequest.objects.get(pk=response.data["id"])
        line = repair_request.lines.get()
        self.assertEqual(repair_request.display_number, "SRV-24/15")
        self.assertEqual(response.data["display_number"], "SRV-24/15")
        self.assertTrue(response.data["number"].startswith("RR-"))
        self.assertEqual(repair_request.created_by, self.dispatcher)
        self.assertEqual(repair_request.accepted_by, self.dispatcher)
        self.assertEqual(line.line_no, 7)
        self.assertEqual(line.equipment_name, "Laser cutter")
        self.assertEqual(line.quantity, Decimal("2.000"))
        self.assertEqual(response.data["lines"][0]["line_no"], 7)

    def test_repair_request_visibility_uses_module_view_scope(self):
        no_access = User.objects.create_user(
            username="repair-no-access",
            password="pass",
            role=User.ROLE_DISPATCHER,
        )
        own_employee = User.objects.create_user(
            username="repair-own-view",
            password="pass",
            role=User.ROLE_EMPLOYEE,
        )
        self._grant_repairs_access(
            own_employee,
            view_scope=ModuleAccessRule.Scope.OWN,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        own_request, own_line = self._create_request(client_name="Own visible")
        hidden_request, _hidden_line = self._create_request(client_name="Hidden")
        RepairTask.objects.create(repair_line=own_line, assignee=own_employee)

        self.client.force_authenticate(user=no_access)
        no_access_response = self.client.get("/api/repairs/requests/")
        self.client.force_authenticate(user=own_employee)
        own_response = self.client.get("/api/repairs/requests/")

        self.assertEqual(no_access_response.status_code, 200)
        self.assertEqual(no_access_response.data["results"], [])
        self.assertEqual({row["id"] for row in own_response.data["results"]}, {own_request.id})
        self.assertNotIn(hidden_request.id, {row["id"] for row in own_response.data["results"]})

    def test_repair_action_none_rejects_mutations_even_for_dispatcher_role(self):
        readonly_dispatcher = User.objects.create_user(
            username="repair-readonly-dispatcher",
            password="pass",
            role=User.ROLE_DISPATCHER,
        )
        self._grant_repairs_access(
            readonly_dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        repair_request, line = self._create_request()
        line.status = RepairRequestLine.Status.REPAIRED
        line.save(update_fields=["status", "updated_at"])
        repair_request.status = RepairRequest.Status.COMPLETED
        repair_request.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(user=readonly_dispatcher)

        response = self.client.post(f"/api/repairs/requests/{repair_request.id}/ship/")

        self.assertEqual(response.status_code, 403)

    def test_repair_action_own_allows_only_assigned_task_status(self):
        repair_request, own_line = self._create_request(client_name="Own task")
        other_request, other_line = self._create_request(client_name="Other task")
        for request in (repair_request, other_request):
            request.status = RepairRequest.Status.IN_REPAIR
            request.save(update_fields=["status", "updated_at"])
        for line in (own_line, other_line):
            line.status = RepairRequestLine.Status.REPAIRING
            line.save(update_fields=["status", "updated_at"])
        own_task = RepairTask.objects.create(repair_line=own_line, assignee=self.employee)
        other_task = RepairTask.objects.create(repair_line=other_line, assignee=self.other_employee)
        self.client.force_authenticate(user=self.employee)

        allowed_response = self.client.post(
            f"/api/repairs/tasks/{own_task.id}/status/",
            {"status": RepairTask.Status.IN_PROGRESS},
            format="json",
        )
        rejected_response = self.client.post(
            f"/api/repairs/tasks/{other_task.id}/status/",
            {"status": RepairTask.Status.IN_PROGRESS},
            format="json",
        )

        self.assertEqual(allowed_response.status_code, 200)
        self.assertEqual(rejected_response.status_code, 404)

    def test_visible_user_can_upload_and_list_request_files(self):
        request, _line = self._create_request()
        upload = SimpleUploadedFile("acceptance-act.pdf", b"repair file", content_type="application/pdf")
        self.client.force_authenticate(user=self.dispatcher)

        upload_response = self.client.post(
            f"/api/repairs/requests/{request.id}/files/",
            {"files": upload},
            format="multipart",
        )

        self.assertEqual(upload_response.status_code, 201)
        self.assertEqual(upload_response.data[0]["original_name"], "acceptance-act.pdf")
        self.assertEqual(upload_response.data[0]["target_model"], "repairs.repairrequest")
        self.assertEqual(upload_response.data[0]["object_id"], request.id)
        self.assertTrue(upload_response.data[0]["file_url"])
        attachment = FileAttachment.objects.get(
            target_content_type=ContentType.objects.get_for_model(request, for_concrete_model=False),
            object_id=request.id,
        )
        self.assertEqual(attachment.uploaded_by, self.dispatcher)

        list_response = self.client.get(f"/api/repairs/requests/{request.id}/files/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data[0]["original_name"], "acceptance-act.pdf")

    def test_visible_user_can_delete_request_file(self):
        request, _line = self._create_request()
        upload = SimpleUploadedFile("diagnostics.pdf", b"repair file", content_type="application/pdf")
        self.client.force_authenticate(user=self.dispatcher)
        self.client.post(
            f"/api/repairs/requests/{request.id}/files/",
            {"files": upload},
            format="multipart",
        )
        attachment = FileAttachment.objects.get(
            target_content_type=ContentType.objects.get_for_model(request, for_concrete_model=False),
            object_id=request.id,
        )

        response = self.client.delete(f"/api/repairs/requests/{request.id}/files/{attachment.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(FileAttachment.objects.filter(pk=attachment.id).exists())
        list_response = self.client.get(f"/api/repairs/requests/{request.id}/files/")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data, [])

    def test_dispatcher_can_generate_diagnostics_act_docx_attachment(self):
        request, line = self._create_request(client_name="Diagnostics act")
        request.received_at = timezone.make_aware(timezone.datetime(2026, 2, 26, 10, 30))
        request.display_number = "SRV-0502"
        request.client_contact = "Service contact"
        request.save(update_fields=["display_number", "received_at", "client_contact", "updated_at"])
        RepairUnit.objects.create(
            repair_line=line,
            unit_no=1,
            number="SRV-0502-01",
            status=RepairUnit.Status.DIAGNOSTICS,
            defect_description="Does not start",
            failure_reason="Power supply failure",
            repair_recommendation="Replace power supply",
            warranty_status=RepairUnit.WarrantyStatus.NON_WARRANTY,
        )
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(f"/api/repairs/requests/{request.id}/diagnostics-act/")

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["original_name"].endswith(".docx"))
        self.assertEqual(
            response.data["mime_type"],
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        attachment = FileAttachment.objects.get(pk=response.data["id"])
        self.assertEqual(attachment.original_name, response.data["original_name"])
        attachment.file.open("rb")
        document_bytes = attachment.file.read()
        self.assertTrue(is_zipfile(BytesIO(document_bytes)))
        attachment.file.close()
        document = Document(BytesIO(document_bytes))
        generation_date = timezone.localdate().strftime("%d.%m.%Y")
        self.assertIn(f"№ SRV-0502 ОТ {generation_date}", [paragraph.text for paragraph in document.paragraphs])
        self.assertEqual(document.tables[0].cell(0, 1).text, "SRV-0502")
        self.assertEqual(document.tables[0].cell(1, 1).text, "26.02.2026")
        self.assertEqual(document.tables[0].cell(2, 1).text, "Diagnostics act")
        self.assertEqual(document.tables[0].cell(3, 1).text, "Service contact")
        self.assertEqual(document.tables[1].cell(0, 0).text, "SRV-0502-01")
        self.assertEqual(document.tables[1].cell(0, 1).text, "Power supply")
        self.assertEqual(document.tables[2].cell(1, 0).text, "SRV-0502-01")
        self.assertEqual(document.tables[2].cell(1, 1).text, "Does not start")
        self.assertEqual(document.tables[2].cell(1, 2).text, "Power supply failure")
        self.assertEqual(document.tables[2].cell(1, 3).text, "Replace power supply")
        self.assertEqual(document.tables[2].cell(1, 4).text, "Не гарантийный")
        self.assertEqual(document.tables[2].cell(1, 5).text, "")
        template = Document(
            settings.BASE_DIR / "apps" / "repairs" / "templates" / "repairs" / "diagnostics_act_template.docx"
        )
        template_run = template.tables[2].cell(1, 1).paragraphs[0].runs[0]
        generated_run = document.tables[2].cell(1, 1).paragraphs[0].runs[0]
        self.assertEqual(generated_run.font.name, template_run.font.name)
        self.assertEqual(generated_run.font.size, template_run.font.size)
        self.assertTrue(
            RepairRequestEvent.objects.filter(
                repair_request=request,
                event_type=RepairRequestEvent.EventType.DIAGNOSTICS_ACT_GENERATED,
            ).exists()
        )

    def test_nested_request_create_expands_quantity_to_repair_units(self):
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/repairs/requests/",
            {
                "display_number": "СЦ-0502",
                "client_name": "Acme",
                "lines": [
                    {
                        "line_no": 1,
                        "equipment_name": "Controller",
                        "quantity": "3.000",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        line = RepairRequest.objects.get(pk=response.data["id"]).lines.get()
        self.assertEqual(
            list(line.units.order_by("unit_no").values_list("number", flat=True)),
            ["СЦ-0502-01", "СЦ-0502-02", "СЦ-0502-03"],
        )
        self.assertEqual(response.data["lines"][0]["units"][0]["number"], "СЦ-0502-01")

    def test_direct_line_create_expands_quantity_to_repair_units(self):
        repair_request = RepairRequest.objects.create(
            created_by=self.dispatcher,
            accepted_by=self.dispatcher,
            display_number="СЦ-0503",
            client_name="Direct line",
        )
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/repairs/lines/",
            {
                "repair_request": repair_request.id,
                "line_no": 1,
                "equipment_name": "Controller",
                "quantity": "2.000",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        line = repair_request.lines.get()
        self.assertEqual(
            list(line.units.order_by("unit_no").values_list("number", flat=True)),
            ["СЦ-0503-01", "СЦ-0503-02"],
        )

    def test_unit_diagnostics_are_independent_and_required_before_sales(self):
        request, line = self._create_request(client_name="Unit diagnostics")
        request.display_number = "СЦ-0502"
        request.save(update_fields=["display_number", "updated_at"])
        RepairUnit.objects.create(repair_line=line, unit_no=1, number="СЦ-0502-01")
        RepairUnit.objects.create(repair_line=line, unit_no=2, number="СЦ-0502-02")
        self.client.force_authenticate(user=self.dispatcher)

        first_unit, second_unit = line.units.order_by("unit_no")
        diagnostics_response = self.client.patch(
            f"/api/repairs/units/{first_unit.id}/",
            {
                "defect_description": "Не включается",
                "failure_reason": "Сгорел блок питания",
                "repair_recommendation": "Заменить блок питания",
                "warranty_status": RepairUnit.WarrantyStatus.WARRANTY,
            },
            format="json",
        )
        send_response = self.client.post(f"/api/repairs/requests/{request.id}/send-to-sales/")

        self.assertEqual(diagnostics_response.status_code, 200)
        first_unit.refresh_from_db()
        second_unit.refresh_from_db()
        self.assertEqual(first_unit.defect_description, "Не включается")
        self.assertEqual(first_unit.warranty_status, RepairUnit.WarrantyStatus.WARRANTY)
        self.assertEqual(second_unit.defect_description, "")
        self.assertEqual(second_unit.warranty_status, RepairUnit.WarrantyStatus.UNKNOWN)
        self.assertEqual(send_response.status_code, 400)

    def test_send_to_sales_and_sales_decision_work_per_unit(self):
        request, line = self._create_request(sales_assignee=self.sales, client_name="Unit sales")
        request.display_number = "СЦ-0502"
        request.save(update_fields=["display_number", "updated_at"])
        first_unit = RepairUnit.objects.create(repair_line=line, unit_no=1, number="СЦ-0502-01")
        second_unit = RepairUnit.objects.create(repair_line=line, unit_no=2, number="СЦ-0502-02")
        for unit, warranty_status in [
            (first_unit, RepairUnit.WarrantyStatus.WARRANTY),
            (second_unit, RepairUnit.WarrantyStatus.NON_WARRANTY),
        ]:
            unit.defect_description = f"Дефект {unit.unit_no}"
            unit.failure_reason = f"Причина {unit.unit_no}"
            unit.repair_recommendation = f"Рекомендация {unit.unit_no}"
            unit.warranty_status = warranty_status
            unit.save()
        self.client.force_authenticate(user=self.dispatcher)

        send_response = self.client.post(f"/api/repairs/requests/{request.id}/send-to-sales/")

        self.assertEqual(send_response.status_code, 200)
        request.refresh_from_db()
        first_unit.refresh_from_db()
        second_unit.refresh_from_db()
        self.assertEqual(request.status, RepairRequest.Status.WAITING_SALES_DECISION)
        self.assertEqual(first_unit.status, RepairUnit.Status.RECEIVED)
        self.assertEqual(second_unit.status, RepairUnit.Status.WAITING_SALES_DECISION)

        self.client.force_authenticate(user=self.sales)
        approval_response = self.client.post(
            f"/api/repairs/requests/{request.id}/awaiting-customer-approval/"
        )

        self.assertEqual(approval_response.status_code, 200)
        request.refresh_from_db()
        self.assertEqual(request.status, RepairRequest.Status.AWAITING_CUSTOMER_APPROVAL)
        self.assertTrue(
            RepairRequestEvent.objects.filter(
                repair_request=request,
                event_type=RepairRequestEvent.EventType.CUSTOMER_APPROVAL_REQUESTED,
            ).exists()
        )

        sales_response = self.client.post(
            f"/api/repairs/units/{second_unit.id}/sales-decision/",
            {
                "decision": RepairUnit.CustomerDecision.REPAIR,
                "reason": "Клиент согласовал",
                "assignee": self.employee.id,
            },
            format="json",
        )

        self.assertEqual(sales_response.status_code, 200)
        second_unit.refresh_from_db()
        line.refresh_from_db()
        self.assertEqual(second_unit.customer_decision, RepairUnit.CustomerDecision.REPAIR)
        self.assertEqual(second_unit.status, RepairUnit.Status.APPROVED_REPAIR)
        self.assertFalse(RepairTask.objects.filter(repair_line=line).exists())
        self.assertIsNone(sales_response.data["created_task"])

    def test_mixed_warranty_request_waits_for_non_warranty_sales_only(self):
        request, first_line = self._create_request(
            sales_assignee=self.sales,
            client_name="Mixed warranty",
        )
        second_line = RepairRequestLine.objects.create(
            repair_request=request,
            line_no=2,
            equipment_name="LED module",
            quantity=Decimal("2.000"),
        )
        units = [
            RepairUnit.objects.create(
                repair_line=first_line,
                unit_no=1,
                number="SRV-0464-01",
                status=RepairUnit.Status.DIAGNOSTICS,
                defect_description="Defect 1",
                failure_reason="Reason 1",
                repair_recommendation="Repair 1",
                warranty_status=RepairUnit.WarrantyStatus.NON_WARRANTY,
            ),
            RepairUnit.objects.create(
                repair_line=first_line,
                unit_no=2,
                number="SRV-0464-02",
                status=RepairUnit.Status.DIAGNOSTICS,
                defect_description="Defect 2",
                failure_reason="Reason 2",
                repair_recommendation="Repair 2",
                warranty_status=RepairUnit.WarrantyStatus.WARRANTY,
            ),
            RepairUnit.objects.create(
                repair_line=second_line,
                unit_no=3,
                number="SRV-0464-03",
                status=RepairUnit.Status.DIAGNOSTICS,
                defect_description="Defect 3",
                failure_reason="Reason 3",
                repair_recommendation="Repair 3",
                warranty_status=RepairUnit.WarrantyStatus.WARRANTY,
            ),
            RepairUnit.objects.create(
                repair_line=second_line,
                unit_no=4,
                number="SRV-0464-04",
                status=RepairUnit.Status.DIAGNOSTICS,
                defect_description="Defect 4",
                failure_reason="Reason 4",
                repair_recommendation="Repair 4",
                warranty_status=RepairUnit.WarrantyStatus.WARRANTY,
            ),
        ]

        sync_repair_line_status_from_units(first_line)
        sync_repair_line_status_from_units(second_line)
        sync_repair_request_status(request)
        request.refresh_from_db()
        first_line.refresh_from_db()
        second_line.refresh_from_db()

        self.assertEqual(first_line.status, RepairRequestLine.Status.DIAGNOSTICS)
        self.assertEqual(second_line.status, RepairRequestLine.Status.WARRANTY_REPAIR)
        self.assertEqual(request.status, RepairRequest.Status.DIAGNOSTICS)

        self.client.force_authenticate(user=self.dispatcher)
        response = self.client.post(f"/api/repairs/requests/{request.id}/send-to-sales/")

        self.assertEqual(response.status_code, 200)
        request.refresh_from_db()
        first_line.refresh_from_db()
        second_line.refresh_from_db()
        for unit in units:
            unit.refresh_from_db()
        self.assertEqual(request.status, RepairRequest.Status.WAITING_SALES_DECISION)
        self.assertEqual(first_line.status, RepairRequestLine.Status.WAITING_SALES_DECISION)
        self.assertEqual(second_line.status, RepairRequestLine.Status.WARRANTY_REPAIR)
        self.assertEqual(units[0].status, RepairUnit.Status.WAITING_SALES_DECISION)
        self.assertEqual(units[1].status, RepairUnit.Status.DIAGNOSTICS)
        self.assertEqual(units[2].status, RepairUnit.Status.DIAGNOSTICS)
        self.assertEqual(units[3].status, RepairUnit.Status.DIAGNOSTICS)

    def test_unit_sales_decision_repair_without_assignee_does_not_create_task(self):
        request, line = self._create_request(sales_assignee=self.sales, client_name="Unit sales without assignee")
        unit = RepairUnit.objects.create(
            repair_line=line,
            unit_no=1,
            number="СЦ-0504-01",
            status=RepairUnit.Status.WAITING_SALES_DECISION,
            defect_description="Не запускается",
            failure_reason="Сгорел блок питания",
            repair_recommendation="Заменить блок питания",
            warranty_status=RepairUnit.WarrantyStatus.NON_WARRANTY,
        )
        line.status = RepairRequestLine.Status.WAITING_SALES_DECISION
        line.save(update_fields=["status", "updated_at"])
        request.status = RepairRequest.Status.WAITING_SALES_DECISION
        request.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(user=self.sales)

        response = self.client.post(
            f"/api/repairs/units/{unit.id}/sales-decision/",
            {
                "decision": RepairUnit.CustomerDecision.REPAIR,
                "reason": "Клиент согласовал",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        unit.refresh_from_db()
        line.refresh_from_db()
        request.refresh_from_db()
        self.assertEqual(unit.customer_decision, RepairUnit.CustomerDecision.REPAIR)
        self.assertEqual(unit.status, RepairUnit.Status.APPROVED_REPAIR)
        self.assertEqual(line.status, RepairRequestLine.Status.APPROVED_REPAIR)
        self.assertEqual(request.status, RepairRequest.Status.REPAIR_APPROVED)
        self.assertFalse(RepairTask.objects.filter(repair_line=line).exists())
        self.assertIsNone(response.data["created_task"])

    def test_dispatcher_creates_one_task_for_repair_line_quantity(self):
        repair_request, line = self._create_request(client_name="Line-level task")
        line.quantity = Decimal("5.000")
        line.status = RepairRequestLine.Status.APPROVED_REPAIR
        line.customer_decision = RepairRequestLine.CustomerDecision.REPAIR
        line.save(update_fields=["quantity", "status", "customer_decision", "updated_at"])
        repair_request.status = RepairRequest.Status.REPAIR_APPROVED
        repair_request.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/repairs/tasks/",
            {
                "repair_line": line.id,
                "assignee": self.employee.id,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        task = RepairTask.objects.get(repair_line=line)
        line.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(task.assignee, self.employee)
        self.assertEqual(task.planned_quantity, Decimal("5.000"))
        self.assertEqual(task.status, RepairTask.Status.ASSIGNED)
        self.assertEqual(line.status, RepairRequestLine.Status.REPAIRING)
        self.assertEqual(repair_request.status, RepairRequest.Status.IN_REPAIR)
        self.assertTrue(
            RepairRequestEvent.objects.filter(
                repair_request=repair_request,
                repair_line=line,
                repair_task=task,
                event_type=RepairRequestEvent.EventType.REPAIR_TASK_CREATED,
            ).exists()
        )

    def test_dispatcher_task_create_requires_repairable_line_without_open_task(self):
        waiting_request, waiting_line = self._create_request(client_name="Waiting")
        approved_request, approved_line = self._create_request(client_name="Duplicate")
        approved_line.status = RepairRequestLine.Status.APPROVED_REPAIR
        approved_line.customer_decision = RepairRequestLine.CustomerDecision.REPAIR
        approved_line.save(update_fields=["status", "customer_decision", "updated_at"])
        RepairTask.objects.create(repair_line=approved_line, assignee=self.employee)
        self.client.force_authenticate(user=self.dispatcher)

        waiting_response = self.client.post(
            "/api/repairs/tasks/",
            {"repair_line": waiting_line.id, "assignee": self.employee.id},
            format="json",
        )
        duplicate_response = self.client.post(
            "/api/repairs/tasks/",
            {"repair_line": approved_line.id, "assignee": self.other_employee.id},
            format="json",
        )

        self.assertEqual(waiting_response.status_code, 400)
        self.assertEqual(duplicate_response.status_code, 400)
        waiting_request.refresh_from_db()
        approved_request.refresh_from_db()
        self.assertEqual(waiting_request.status, RepairRequest.Status.RECEIVED)
        self.assertEqual(approved_request.status, RepairRequest.Status.RECEIVED)
        self.assertEqual(RepairTask.objects.filter(repair_line=approved_line).count(), 1)

    def test_non_dispatchers_cannot_write_repair_requests(self):
        repair_request, line = self._create_request(sales_assignee=self.sales)
        RepairTask.objects.create(repair_line=line, assignee=self.employee)

        for user in [self.sales, self.employee]:
            self.client.force_authenticate(user=user)
            create_response = self.client.post(
                "/api/repairs/requests/",
                {"client_name": "Blocked", "lines": [{"equipment_name": "Pump"}]},
                format="json",
            )
            patch_response = self.client.patch(
                f"/api/repairs/requests/{repair_request.id}/",
                {"notes": "Blocked update"},
                format="json",
            )
            delete_response = self.client.delete(f"/api/repairs/requests/{repair_request.id}/")

            self.assertEqual(create_response.status_code, 403)
            self.assertEqual(patch_response.status_code, 403)
            self.assertEqual(delete_response.status_code, 403)

    def test_nested_request_create_rejects_duplicate_line_numbers(self):
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/repairs/requests/",
            {
                "client_name": "Acme",
                "lines": [
                    {"line_no": 1, "equipment_name": "Laser cutter"},
                    {"line_no": 1, "equipment_name": "Power supply"},
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RepairRequest.objects.filter(client_name="Acme").count(), 0)

    def test_request_update_rejects_nested_lines(self):
        repair_request, _ = self._create_request()
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.patch(
            f"/api/repairs/requests/{repair_request.id}/",
            {"lines": [{"equipment_name": "Unexpected"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_diagnostics_records_warranty_and_non_warranty_outcomes(self):
        _, warranty_line = self._create_request(client_name="Warranty")
        non_warranty_request, non_warranty_line = self._create_request(client_name="Paid")
        self.client.force_authenticate(user=self.dispatcher)

        warranty_response = self.client.post(
            f"/api/repairs/lines/{warranty_line.id}/diagnostics/",
            {
                "is_warranty": True,
                "failure_reason": "Factory defect",
                "notes": "Covered by warranty",
                "photos": ["warranty-photo.jpg"],
            },
            format="json",
        )
        non_warranty_response = self.client.post(
            f"/api/repairs/lines/{non_warranty_line.id}/diagnostics/",
            {
                "is_warranty": False,
                "failure_reason": "Impact damage",
                "notes": "Client approval required",
                "photos": ["damage-photo.jpg"],
            },
            format="json",
        )

        self.assertEqual(warranty_response.status_code, 200)
        self.assertEqual(non_warranty_response.status_code, 200)
        warranty_line.refresh_from_db()
        non_warranty_line.refresh_from_db()
        non_warranty_request.refresh_from_db()
        self.assertEqual(warranty_line.warranty_status, RepairRequestLine.WarrantyStatus.WARRANTY)
        self.assertEqual(warranty_line.status, RepairRequestLine.Status.WARRANTY_REPAIR)
        self.assertEqual(warranty_line.failure_reason, "Factory defect")
        self.assertEqual(warranty_line.diagnostics_result, "Covered by warranty")
        self.assertEqual(non_warranty_line.warranty_status, RepairRequestLine.WarrantyStatus.NON_WARRANTY)
        self.assertEqual(non_warranty_line.status, RepairRequestLine.Status.WAITING_SALES_DECISION)
        self.assertEqual(non_warranty_request.status, RepairRequest.Status.WAITING_SALES_DECISION)
        event = RepairRequestEvent.objects.filter(
            repair_request=non_warranty_request,
            repair_line=non_warranty_line,
            event_type=RepairRequestEvent.EventType.DIAGNOSTICS_RECORDED,
        ).latest("created_at")
        self.assertEqual(event.metadata["photos"], ["damage-photo.jpg"])

    def test_assigned_employee_can_record_diagnostics(self):
        _, line = self._create_request()
        RepairTask.objects.create(repair_line=line, assignee=self.employee)
        self.client.force_authenticate(user=self.employee)

        response = self.client.post(
            f"/api/repairs/lines/{line.id}/diagnostics/",
            {"is_warranty": True, "notes": "Confirmed warranty"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        line.refresh_from_db()
        self.assertEqual(line.status, RepairRequestLine.Status.WARRANTY_REPAIR)
        self.assertEqual(line.diagnostics_result, "Confirmed warranty")

    def test_unrelated_employee_cannot_record_diagnostics(self):
        repair_request, line = self._create_request()
        other_line = RepairRequestLine.objects.create(
            repair_request=repair_request,
            line_no=2,
            equipment_name="Control board",
            quantity=Decimal("1.000"),
        )
        RepairTask.objects.create(repair_line=line, assignee=self.employee)
        RepairTask.objects.create(repair_line=other_line, assignee=self.other_employee)
        self.client.force_authenticate(user=self.other_employee)

        response = self.client.post(
            f"/api/repairs/lines/{line.id}/diagnostics/",
            {"is_warranty": True, "notes": "Should not pass"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_sales_decision_repair_approves_line_without_task(self):
        repair_request, line = self._create_request(sales_assignee=self.sales)
        line.status = RepairRequestLine.Status.WAITING_SALES_DECISION
        line.warranty_status = RepairRequestLine.WarrantyStatus.NON_WARRANTY
        line.failure_reason = "Out of warranty"
        line.save(update_fields=["status", "warranty_status", "failure_reason", "updated_at"])
        self.client.force_authenticate(user=self.sales)

        response = self.client.post(
            f"/api/repairs/lines/{line.id}/sales-decision/",
            {
                "decision": RepairRequestLine.CustomerDecision.REPAIR,
                "reason": "Customer approved",
                "assignee": self.employee.id,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        line.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(line.customer_decision, RepairRequestLine.CustomerDecision.REPAIR)
        self.assertEqual(line.status, RepairRequestLine.Status.APPROVED_REPAIR)
        self.assertEqual(repair_request.status, RepairRequest.Status.REPAIR_APPROVED)
        self.assertFalse(RepairTask.objects.filter(repair_line=line).exists())
        self.assertIsNone(response.data["created_task"])

    def test_sales_decision_requires_waiting_non_warranty_line(self):
        received_request, received_line = self._create_request(
            sales_assignee=self.sales,
            client_name="Received",
        )
        warranty_request, warranty_line = self._create_request(
            sales_assignee=self.sales,
            client_name="Warranty",
        )
        warranty_line.status = RepairRequestLine.Status.WAITING_SALES_DECISION
        warranty_line.warranty_status = RepairRequestLine.WarrantyStatus.WARRANTY
        warranty_line.save(update_fields=["status", "warranty_status", "updated_at"])
        self.client.force_authenticate(user=self.sales)

        received_response = self.client.post(
            f"/api/repairs/lines/{received_line.id}/sales-decision/",
            {
                "decision": RepairRequestLine.CustomerDecision.REPAIR,
                "assignee": self.employee.id,
            },
            format="json",
        )
        warranty_response = self.client.post(
            f"/api/repairs/lines/{warranty_line.id}/sales-decision/",
            {
                "decision": RepairRequestLine.CustomerDecision.REPAIR,
                "assignee": self.employee.id,
            },
            format="json",
        )

        self.assertEqual(received_response.status_code, 400)
        self.assertEqual(warranty_response.status_code, 400)
        received_line.refresh_from_db()
        warranty_line.refresh_from_db()
        received_request.refresh_from_db()
        warranty_request.refresh_from_db()
        self.assertEqual(received_line.status, RepairRequestLine.Status.RECEIVED)
        self.assertEqual(warranty_line.customer_decision, RepairRequestLine.CustomerDecision.UNKNOWN)
        self.assertEqual(received_request.status, RepairRequest.Status.RECEIVED)
        self.assertEqual(warranty_request.status, RepairRequest.Status.RECEIVED)

    def test_sales_decision_cannot_be_repeated(self):
        repair_request, line = self._create_request(sales_assignee=self.sales)
        line.status = RepairRequestLine.Status.WAITING_SALES_DECISION
        line.warranty_status = RepairRequestLine.WarrantyStatus.NON_WARRANTY
        line.failure_reason = "Out of warranty"
        line.save(update_fields=["status", "warranty_status", "failure_reason", "updated_at"])
        self.client.force_authenticate(user=self.sales)

        first_response = self.client.post(
            f"/api/repairs/lines/{line.id}/sales-decision/",
            {
                "decision": RepairRequestLine.CustomerDecision.REPAIR,
                "reason": "Customer approved",
                "assignee": self.employee.id,
            },
            format="json",
        )
        repeated_response = self.client.post(
            f"/api/repairs/lines/{line.id}/sales-decision/",
            {
                "decision": RepairRequestLine.CustomerDecision.REPAIR,
                "reason": "Customer approved again",
                "assignee": self.employee.id,
            },
            format="json",
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(repeated_response.status_code, 400)
        self.assertFalse(RepairTask.objects.filter(repair_line=line).exists())
        repair_request.refresh_from_db()
        self.assertEqual(repair_request.status, RepairRequest.Status.REPAIR_APPROVED)

    def test_sales_decision_return_unrepaired_marks_ready_without_task(self):
        repair_request, line = self._create_request(sales_assignee=self.sales)
        line.status = RepairRequestLine.Status.WAITING_SALES_DECISION
        line.warranty_status = RepairRequestLine.WarrantyStatus.NON_WARRANTY
        line.failure_reason = "Out of warranty"
        line.save(update_fields=["status", "warranty_status", "failure_reason", "updated_at"])
        self.client.force_authenticate(user=self.sales)

        response = self.client.post(
            f"/api/repairs/lines/{line.id}/sales-decision/",
            {
                "decision": RepairRequestLine.CustomerDecision.RETURN_UNREPAIRED,
                "reason": "Customer declined",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        line.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(line.customer_decision, RepairRequestLine.CustomerDecision.RETURN_UNREPAIRED)
        self.assertEqual(line.status, RepairRequestLine.Status.RETURN_UNREPAIRED)
        self.assertEqual(repair_request.status, RepairRequest.Status.COMPLETED)
        self.assertFalse(RepairTask.objects.filter(repair_line=line).exists())
        self.assertIsNone(response.data["created_task"])

    def test_direct_task_patch_cannot_bypass_status_workflow(self):
        repair_request, line = self._create_request()
        repair_request.status = RepairRequest.Status.IN_REPAIR
        repair_request.save(update_fields=["status", "updated_at"])
        line.status = RepairRequestLine.Status.REPAIRING
        line.save(update_fields=["status", "updated_at"])
        task = RepairTask.objects.create(
            repair_line=line,
            assignee=self.employee,
            planned_quantity=Decimal("1.000"),
        )
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.patch(
            f"/api/repairs/tasks/{task.id}/",
            {
                "status": RepairTask.Status.DONE,
                "actual_quantity": "1.000",
                "notes": "Direct patch should not finish",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        line.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(task.status, RepairTask.Status.ASSIGNED)
        self.assertEqual(task.actual_quantity, Decimal("0.000"))
        self.assertEqual(line.status, RepairRequestLine.Status.REPAIRING)
        self.assertEqual(repair_request.status, RepairRequest.Status.IN_REPAIR)
        self.assertFalse(RepairTaskExecution.objects.filter(task=task).exists())

    def test_employee_done_task_marks_line_and_request_ready(self):
        repair_request, line = self._create_request()
        line.status = RepairRequestLine.Status.REPAIRING
        line.save(update_fields=["status", "updated_at"])
        task = RepairTask.objects.create(
            repair_line=line,
            assignee=self.employee,
            planned_quantity=Decimal("1.000"),
        )
        self.client.force_authenticate(user=self.employee)

        response = self.client.post(
            f"/api/repairs/tasks/{task.id}/status/",
            {"status": RepairTask.Status.DONE, "quantity_done": "1.000", "notes": "Fixed"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        line.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(task.status, RepairTask.Status.DONE)
        self.assertEqual(task.actual_quantity, Decimal("1.000"))
        self.assertEqual(line.status, RepairRequestLine.Status.REPAIRED)
        self.assertEqual(repair_request.status, RepairRequest.Status.COMPLETED)
        execution = task.executions.get()
        self.assertEqual(execution.employee, self.employee)
        self.assertEqual(execution.quantity_done, Decimal("1.000"))

    def test_dispatcher_can_mark_completed_request_shipped(self):
        repair_request, line = self._create_request()
        line.status = RepairRequestLine.Status.REPAIRED
        line.save(update_fields=["status", "updated_at"])
        repair_request.status = RepairRequest.Status.COMPLETED
        repair_request.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(f"/api/repairs/requests/{repair_request.id}/ship/")

        self.assertEqual(response.status_code, 200)
        repair_request.refresh_from_db()
        self.assertEqual(repair_request.status, RepairRequest.Status.SHIPPED)
        self.assertTrue(
            RepairRequestEvent.objects.filter(
                repair_request=repair_request,
                event_type=RepairRequestEvent.EventType.SHIPPED,
            ).exists()
        )

    def test_done_task_rejects_zero_quantity(self):
        repair_request, line = self._create_request()
        repair_request.status = RepairRequest.Status.IN_REPAIR
        repair_request.save(update_fields=["status", "updated_at"])
        line.status = RepairRequestLine.Status.REPAIRING
        line.save(update_fields=["status", "updated_at"])
        task = RepairTask.objects.create(
            repair_line=line,
            assignee=self.employee,
            planned_quantity=Decimal("1.000"),
        )
        self.client.force_authenticate(user=self.employee)

        response = self.client.post(
            f"/api/repairs/tasks/{task.id}/status/",
            {"status": RepairTask.Status.DONE, "quantity_done": "0.000"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        task.refresh_from_db()
        line.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(task.status, RepairTask.Status.ASSIGNED)
        self.assertEqual(task.actual_quantity, Decimal("0.000"))
        self.assertEqual(line.status, RepairRequestLine.Status.REPAIRING)
        self.assertEqual(repair_request.status, RepairRequest.Status.IN_REPAIR)
        self.assertFalse(RepairTaskExecution.objects.filter(task=task).exists())

    def test_done_task_rejects_overcount_quantity(self):
        repair_request, line = self._create_request()
        repair_request.status = RepairRequest.Status.IN_REPAIR
        repair_request.save(update_fields=["status", "updated_at"])
        line.status = RepairRequestLine.Status.REPAIRING
        line.save(update_fields=["status", "updated_at"])
        task = RepairTask.objects.create(
            repair_line=line,
            assignee=self.employee,
            planned_quantity=Decimal("1.000"),
        )
        self.client.force_authenticate(user=self.employee)

        response = self.client.post(
            f"/api/repairs/tasks/{task.id}/status/",
            {"status": RepairTask.Status.DONE, "quantity_done": "2.000"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        task.refresh_from_db()
        line.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(task.status, RepairTask.Status.ASSIGNED)
        self.assertEqual(task.actual_quantity, Decimal("0.000"))
        self.assertEqual(line.status, RepairRequestLine.Status.REPAIRING)
        self.assertEqual(repair_request.status, RepairRequest.Status.IN_REPAIR)
        self.assertFalse(RepairTaskExecution.objects.filter(task=task).exists())

    def test_done_task_rejects_repeated_terminal_completion(self):
        repair_request, line = self._create_request()
        line.status = RepairRequestLine.Status.REPAIRING
        line.save(update_fields=["status", "updated_at"])
        task = RepairTask.objects.create(
            repair_line=line,
            assignee=self.employee,
            planned_quantity=Decimal("1.000"),
        )
        self.client.force_authenticate(user=self.employee)

        first_response = self.client.post(
            f"/api/repairs/tasks/{task.id}/status/",
            {"status": RepairTask.Status.DONE, "quantity_done": "1.000"},
            format="json",
        )
        second_response = self.client.post(
            f"/api/repairs/tasks/{task.id}/status/",
            {"status": RepairTask.Status.DONE, "quantity_done": "1.000"},
            format="json",
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 400)
        task.refresh_from_db()
        repair_request.refresh_from_db()
        self.assertEqual(task.status, RepairTask.Status.DONE)
        self.assertEqual(task.actual_quantity, Decimal("1.000"))
        self.assertEqual(repair_request.status, RepairRequest.Status.COMPLETED)
        self.assertEqual(RepairTaskExecution.objects.filter(task=task).count(), 1)

    def test_request_visibility_for_sales_and_employee(self):
        sales_request, sales_line = self._create_request(
            sales_assignee=self.sales,
            client_name="Assigned sales",
        )
        actionable_request, actionable_line = self._create_request(client_name="Actionable")
        ready_request, ready_line = self._create_request(
            sales_assignee=self.other_sales,
            client_name="Ready",
        )
        employee_request, employee_line = self._create_request(client_name="Employee")
        other_sales_waiting_request, other_sales_waiting_line = self._create_request(
            sales_assignee=self.other_sales,
            client_name="Other sales waiting",
        )
        for line in [sales_line, actionable_line, other_sales_waiting_line]:
            line.status = RepairRequestLine.Status.WAITING_SALES_DECISION
            line.warranty_status = RepairRequestLine.WarrantyStatus.NON_WARRANTY
            line.failure_reason = "Needs approval"
            line.save(update_fields=["status", "warranty_status", "failure_reason", "updated_at"])
        for request in [sales_request, actionable_request, other_sales_waiting_request]:
            request.status = RepairRequest.Status.WAITING_SALES_DECISION
            request.save(update_fields=["status", "updated_at"])
        ready_line.status = RepairRequestLine.Status.REPAIRED
        ready_line.save(update_fields=["status", "updated_at"])
        ready_request.status = RepairRequest.Status.READY_FOR_PICKUP
        ready_request.save(update_fields=["status", "updated_at"])
        RepairTask.objects.create(repair_line=employee_line, assignee=self.employee)
        ready_task = RepairTask.objects.create(repair_line=ready_line, assignee=self.other_employee)

        self.client.force_authenticate(user=self.sales)
        sales_response = self.client.get("/api/repairs/requests/")
        sales_tasks_response = self.client.get("/api/repairs/tasks/")

        self.client.force_authenticate(user=self.employee)
        employee_response = self.client.get("/api/repairs/requests/")

        self.assertEqual(sales_response.status_code, 200)
        self.assertEqual(sales_tasks_response.status_code, 200)
        self.assertEqual(employee_response.status_code, 200)
        self.assertEqual(
            {item["id"] for item in sales_response.data["results"]},
            {
                sales_request.id,
                actionable_request.id,
                employee_request.id,
                ready_request.id,
                other_sales_waiting_request.id,
            },
        )
        self.assertIn(
            ready_task.id,
            {item["id"] for item in sales_tasks_response.data["results"]},
        )
        self.assertEqual(
            {item["id"] for item in employee_response.data["results"]},
            {employee_request.id},
        )
