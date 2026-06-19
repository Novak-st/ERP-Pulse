import shutil
from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.common.models import FileAttachment
from apps.inventory.models import InventoryMovement, StockBalance
from apps.logistics.models import LogisticsTask
from apps.purchasing.models import (
    PurchaseRequest,
    PurchaseRequestEvent,
    PurchaseRequestLine,
    PurchaseTag,
)
from apps.warehouses.models import Warehouse


class PurchaseModelTests(TestCase):
    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="Piece", symbol="pc")
        self.category = ItemCategory.objects.create(name="Materials")
        self.item = Item.objects.create(
            sku="PUR-MAT-001",
            name="Purchase material",
            category=self.category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="PUR", name="Purchasing")
        self.creator = User.objects.create_user(
            username="purchase-creator",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )

    def test_purchase_request_generates_number_and_line_progress(self):
        request = PurchaseRequest.objects.create(created_by=self.creator)
        line = PurchaseRequestLine.objects.create(
            purchase_request=request,
            item=self.item,
            warehouse=self.warehouse,
            ordered_quantity=Decimal("10.000"),
        )

        self.assertTrue(request.number.startswith("PR-"))
        self.assertEqual(line.received_quantity, Decimal("0.000"))
        self.assertFalse(request.is_fully_received)


@override_settings(MEDIA_ROOT=settings.BASE_DIR / "test_media")
class PurchaseApiTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        media_root = settings.MEDIA_ROOT
        super().tearDownClass()
        shutil.rmtree(media_root, ignore_errors=True)

    def setUp(self):
        self.unit = UnitOfMeasure.objects.create(name="API Piece", symbol="api-pc")
        self.category = ItemCategory.objects.create(name="API Materials")
        self.item = Item.objects.create(
            sku="PUR-API-MAT-001",
            name="API purchase material",
            category=self.category,
            base_unit=self.unit,
        )
        self.second_item = Item.objects.create(
            sku="PUR-API-MAT-002",
            name="Second API purchase material",
            category=self.category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="PUR-API", name="API purchasing")
        self.dispatcher = User.objects.create_user(
            username="purchase-dispatcher",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        self.creator = User.objects.create_user(
            username="purchase-creator-api",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.assignee = User.objects.create_user(
            username="purchase-assignee",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.logistics_user = User.objects.create_user(
            username="purchase-logistics",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.logistics_user.ensure_role(User.ROLE_LOGISTICS)
        self.unrelated = User.objects.create_user(
            username="purchase-unrelated",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.tag = PurchaseTag.objects.create(name="Urgent", color="#dc2626")
        self._grant_purchases_access(
            self.dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        self._grant_module_access(
            self.dispatcher,
            module=ModuleAccessRule.Module.LOGISTICS,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        for user in (self.creator, self.assignee):
            self._grant_purchases_access(
                user,
                view_scope=ModuleAccessRule.Scope.OWN,
                action_scope=ModuleAccessRule.Scope.OWN,
            )

    def _create_request(self):
        request = PurchaseRequest.objects.create(
            created_by=self.creator,
            supplier_text="Supplier text",
        )
        request.assignees.add(self.assignee)
        request.tags.add(self.tag)
        PurchaseRequestLine.objects.create(
            purchase_request=request,
            item=self.item,
            warehouse=self.warehouse,
            ordered_quantity=Decimal("10.000"),
        )
        return request

    def _grant_purchases_access(
        self,
        user,
        *,
        view_scope=ModuleAccessRule.Scope.ALL,
        action_scope=ModuleAccessRule.Scope.ALL,
        can_delete=False,
    ):
        return self._grant_module_access(
            user,
            module=ModuleAccessRule.Module.PURCHASES,
            view_scope=view_scope,
            action_scope=action_scope,
            can_delete=can_delete,
        )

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

    def test_creator_can_create_request_with_lines_assignees_and_tags(self):
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/purchasing/requests/",
            {
                "title": "PCB components for May batch",
                "supplier_text": "Free text supplier",
                "assignees": [self.assignee.id],
                "tags": [self.tag.id],
                "lines": [
                    {
                        "item": self.item.id,
                        "warehouse": self.warehouse.id,
                        "ordered_quantity": "5.000",
                        "notes": "Need it this week",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["title"], "PCB components for May batch")
        self.assertTrue(response.data["number"].startswith("PR-"))
        self.assertEqual(response.data["status"], "new")
        self.assertEqual(response.data["created_by"], self.creator.id)
        self.assertEqual(response.data["lines"][0]["received_quantity"], "0.000")
        self.assertEqual(response.data["assignees"], [self.assignee.id])
        self.assertEqual(response.data["tags"], [self.tag.id])
        event = PurchaseRequestEvent.objects.get(purchase_request_id=response.data["id"])
        self.assertEqual(event.event_type, PurchaseRequestEvent.EventType.CREATED)
        self.assertEqual(event.actor, self.creator)

    def test_request_includes_linked_logistics_task_after_status_changes(self):
        request = self._create_request()
        request.status = PurchaseRequest.Status.PICKUP
        request.save(update_fields=["status", "updated_at"])
        task = LogisticsTask.objects.create(
            title="Pickup linked purchase",
            status=LogisticsTask.Status.DELIVERED,
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date="2026-06-08",
            address_text="Warehouse pickup address",
            purchase_request=request,
        )
        self.client.force_authenticate(user=self.dispatcher)

        move_response = self.client.patch(
            f"/api/purchasing/requests/{request.id}/",
            {"status": PurchaseRequest.Status.RECEIVED},
            format="json",
        )
        list_response = self.client.get("/api/purchasing/requests/")

        self.assertEqual(move_response.status_code, 200)
        self.assertEqual(move_response.data["logistics_task"]["id"], task.id)
        self.assertEqual(move_response.data["logistics_task"]["status"], "delivered")
        self.assertEqual(move_response.data["logistics_task"]["assignee_username"], self.logistics_user.username)
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["results"][0]["logistics_task"]["id"], task.id)

    def test_status_move_records_history_event_and_exposes_timeline(self):
        request = self._create_request()
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.patch(
            f"/api/purchasing/requests/{request.id}/",
            {"status": PurchaseRequest.Status.PICKUP},
            format="json",
        )
        events_response = self.client.get(f"/api/purchasing/requests/{request.id}/events/")

        self.assertEqual(response.status_code, 200)
        event = PurchaseRequestEvent.objects.get(
            purchase_request=request,
            event_type=PurchaseRequestEvent.EventType.STATUS_CHANGED,
        )
        self.assertEqual(event.actor, self.dispatcher)
        self.assertEqual(event.metadata["from"], PurchaseRequest.Status.NEW)
        self.assertEqual(event.metadata["to"], PurchaseRequest.Status.PICKUP)
        self.assertEqual(events_response.status_code, 200)
        self.assertEqual(events_response.data[0]["event_type"], PurchaseRequestEvent.EventType.STATUS_CHANGED)
        self.assertEqual(events_response.data[0]["actor_username"], self.dispatcher.username)

    def test_visibility_is_limited_to_dispatcher_creator_and_assignees(self):
        request = self._create_request()

        self.client.force_authenticate(user=self.unrelated)
        unrelated_response = self.client.get("/api/purchasing/requests/")

        self.client.force_authenticate(user=self.assignee)
        assignee_response = self.client.get("/api/purchasing/requests/")

        self.client.force_authenticate(user=self.dispatcher)
        dispatcher_response = self.client.get("/api/purchasing/requests/")

        self.assertEqual(unrelated_response.status_code, 200)
        self.assertEqual(unrelated_response.data["count"], 0)
        self.assertEqual(assignee_response.data["results"][0]["id"], request.id)
        self.assertEqual(dispatcher_response.data["results"][0]["id"], request.id)

    def test_own_purchases_access_lists_owned_and_assigned_requests_only(self):
        own_request = self._create_request()
        created_request = PurchaseRequest.objects.create(created_by=self.assignee, title="Assignee created")
        unrelated_request = PurchaseRequest.objects.create(created_by=self.unrelated, title="Hidden")
        self.client.force_authenticate(user=self.assignee)

        list_response = self.client.get("/api/purchasing/requests/")
        update_response = self.client.patch(
            f"/api/purchasing/requests/{unrelated_request.id}/",
            {"title": "Blocked"},
            format="json",
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(
            {request["id"] for request in list_response.data["results"]},
            {own_request.id, created_request.id},
        )
        self.assertIn(update_response.status_code, {403, 404})
        unrelated_request.refresh_from_db()
        self.assertEqual(unrelated_request.title, "Hidden")

    def test_read_only_purchases_access_can_read_but_not_mutate_or_confirm_receipt(self):
        request = self._create_request()
        request.status = PurchaseRequest.Status.RECEIVED
        request.save(update_fields=["status", "updated_at"])
        line = request.lines.get()
        viewer = User.objects.create_user(username="purchase-viewer", password="password")
        self._grant_purchases_access(
            viewer,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=viewer)

        list_response = self.client.get("/api/purchasing/requests/")
        detail_response = self.client.get(f"/api/purchasing/requests/{request.id}/")
        create_response = self.client.post(
            "/api/purchasing/requests/",
            {"title": "Blocked create"},
            format="json",
        )
        update_response = self.client.patch(
            f"/api/purchasing/requests/{request.id}/",
            {"title": "Blocked update"},
            format="json",
        )
        receipt_response = self.client.post(
            f"/api/purchasing/requests/{request.id}/confirm_receipt/",
            {"lines": [{"line": line.id, "quantity": "1.000"}]},
            format="json",
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(receipt_response.status_code, 403)
        request.refresh_from_db()
        line.refresh_from_db()
        self.assertNotEqual(request.title, "Blocked update")
        self.assertEqual(line.received_quantity, Decimal("0.000"))

    def test_no_purchases_view_scope_sees_no_purchase_tags(self):
        blocked_user = User.objects.create_user(username="purchase-no-tags", password="password")
        self._grant_purchases_access(
            blocked_user,
            view_scope=ModuleAccessRule.Scope.NONE,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=blocked_user)

        response = self.client.get("/api/purchasing/tags/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_purchase_tags_require_action_scope_and_delete_permission(self):
        viewer = User.objects.create_user(username="purchase-tag-viewer", password="password")
        self._grant_purchases_access(
            viewer,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        purchaser = User.objects.create_user(username="purchase-tag-editor", password="password")
        self._grant_purchases_access(
            purchaser,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=False,
        )

        self.client.force_authenticate(user=viewer)
        create_response = self.client.post(
            "/api/purchasing/tags/",
            {"name": "Blocked tag", "color": "#111111"},
            format="json",
        )
        update_response = self.client.patch(
            f"/api/purchasing/tags/{self.tag.id}/",
            {"name": "Blocked update"},
            format="json",
        )

        self.client.force_authenticate(user=purchaser)
        allowed_update_response = self.client.patch(
            f"/api/purchasing/tags/{self.tag.id}/",
            {"name": "Allowed update"},
            format="json",
        )
        delete_response = self.client.delete(f"/api/purchasing/tags/{self.tag.id}/")

        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(allowed_update_response.status_code, 200)
        self.assertEqual(delete_response.status_code, 403)
        self.tag.refresh_from_db()
        self.assertEqual(self.tag.name, "Allowed update")

    def test_all_action_without_delete_can_mutate_but_not_delete_purchase_request(self):
        request = self._create_request()
        purchaser = User.objects.create_user(
            username="purchase-all-action-no-delete",
            password="password",
            role=User.ROLE_PURCHASER,
        )
        self._grant_purchases_access(
            purchaser,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=False,
        )
        self.client.force_authenticate(user=purchaser)

        update_response = self.client.patch(
            f"/api/purchasing/requests/{request.id}/",
            {"title": "Allowed update"},
            format="json",
        )
        delete_response = self.client.delete(f"/api/purchasing/requests/{request.id}/")

        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(delete_response.status_code, 403)
        request.refresh_from_db()
        self.assertEqual(request.title, "Allowed update")

    def test_all_action_without_delete_cannot_delete_purchase_request_line(self):
        request = self._create_request()
        line = request.lines.get()
        purchaser = User.objects.create_user(
            username="purchase-line-no-delete",
            password="password",
            role=User.ROLE_PURCHASER,
        )
        self._grant_purchases_access(
            purchaser,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=False,
        )
        self.client.force_authenticate(user=purchaser)

        response = self.client.delete(f"/api/purchasing/lines/{line.id}/")

        self.assertEqual(response.status_code, 403)
        self.assertTrue(PurchaseRequestLine.objects.filter(pk=line.pk).exists())

    def test_assignee_can_add_line_to_assigned_request(self):
        request = self._create_request()
        self.client.force_authenticate(user=self.assignee)

        response = self.client.post(
            "/api/purchasing/lines/",
            {
                "purchase_request": request.id,
                "item": self.item.id,
                "warehouse": self.warehouse.id,
                "ordered_quantity": "2.000",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["purchase_request"], request.id)
        self.assertEqual(request.lines.count(), 2)

    def test_purchase_lines_require_purchase_request_action_access(self):
        request = self._create_request()
        line = request.lines.get()
        viewer = User.objects.create_user(username="purchase-line-viewer", password="password")
        self._grant_purchases_access(
            viewer,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=viewer)

        create_response = self.client.post(
            "/api/purchasing/lines/",
            {
                "purchase_request": request.id,
                "item": self.second_item.id,
                "warehouse": self.warehouse.id,
                "ordered_quantity": "2.000",
            },
            format="json",
        )
        update_response = self.client.patch(
            f"/api/purchasing/lines/{line.id}/",
            {"ordered_quantity": "3.000"},
            format="json",
        )
        delete_response = self.client.delete(f"/api/purchasing/lines/{line.id}/")

        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        line.refresh_from_db()
        self.assertEqual(line.ordered_quantity, Decimal("10.000"))

    def test_creator_can_update_request_header_and_replace_lines_before_receipt(self):
        request = self._create_request()
        self.client.force_authenticate(user=self.creator)

        response = self.client.patch(
            f"/api/purchasing/requests/{request.id}/",
            {
                "title": "Updated purchase",
                "due_date": "2026-06-04",
                "assignees": [self.assignee.id],
                "tags": [],
                "notes": "Updated notes",
                "lines": [
                    {
                        "item": self.second_item.id,
                        "warehouse": self.warehouse.id,
                        "ordered_quantity": "7.000",
                        "notes": "Replacement line",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        request.refresh_from_db()
        self.assertEqual(request.title, "Updated purchase")
        self.assertEqual(request.notes, "Updated notes")
        self.assertEqual(request.lines.count(), 1)
        line = request.lines.get()
        self.assertEqual(line.item, self.second_item)
        self.assertEqual(line.ordered_quantity, Decimal("7.000"))

    def test_request_lines_cannot_be_replaced_after_receipt_started(self):
        request = self._create_request()
        line = request.lines.get()
        line.received_quantity = Decimal("1.000")
        line.save(update_fields=["received_quantity", "updated_at"])
        self.client.force_authenticate(user=self.creator)

        response = self.client.patch(
            f"/api/purchasing/requests/{request.id}/",
            {
                "lines": [
                    {
                        "item": self.second_item.id,
                        "warehouse": self.warehouse.id,
                        "ordered_quantity": "7.000",
                        "notes": "Replacement line",
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("lines", response.data)

    def test_purchase_messages_endpoint_is_removed(self):
        request = self._create_request()
        self.client.force_authenticate(user=self.creator)

        response = self.client.get(f"/api/purchasing/requests/{request.id}/messages/")

        self.assertEqual(response.status_code, 404)

    def test_visible_user_can_upload_request_attachment(self):
        request = self._create_request()
        self.client.force_authenticate(user=self.creator)
        upload = SimpleUploadedFile(
            "invoice.docx",
            b"purchase file",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

        response = self.client.post(
            f"/api/purchasing/requests/{request.id}/files/",
            {"files": upload},
            format="multipart",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data[0]["original_name"], "invoice.docx")
        self.assertEqual(response.data[0]["target_model"], "purchasing.purchaserequest")
        self.assertEqual(response.data[0]["object_id"], request.id)

        list_response = self.client.get(f"/api/purchasing/requests/{request.id}/files/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.data), 1)
        self.assertEqual(list_response.data[0]["uploaded_by"], self.creator.id)

    def test_visible_user_can_delete_request_attachment(self):
        request = self._create_request()
        self.client.force_authenticate(user=self.creator)
        upload = SimpleUploadedFile("invoice.pdf", b"purchase file", content_type="application/pdf")
        self.client.post(
            f"/api/purchasing/requests/{request.id}/files/",
            {"files": upload},
            format="multipart",
        )
        attachment = FileAttachment.objects.get(
            target_content_type=ContentType.objects.get_for_model(request, for_concrete_model=False),
            object_id=request.id,
        )

        response = self.client.delete(f"/api/purchasing/requests/{request.id}/files/{attachment.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(FileAttachment.objects.filter(pk=attachment.id).exists())
        list_response = self.client.get(f"/api/purchasing/requests/{request.id}/files/")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data, [])

    def test_purchase_action_none_cannot_confirm_receipt(self):
        request = self._create_request()
        request.status = PurchaseRequest.Status.RECEIVED
        request.save(update_fields=["status", "updated_at"])
        line = request.lines.get()
        viewer = User.objects.create_user(username="purchase-receipt-viewer", password="password")
        self._grant_purchases_access(
            viewer,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=viewer)

        response = self.client.post(
            f"/api/purchasing/requests/{request.id}/confirm_receipt/",
            {"lines": [{"line": line.id, "quantity": "1.000"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_purchases_action_all_can_confirm_receipt_without_dispatcher_role(self):
        request = self._create_request()
        request.status = PurchaseRequest.Status.RECEIVED
        request.save(update_fields=["status", "updated_at"])
        line = request.lines.get()
        purchaser = User.objects.create_user(
            username="purchase-receipt-purchaser",
            password="password",
            role=User.ROLE_PURCHASER,
        )
        self._grant_purchases_access(
            purchaser,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
        )
        self.client.force_authenticate(user=purchaser)

        response = self.client.post(
            f"/api/purchasing/requests/{request.id}/confirm_receipt/",
            {"lines": [{"line": line.id, "quantity": "1.000"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        line.refresh_from_db()
        self.assertEqual(line.received_quantity, Decimal("1.000"))

    def test_dispatcher_partial_and_full_receipt_updates_stock_and_status(self):
        request = self._create_request()
        request.status = PurchaseRequest.Status.RECEIVED
        request.save(update_fields=["status", "updated_at"])
        line = request.lines.get()
        self.client.force_authenticate(user=self.dispatcher)

        partial_response = self.client.post(
            f"/api/purchasing/requests/{request.id}/confirm_receipt/",
            {"lines": [{"line": line.id, "quantity": "4.000"}], "comment": "first box"},
            format="json",
        )

        self.assertEqual(partial_response.status_code, 200)
        line.refresh_from_db()
        request.refresh_from_db()
        self.assertEqual(line.received_quantity, Decimal("4.000"))
        self.assertEqual(request.status, PurchaseRequest.Status.RECEIVED)
        movement = InventoryMovement.objects.get(purchase_request_line=line)
        self.assertEqual(movement.quantity, Decimal("4.000"))
        self.assertEqual(movement.created_by, self.dispatcher)
        balance = StockBalance.objects.get(warehouse=self.warehouse, item=self.item)
        self.assertEqual(balance.quantity_on_hand, Decimal("4.000"))

        full_response = self.client.post(
            f"/api/purchasing/requests/{request.id}/confirm_receipt/",
            {"lines": [{"line": line.id, "quantity": "6.000"}]},
            format="json",
        )

        self.assertEqual(full_response.status_code, 200)
        request.refresh_from_db()
        line.refresh_from_db()
        self.assertEqual(line.received_quantity, Decimal("10.000"))
        self.assertEqual(request.status, PurchaseRequest.Status.CLOSED)
        receipt_events = PurchaseRequestEvent.objects.filter(
            purchase_request=request,
            event_type=PurchaseRequestEvent.EventType.RECEIPT_CONFIRMED,
        ).order_by("created_at", "id")
        close_event = PurchaseRequestEvent.objects.get(
            purchase_request=request,
            event_type=PurchaseRequestEvent.EventType.STATUS_CHANGED,
            metadata__to=PurchaseRequest.Status.CLOSED,
        )
        self.assertEqual(receipt_events.count(), 2)
        self.assertEqual(receipt_events.last().metadata["total_quantity"], "6.000")
        self.assertEqual(close_event.actor, self.dispatcher)

    def test_receipt_rejects_over_receipt(self):
        request = self._create_request()
        request.status = PurchaseRequest.Status.RECEIVED
        request.save(update_fields=["status", "updated_at"])
        line = request.lines.get()
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            f"/api/purchasing/requests/{request.id}/confirm_receipt/",
            {"lines": [{"line": line.id, "quantity": "11.000"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_receipt_requires_received_status(self):
        request = self._create_request()
        line = request.lines.get()
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            f"/api/purchasing/requests/{request.id}/confirm_receipt/",
            {"lines": [{"line": line.id, "quantity": "1.000"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    def test_logistics_create_and_delivery_records_request_history(self):
        request = self._create_request()
        request.status = PurchaseRequest.Status.PICKUP
        request.save(update_fields=["status", "updated_at"])
        self.client.force_authenticate(user=self.dispatcher)

        create_response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Pickup linked purchase",
                "assignee": self.logistics_user.id,
                "pickup_date": "2026-06-08",
                "address_text": "Warehouse pickup address",
                "purchase_request": request.id,
            },
            format="json",
        )
        task_id = create_response.data["id"]
        status_response = self.client.post(
            f"/api/logistics/tasks/{task_id}/status/",
            {"status": LogisticsTask.Status.DELIVERED},
            format="json",
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(status_response.status_code, 200)
        events = PurchaseRequestEvent.objects.filter(purchase_request=request).order_by("created_at", "id")
        self.assertEqual(
            [event.event_type for event in events],
            [
                PurchaseRequestEvent.EventType.LOGISTICS_TASK_CREATED,
                PurchaseRequestEvent.EventType.LOGISTICS_STATUS_CHANGED,
            ],
        )
        self.assertEqual(events[1].metadata["to"], LogisticsTask.Status.DELIVERED)
