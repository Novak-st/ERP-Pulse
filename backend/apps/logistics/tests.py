from datetime import timedelta
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import AccessGroup, ModuleAccessRule, User, UserAccessGroup
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.common.models import FileAttachment
from apps.logistics.models import LogisticsTag, LogisticsTask, LogisticsTaskEvent
from apps.purchasing.models import PurchaseRequest, PurchaseRequestLine
from apps.warehouses.models import Warehouse


class LogisticsModelTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            username="logistics-creator",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.logistics_user = User.objects.create_user(
            username="logistics-driver",
            password="password",
            role=User.ROLE_LOGISTICS,
        )

    def test_task_is_overdue_when_pickup_date_passed_and_not_delivered(self):
        task = LogisticsTask.objects.create(
            title="Pickup overdue",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate() - timedelta(days=1),
            address_text="Address",
        )

        self.assertTrue(task.is_overdue)

        task.status = LogisticsTask.Status.DELIVERED
        task.save(update_fields=["status", "updated_at"])

        self.assertFalse(task.is_overdue)


class LogisticsApiTests(APITestCase):
    def setUp(self):
        self.creator = User.objects.create_user(
            username="logistics-api-creator",
            password="password",
            role=User.ROLE_EMPLOYEE,
            full_name="Иван Создатель",
        )
        self.other_user = User.objects.create_user(
            username="logistics-api-other",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.dispatcher = User.objects.create_user(
            username="logistics-api-dispatcher",
            password="password",
            role=User.ROLE_DISPATCHER,
            full_name="Дарья Диспетчер",
        )
        self.logistics_user = User.objects.create_user(
            username="logistics-api-driver",
            password="password",
            role=User.ROLE_LOGISTICS,
            full_name="Лев Логист",
        )
        self.other_logistics_user = User.objects.create_user(
            username="logistics-api-other-driver",
            password="password",
            role=User.ROLE_LOGISTICS,
        )
        self._grant_logistics_access(
            self.creator,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        self._grant_logistics_access(
            self.dispatcher,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=True,
        )
        for user in (self.logistics_user, self.other_logistics_user):
            self._grant_logistics_access(
                user,
                view_scope=ModuleAccessRule.Scope.ALL,
                action_scope=ModuleAccessRule.Scope.OWN,
            )
        self._grant_logistics_access(
            self.other_user,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )

    def _grant_logistics_access(
        self,
        user,
        *,
        view_scope=ModuleAccessRule.Scope.ALL,
        action_scope=ModuleAccessRule.Scope.ALL,
        can_delete=False,
    ):
        group = AccessGroup.objects.create(
            name=f"Logistics access {user.username}",
            code=f"logistics-{user.username}",
        )
        ModuleAccessRule.objects.create(
            group=group,
            module=ModuleAccessRule.Module.LOGISTICS,
            view_scope=view_scope,
            action_scope=action_scope,
            can_delete=can_delete,
        )
        UserAccessGroup.objects.create(user=user, group=group)
        return group

    def test_logistics_tags_are_seeded_and_exposed(self):
        self.client.force_authenticate(user=self.creator)

        response = self.client.get("/api/logistics/tags/")

        self.assertEqual(response.status_code, 200)
        seeded_tags = {tag["name"]: tag for tag in response.data["results"]}
        self.assertEqual(seeded_tags["Важно"]["color"], "red")
        self.assertEqual(seeded_tags["ИО Солар"]["color"], "purple")
        self.assertEqual(seeded_tags["ИО Технолоджи"]["color"], "green")
        self.assertEqual(seeded_tags["Соларворкс"]["color"], "orange")
        self.assertTrue(all(tag["is_active"] for tag in seeded_tags.values()))
        self.assertEqual(LogisticsTag.objects.filter(name__in=seeded_tags.keys()).count(), 4)

    def test_any_user_can_create_standalone_task_and_all_users_can_list_it(self):
        self.client.force_authenticate(user=self.creator)

        create_response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Standalone pickup",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Warehouse address",
                "contact_text": "Contact",
                "tag": "Срочно",
            },
            format="json",
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertIsNone(create_response.data["purchase_request"])
        self.assertEqual(create_response.data["tag"], "Срочно")

        self.client.force_authenticate(user=self.other_user)
        list_response = self.client.get("/api/logistics/tasks/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(list_response.data["results"][0]["title"], "Standalone pickup")
        self.assertEqual(list_response.data["results"][0]["tag"], "Срочно")
        self.assertEqual(list_response.data["results"][0]["created_by_display_name"], "Иван Создатель")
        self.assertEqual(list_response.data["results"][0]["assignee_display_name"], "Лев Логист")

    def test_standalone_task_address_is_optional(self):
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "No address pickup",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["address_text"], "")

    def test_duplicate_created_task_titles_receive_next_suffix(self):
        self.client.force_authenticate(user=self.creator)

        first_response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Яхрома",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "First address",
            },
            format="json",
        )
        second_response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Яхрома",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Second address",
            },
            format="json",
        )
        third_response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Яхрома",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Third address",
            },
            format="json",
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 201)
        self.assertEqual(third_response.status_code, 201)
        self.assertEqual(first_response.data["title"], "Яхрома")
        self.assertEqual(second_response.data["title"], "Яхрома (2)")
        self.assertEqual(third_response.data["title"], "Яхрома (3)")

    def test_overdue_filter_returns_only_open_overdue_tasks(self):
        overdue_task = LogisticsTask.objects.create(
            title="Overdue task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate() - timedelta(days=1),
            address_text="Warehouse address",
        )
        LogisticsTask.objects.create(
            title="Future task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate() + timedelta(days=1),
            address_text="Warehouse address",
        )
        LogisticsTask.objects.create(
            title="Delivered overdue task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate() - timedelta(days=2),
            address_text="Warehouse address",
            status=LogisticsTask.Status.DELIVERED,
        )
        self.client.force_authenticate(user=self.creator)

        response = self.client.get("/api/logistics/tasks/", {"overdue": "true"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], overdue_task.id)

    def test_dispatcher_status_ordering_prioritizes_work_before_date(self):
        assigned_task = LogisticsTask.objects.create(
            title="Assigned early",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            status=LogisticsTask.Status.ASSIGNED,
        )
        in_work_task = LogisticsTask.objects.create(
            title="In work later",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate() + timedelta(days=5),
            status=LogisticsTask.Status.IN_WORK,
        )
        delivered_task = LogisticsTask.objects.create(
            title="Delivered earliest",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate() - timedelta(days=5),
            status=LogisticsTask.Status.DELIVERED,
        )
        self.client.force_authenticate(user=self.creator)

        response = self.client.get("/api/logistics/tasks/", {"ordering": "dispatcher_status_order,pickup_date"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [task["id"] for task in response.data["results"]],
            [in_work_task.id, assigned_task.id, delivered_task.id],
        )

    def test_logistics_user_with_all_view_scope_lists_all_tasks(self):
        own_task = LogisticsTask.objects.create(
            title="Own pickup",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Own warehouse",
        )
        other_task = LogisticsTask.objects.create(
            title="Other pickup",
            created_by=self.creator,
            assignee=self.other_logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Other warehouse",
        )
        self.client.force_authenticate(user=self.logistics_user)

        list_response = self.client.get("/api/logistics/tasks/")
        detail_response = self.client.get(f"/api/logistics/tasks/{other_task.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 2)
        self.assertEqual(
            {task["id"] for task in list_response.data["results"]},
            {own_task.id, other_task.id},
        )
        self.assertEqual(detail_response.status_code, 200)

    def test_own_logistics_action_scope_rejects_unrelated_task_mutations(self):
        unrelated_task = LogisticsTask.objects.create(
            title="Unrelated pickup",
            created_by=self.creator,
            assignee=self.other_logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Other warehouse",
        )
        attachment = FileAttachment.objects.create(
            target_content_type=ContentType.objects.get_for_model(unrelated_task, for_concrete_model=False),
            object_id=unrelated_task.id,
            uploaded_by=self.creator,
            file=SimpleUploadedFile("route-existing.txt", b"route file", content_type="text/plain"),
            original_name="route-existing.txt",
            mime_type="text/plain",
            size=10,
        )
        self.client.force_authenticate(user=self.logistics_user)

        update_response = self.client.patch(
            f"/api/logistics/tasks/{unrelated_task.id}/",
            {"notes": "Blocked update"},
            format="json",
        )
        status_response = self.client.post(
            f"/api/logistics/tasks/{unrelated_task.id}/status/",
            {"status": LogisticsTask.Status.IN_WORK},
            format="json",
        )
        upload_response = self.client.post(
            f"/api/logistics/tasks/{unrelated_task.id}/files/",
            {"files": SimpleUploadedFile("route-new.txt", b"new file", content_type="text/plain")},
            format="multipart",
        )
        file_delete_response = self.client.delete(
            f"/api/logistics/tasks/{unrelated_task.id}/files/{attachment.id}/"
        )
        delete_response = self.client.delete(f"/api/logistics/tasks/{unrelated_task.id}/")

        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(status_response.status_code, 403)
        self.assertEqual(upload_response.status_code, 403)
        self.assertEqual(file_delete_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
        unrelated_task.refresh_from_db()
        self.assertEqual(unrelated_task.notes, "")
        self.assertEqual(unrelated_task.status, LogisticsTask.Status.ASSIGNED)
        self.assertTrue(FileAttachment.objects.filter(pk=attachment.id).exists())

    def test_assigned_task_status_update_succeeds_with_own_logistics_action_scope(self):
        task = LogisticsTask.objects.create(
            title="Assigned scoped task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Warehouse address",
        )
        self.client.force_authenticate(user=self.logistics_user)

        response = self.client.post(
            f"/api/logistics/tasks/{task.id}/status/",
            {"status": LogisticsTask.Status.IN_WORK},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(task.status, LogisticsTask.Status.IN_WORK)

    def test_no_logistics_view_scope_sees_no_tasks(self):
        LogisticsTask.objects.create(
            title="Hidden task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Warehouse address",
        )
        blocked_user = User.objects.create_user(username="logistics-no-view", password="password")
        self._grant_logistics_access(
            blocked_user,
            view_scope=ModuleAccessRule.Scope.NONE,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=blocked_user)

        response = self.client.get("/api/logistics/tasks/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_no_logistics_view_scope_sees_no_logistics_tags(self):
        blocked_user = User.objects.create_user(username="logistics-no-tags", password="password")
        self._grant_logistics_access(
            blocked_user,
            view_scope=ModuleAccessRule.Scope.NONE,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        self.client.force_authenticate(user=blocked_user)

        response = self.client.get("/api/logistics/tags/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_logistics_tags_require_action_scope_and_delete_permission(self):
        tag = LogisticsTag.objects.create(name="Custom logistics tag", color="blue")
        viewer = User.objects.create_user(username="logistics-tag-viewer", password="password")
        self._grant_logistics_access(
            viewer,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.NONE,
        )
        editor = User.objects.create_user(username="logistics-tag-editor", password="password")
        self._grant_logistics_access(
            editor,
            view_scope=ModuleAccessRule.Scope.ALL,
            action_scope=ModuleAccessRule.Scope.ALL,
            can_delete=False,
        )

        self.client.force_authenticate(user=viewer)
        create_response = self.client.post(
            "/api/logistics/tags/",
            {"name": "Blocked logistics tag", "color": "red"},
            format="json",
        )
        update_response = self.client.patch(
            f"/api/logistics/tags/{tag.id}/",
            {"name": "Blocked update"},
            format="json",
        )

        self.client.force_authenticate(user=editor)
        allowed_update_response = self.client.patch(
            f"/api/logistics/tags/{tag.id}/",
            {"name": "Allowed logistics tag"},
            format="json",
        )
        delete_response = self.client.delete(f"/api/logistics/tags/{tag.id}/")

        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(update_response.status_code, 403)
        self.assertEqual(allowed_update_response.status_code, 200)
        self.assertEqual(delete_response.status_code, 403)
        tag.refresh_from_db()
        self.assertEqual(tag.name, "Allowed logistics tag")

    def test_creator_can_update_task_details_and_tag(self):
        task = LogisticsTask.objects.create(
            title="Initial task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Initial address",
            tag="Обычная",
        )
        self.client.force_authenticate(user=self.creator)

        response = self.client.patch(
            f"/api/logistics/tasks/{task.id}/",
            {
                "title": "Updated task",
                "pickup_date": str(timezone.localdate() + timedelta(days=1)),
                "address_text": "Updated address",
                "contact_text": "Updated contact",
                "notes": "Updated notes",
                "tag": "Срочно",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(task.title, "Updated task")
        self.assertEqual(task.tag, "Срочно")

    def test_create_update_status_and_events_are_exposed(self):
        self.client.force_authenticate(user=self.creator)

        create_response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Event pickup",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Warehouse address",
                "contact_text": "",
                "tag": "Urgent",
                "notes": "",
                "purchase_request": None,
            },
            format="json",
        )
        task_id = create_response.data["id"]
        self.client.patch(
            f"/api/logistics/tasks/{task_id}/",
            {"notes": "Updated notes", "tag": "Normal"},
            format="json",
        )
        self.client.force_authenticate(user=self.logistics_user)
        self.client.post(
            f"/api/logistics/tasks/{task_id}/status/",
            {"status": LogisticsTask.Status.IN_WORK},
            format="json",
        )
        events_response = self.client.get(f"/api/logistics/tasks/{task_id}/events/")

        self.assertEqual(events_response.status_code, 200)
        self.assertEqual(
            [event["event_type"] for event in events_response.data],
            [
                LogisticsTaskEvent.EventType.CREATED,
                LogisticsTaskEvent.EventType.UPDATED,
                LogisticsTaskEvent.EventType.STATUS_CHANGED,
            ],
        )
        self.assertEqual(events_response.data[2]["metadata"]["to"], LogisticsTask.Status.IN_WORK)

    def test_creator_can_upload_and_list_task_files(self):
        task = LogisticsTask.objects.create(
            title="File task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Warehouse address",
        )
        upload = SimpleUploadedFile("route.txt", b"route file", content_type="text/plain")
        self.client.force_authenticate(user=self.creator)

        upload_response = self.client.post(
            f"/api/logistics/tasks/{task.id}/files/",
            {"files": upload},
            format="multipart",
        )

        self.assertEqual(upload_response.status_code, 201)
        self.assertEqual(upload_response.data[0]["original_name"], "route.txt")
        self.assertEqual(upload_response.data[0]["target_model"], "logistics.logisticstask")
        self.assertTrue(upload_response.data[0]["file_url"])
        attachment = FileAttachment.objects.get(
            target_content_type=ContentType.objects.get_for_model(task, for_concrete_model=False),
            object_id=task.id,
        )
        self.assertEqual(attachment.uploaded_by, self.creator)

        list_response = self.client.get(f"/api/logistics/tasks/{task.id}/files/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data[0]["original_name"], "route.txt")

    def test_creator_can_delete_task_file(self):
        task = LogisticsTask.objects.create(
            title="Delete file task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Warehouse address",
        )
        upload = SimpleUploadedFile("route.pdf", b"route file", content_type="application/pdf")
        self.client.force_authenticate(user=self.creator)
        self.client.post(
            f"/api/logistics/tasks/{task.id}/files/",
            {"files": upload},
            format="multipart",
        )
        attachment = FileAttachment.objects.get(
            target_content_type=ContentType.objects.get_for_model(task, for_concrete_model=False),
            object_id=task.id,
        )

        response = self.client.delete(f"/api/logistics/tasks/{task.id}/files/{attachment.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(FileAttachment.objects.filter(pk=attachment.id).exists())
        list_response = self.client.get(f"/api/logistics/tasks/{task.id}/files/")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data, [])

    def test_unrelated_user_cannot_delete_task(self):
        task = LogisticsTask.objects.create(
            title="Delete protected",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Warehouse address",
        )
        self.client.force_authenticate(user=self.other_user)

        response = self.client.delete(f"/api/logistics/tasks/{task.id}/")

        self.assertEqual(response.status_code, 403)
        self.assertTrue(LogisticsTask.objects.filter(pk=task.pk).exists())

    def test_assignee_must_have_logistics_role(self):
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Bad assignee",
                "assignee": self.other_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Warehouse address",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("assignee", response.data)

    def test_assignee_must_have_primary_logistics_role(self):
        access_only_user = User.objects.create_user(
            username="logistics-access-only",
            password="password",
            role=User.ROLE_PURCHASER,
        )
        access_only_user.ensure_role(User.ROLE_LOGISTICS)
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Access-only assignee",
                "assignee": access_only_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Warehouse address",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("assignee", response.data)

    def test_assigned_logistics_user_can_update_status(self):
        task = LogisticsTask.objects.create(
            title="Assigned task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Warehouse address",
        )
        self.client.force_authenticate(user=self.logistics_user)

        response = self.client.post(
            f"/api/logistics/tasks/{task.id}/status/",
            {"status": "in_work"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(task.status, LogisticsTask.Status.IN_WORK)

    def test_purchase_request_can_have_only_one_logistics_task(self):
        unit = UnitOfMeasure.objects.create(name="Logistics Piece", symbol="log-pc")
        category = ItemCategory.objects.create(name="Logistics Materials")
        item = Item.objects.create(
            sku="LOG-MAT-001",
            name="Logistics material",
            category=category,
            base_unit=unit,
        )
        warehouse = Warehouse.objects.create(code="LOG", name="Logistics warehouse")
        purchase_request = PurchaseRequest.objects.create(created_by=self.creator)
        purchase_request.status = PurchaseRequest.Status.PICKUP
        purchase_request.save(update_fields=["status", "updated_at"])
        PurchaseRequestLine.objects.create(
            purchase_request=purchase_request,
            item=item,
            warehouse=warehouse,
            ordered_quantity=Decimal("1.000"),
        )
        LogisticsTask.objects.create(
            title="First linked task",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date=timezone.localdate(),
            address_text="Warehouse address",
            purchase_request=purchase_request,
        )
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Second linked task",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Warehouse address",
                "purchase_request": purchase_request.id,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("purchase_request", response.data)

    def test_linked_purchase_request_task_requires_pickup_status(self):
        unit = UnitOfMeasure.objects.create(name="Pickup Piece", symbol="pickup-pc")
        category = ItemCategory.objects.create(name="Pickup Materials")
        item = Item.objects.create(
            sku="PICKUP-MAT-001",
            name="Pickup material",
            category=category,
            base_unit=unit,
        )
        warehouse = Warehouse.objects.create(code="PICK", name="Pickup warehouse")
        purchase_request = PurchaseRequest.objects.create(created_by=self.creator)
        PurchaseRequestLine.objects.create(
            purchase_request=purchase_request,
            item=item,
            warehouse=warehouse,
            ordered_quantity=Decimal("1.000"),
        )
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/logistics/tasks/",
            {
                "title": "Linked task from wrong status",
                "assignee": self.logistics_user.id,
                "pickup_date": str(timezone.localdate()),
                "address_text": "Warehouse address",
                "purchase_request": purchase_request.id,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("purchase_request", response.data)
