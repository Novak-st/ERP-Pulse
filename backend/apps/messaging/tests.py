from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.catalog.models import Item, ItemCategory, UnitOfMeasure
from apps.logistics.models import LogisticsTask
from apps.messaging.models import ChatMessage, ChatParticipant, ChatRoom
from apps.operations.models import Operation, RoutingStep
from apps.production.models import ProductionOrder, ProductionOrderLine
from apps.purchasing.models import PurchaseRequest, PurchaseRequestLine
from apps.repairs.models import RepairRequest, RepairRequestLine, RepairTask
from apps.tasks.models import ProductionTask
from apps.warehouses.models import Warehouse


class MessagingModelTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="chat-alice",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.bob = User.objects.create_user(
            username="chat-bob",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )

    def test_direct_room_key_is_order_independent(self):
        room = ChatRoom.objects.create(
            room_type=ChatRoom.RoomType.DIRECT,
            direct_key=ChatRoom.make_direct_key(self.alice.id, self.bob.id),
            created_by=self.alice,
        )
        ChatParticipant.objects.create(room=room, user=self.alice)
        ChatParticipant.objects.create(room=room, user=self.bob)

        self.assertEqual(
            room.direct_key,
            ChatRoom.make_direct_key(self.bob.id, self.alice.id),
        )

    def test_unread_count_respects_cutoff_and_excludes_current_user_messages(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Team")
        participant = ChatParticipant.objects.create(room=room, user=self.alice)
        ChatParticipant.objects.create(room=room, user=self.bob)

        ChatMessage.objects.create(room=room, author=self.bob, body="Old")
        participant.last_read_at = timezone.now()
        participant.save(update_fields=["last_read_at", "updated_at"])
        ChatMessage.objects.create(room=room, author=self.alice, body="Own")
        ChatMessage.objects.create(room=room, author=self.bob, body="Other")

        self.assertEqual(room.unread_count_for(self.alice), 1)

    def test_message_requires_body_or_attachment_flag(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Team")
        ChatParticipant.objects.create(room=room, user=self.alice)

        message = ChatMessage(room=room, author=self.alice, body="")

        with self.assertRaisesMessage(ValidationError, "Message must contain body or attachments."):
            message.full_clean()

        with self.assertRaisesMessage(ValidationError, "Message must contain body or attachments."):
            message.save()

    def test_message_author_must_be_participant(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Team")
        ChatParticipant.objects.create(room=room, user=self.alice)

        with self.assertRaisesMessage(ValidationError, "Author must be a room participant."):
            ChatMessage.objects.create(room=room, author=self.bob, body="Hello")

    def test_duplicate_direct_key_is_rejected(self):
        direct_key = ChatRoom.make_direct_key(self.alice.id, self.bob.id)
        ChatRoom.objects.create(
            room_type=ChatRoom.RoomType.DIRECT,
            direct_key=direct_key,
            created_by=self.alice,
        )

        with self.assertRaises(ValidationError):
            ChatRoom.objects.create(
                room_type=ChatRoom.RoomType.DIRECT,
                direct_key=direct_key,
                created_by=self.bob,
            )

    def test_duplicate_object_room_is_rejected(self):
        target_content_type = ContentType.objects.get_for_model(User)
        ChatRoom.objects.create(
            room_type=ChatRoom.RoomType.OBJECT,
            target_content_type=target_content_type,
            target_object_id=self.alice.id,
        )

        with self.assertRaises(ValidationError):
            ChatRoom.objects.create(
                room_type=ChatRoom.RoomType.OBJECT,
                target_content_type=target_content_type,
                target_object_id=self.alice.id,
            )

    def test_invalid_room_shapes_are_rejected_by_database_constraints(self):
        target_content_type = ContentType.objects.get_for_model(User)

        invalid_rooms = [
            ChatRoom(room_type=ChatRoom.RoomType.DIRECT),
            ChatRoom(room_type=ChatRoom.RoomType.GROUP, direct_key="not-direct"),
            ChatRoom(room_type=ChatRoom.RoomType.OBJECT, target_content_type=target_content_type),
            ChatRoom(
                room_type=ChatRoom.RoomType.GROUP,
                target_content_type=target_content_type,
                target_object_id=self.alice.id,
            ),
        ]

        for room in invalid_rooms:
            with self.subTest(room_type=room.room_type, direct_key=room.direct_key):
                with transaction.atomic(), self.assertRaises(IntegrityError):
                    ChatRoom.objects.bulk_create([room])


@override_settings(MEDIA_ROOT="test_media")
class MessagingApiTests(APITestCase):
    def setUp(self):
        self.dispatcher = User.objects.create_user(
            username="message-dispatcher",
            password="password",
            role=User.ROLE_DISPATCHER,
        )
        self.creator = User.objects.create_user(
            username="message-creator",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.assignee = User.objects.create_user(
            username="message-assignee",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.sales = User.objects.create_user(
            username="message-sales",
            password="password",
            role=User.ROLE_SALES,
        )
        self.logistics_user = User.objects.create_user(
            username="message-logistics",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.logistics_user.ensure_role(User.ROLE_LOGISTICS)
        self.unrelated = User.objects.create_user(
            username="message-unrelated",
            password="password",
            role=User.ROLE_EMPLOYEE,
        )
        self.unit = UnitOfMeasure.objects.create(name="Message Piece", symbol="msg-pc")
        self.category = ItemCategory.objects.create(name="Message Materials")
        self.item = Item.objects.create(
            sku="MSG-001",
            name="Message material",
            category=self.category,
            base_unit=self.unit,
        )
        self.warehouse = Warehouse.objects.create(code="MSG", name="Messaging")
        self.purchase_request = PurchaseRequest.objects.create(created_by=self.creator)
        self.purchase_request.assignees.add(self.assignee)
        PurchaseRequestLine.objects.create(
            purchase_request=self.purchase_request,
            item=self.item,
            warehouse=self.warehouse,
            ordered_quantity="1.000",
        )
        self.logistics_task = LogisticsTask.objects.create(
            title="Messaging pickup",
            created_by=self.creator,
            assignee=self.logistics_user,
            pickup_date="2026-06-08",
            address_text="Address",
        )

    def _create_production_task(self):
        operation = Operation.objects.create(code="MSG-CUT", name="Messaging cut")
        specification = self.item.specifications.create(code="MSG-BOM-001", version="v1")
        routing_step = RoutingStep.objects.create(
            specification=specification,
            step_no=10,
            operation=operation,
        )
        order = ProductionOrder.objects.create(number="MSG-MO-001")
        order_line = ProductionOrderLine.objects.create(
            order=order,
            line_no=10,
            item=self.item,
            specification=specification,
            warehouse=self.warehouse,
            planned_quantity="1.000",
        )
        return ProductionTask.objects.create(
            order=order,
            order_line=order_line,
            routing_step=routing_step,
            operation=operation,
            assignee=self.assignee,
            planned_quantity="1.000",
        )

    def _create_repair_request(self):
        repair_request = RepairRequest.objects.create(
            created_by=self.creator,
            accepted_by=self.dispatcher,
            sales_assignee=self.sales,
            client_name="Repair customer",
        )
        line = RepairRequestLine.objects.create(
            repair_request=repair_request,
            line_no=1,
            equipment_name="Power supply",
            quantity="1.000",
        )
        RepairTask.objects.create(repair_line=line, assignee=self.assignee)
        return repair_request

    def test_direct_room_get_or_create(self):
        self.client.force_authenticate(user=self.creator)

        first = self.client.post(
            "/api/messaging/rooms/direct/",
            {"user": self.assignee.id},
            format="json",
        )
        second = self.client.post(
            "/api/messaging/rooms/direct/",
            {"user": self.assignee.id},
            format="json",
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(first.data["room_type"], "direct")
        self.assertEqual(len(first.data["participants"]), 2)

    def test_group_room_creation_includes_creator(self):
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/messaging/rooms/group/",
            {"title": "Supply group", "participants": [self.assignee.id]},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        participant_ids = {row["user"] for row in response.data["participants"]}
        self.assertEqual(participant_ids, {self.creator.id, self.assignee.id})

    def test_room_message_create_and_unread_count(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Team")
        ChatParticipant.objects.create(room=room, user=self.creator)
        ChatParticipant.objects.create(room=room, user=self.assignee)
        self.client.force_authenticate(user=self.creator)

        message_response = self.client.post(
            f"/api/messaging/rooms/{room.id}/messages/",
            {"body": "Please check"},
            format="json",
        )
        self.client.force_authenticate(user=self.assignee)
        rooms_response = self.client.get("/api/messaging/rooms/")
        read_response = self.client.post(f"/api/messaging/rooms/{room.id}/read/")
        rooms_after_read_response = self.client.get("/api/messaging/rooms/")

        self.assertEqual(message_response.status_code, 201)
        self.assertEqual(rooms_response.data["results"][0]["unread_count"], 1)
        self.assertEqual(read_response.status_code, 200)
        self.assertEqual(rooms_after_read_response.data["results"][0]["unread_count"], 0)

    def test_room_messages_are_paginated(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Team")
        ChatParticipant.objects.create(room=room, user=self.creator)
        ChatParticipant.objects.create(room=room, user=self.assignee)
        for index in range(3):
            ChatMessage.objects.create(room=room, author=self.creator, body=f"Message {index}")
        self.client.force_authenticate(user=self.assignee)

        response = self.client.get(f"/api/messaging/rooms/{room.id}/messages/?page_size=2")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertEqual(response.data["results"][0]["body"], "Message 0")

    def test_non_participant_cannot_access_room_actions(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Team")
        ChatParticipant.objects.create(room=room, user=self.creator)
        self.client.force_authenticate(user=self.unrelated)

        detail_response = self.client.get(f"/api/messaging/rooms/{room.id}/")
        messages_response = self.client.get(f"/api/messaging/rooms/{room.id}/messages/")
        create_message_response = self.client.post(
            f"/api/messaging/rooms/{room.id}/messages/",
            {"body": "Nope"},
            format="json",
        )
        read_response = self.client.post(f"/api/messaging/rooms/{room.id}/read/")

        self.assertEqual(detail_response.status_code, 404)
        self.assertEqual(messages_response.status_code, 404)
        self.assertEqual(create_message_response.status_code, 404)
        self.assertEqual(read_response.status_code, 404)

    def test_object_room_purchase_request_access(self):
        self.client.force_authenticate(user=self.assignee)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "purchase_request", "target_id": self.purchase_request.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["room_type"], "object")
        self.assertEqual(response.data["target"]["type"], "purchase_request")

    def test_object_room_get_is_lookup_only(self):
        self.client.force_authenticate(user=self.assignee)

        missing_response = self.client.get(
            "/api/messaging/object-room/",
            {"target_type": "purchase_request", "target_id": self.purchase_request.id},
        )

        self.assertEqual(missing_response.status_code, 404)
        self.assertEqual(ChatRoom.objects.filter(room_type=ChatRoom.RoomType.OBJECT).count(), 0)

        create_response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "purchase_request", "target_id": self.purchase_request.id},
            format="json",
        )
        lookup_response = self.client.get(
            "/api/messaging/object-room/",
            {"target_type": "purchase_request", "target_id": self.purchase_request.id},
        )

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(lookup_response.status_code, 200)
        self.assertEqual(lookup_response.data["id"], create_response.data["id"])
        self.assertEqual(ChatRoom.objects.filter(room_type=ChatRoom.RoomType.OBJECT).count(), 1)

    def test_object_room_get_adds_accessible_user_as_participant(self):
        target_content_type = ContentType.objects.get_for_model(
            PurchaseRequest,
            for_concrete_model=False,
        )
        room = ChatRoom.objects.create(
            room_type=ChatRoom.RoomType.OBJECT,
            target_content_type=target_content_type,
            target_object_id=self.purchase_request.id,
            created_by=self.creator,
        )
        ChatParticipant.objects.create(room=room, user=self.creator)
        self.client.force_authenticate(user=self.assignee)

        lookup_response = self.client.get(
            "/api/messaging/object-room/",
            {"target_type": "purchase_request", "target_id": self.purchase_request.id},
        )
        messages_response = self.client.get(f"/api/messaging/rooms/{room.id}/messages/")

        self.assertEqual(lookup_response.status_code, 200)
        self.assertTrue(room.participants.filter(user=self.assignee).exists())
        self.assertEqual(messages_response.status_code, 200)

    def test_object_room_denies_unrelated_user(self):
        self.client.force_authenticate(user=self.unrelated)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "purchase_request", "target_id": self.purchase_request.id},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_object_room_missing_target_returns_404(self):
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "purchase_request", "target_id": 999999},
            format="json",
        )

        self.assertEqual(response.status_code, 404)

    def test_object_room_logistics_includes_assignee_and_creator(self):
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "logistics_task", "target_id": self.logistics_task.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        participant_ids = {row["user"] for row in response.data["participants"]}
        self.assertIn(self.creator.id, participant_ids)
        self.assertIn(self.logistics_user.id, participant_ids)

    def test_object_room_production_task_target_type_uses_public_string(self):
        production_task = self._create_production_task()
        self.client.force_authenticate(user=self.assignee)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "production_task", "target_id": production_task.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["target"]["type"], "production_task")

    def test_object_room_production_task_uses_order_number_label(self):
        production_task = self._create_production_task()
        self.client.force_authenticate(user=self.assignee)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "production_task", "target_id": production_task.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["display_title"], f"Задание для {production_task.order.number}")
        self.assertEqual(response.data["target"]["label"], f"Задание для {production_task.order.number}")

    def test_production_task_room_can_add_any_active_user_as_participant(self):
        production_task = self._create_production_task()
        self.client.force_authenticate(user=self.assignee)
        room_response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "production_task", "target_id": production_task.id},
            format="json",
        )

        response = self.client.post(
            f"/api/messaging/rooms/{room_response.data['id']}/participants/",
            {"user": self.unrelated.id},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        participant_ids = {row["user"] for row in response.data["participants"]}
        self.assertIn(self.unrelated.id, participant_ids)

    def test_production_task_room_add_participant_is_idempotent(self):
        production_task = self._create_production_task()
        self.client.force_authenticate(user=self.assignee)
        room_response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "production_task", "target_id": production_task.id},
            format="json",
        )

        first_response = self.client.post(
            f"/api/messaging/rooms/{room_response.data['id']}/participants/",
            {"user": self.unrelated.id},
            format="json",
        )
        second_response = self.client.post(
            f"/api/messaging/rooms/{room_response.data['id']}/participants/",
            {"user": self.unrelated.id},
            format="json",
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(
            ChatParticipant.objects.filter(
                room_id=room_response.data["id"],
                user=self.unrelated,
            ).count(),
            1,
        )

    def test_add_participant_rejects_non_task_room(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Team")
        ChatParticipant.objects.create(room=room, user=self.creator)
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            f"/api/messaging/rooms/{room.id}/participants/",
            {"user": self.unrelated.id},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_object_room_production_order_includes_task_assignee(self):
        production_task = self._create_production_task()
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "production_order", "target_id": production_task.order_id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["target"]["type"], "production_order")
        participant_ids = {row["user"] for row in response.data["participants"]}
        self.assertIn(self.dispatcher.id, participant_ids)
        self.assertIn(self.assignee.id, participant_ids)

    def test_object_room_production_order_denies_unassigned_employee(self):
        production_task = self._create_production_task()
        self.client.force_authenticate(user=self.unrelated)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "production_order", "target_id": production_task.order_id},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_object_room_production_order_includes_order_author(self):
        production_task = self._create_production_task()
        production_task.order.author = self.creator
        production_task.order.save(update_fields=["author", "updated_at"])
        self.client.force_authenticate(user=self.creator)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "production_order", "target_id": production_task.order_id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        participant_ids = {row["user"] for row in response.data["participants"]}
        self.assertIn(self.creator.id, participant_ids)

    def test_object_room_repair_request_includes_request_participants(self):
        repair_request = self._create_repair_request()
        self.client.force_authenticate(user=self.dispatcher)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "repair_request", "target_id": repair_request.id},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["target"]["type"], "repair_request")
        self.assertEqual(response.data["target"]["label"], repair_request.number)
        self.assertEqual(response.data["display_title"], repair_request.number)
        participant_ids = {row["user"] for row in response.data["participants"]}
        self.assertIn(self.dispatcher.id, participant_ids)
        self.assertIn(self.creator.id, participant_ids)
        self.assertIn(self.sales.id, participant_ids)
        self.assertIn(self.assignee.id, participant_ids)

    def test_object_room_repair_request_allows_sales_and_task_assignee(self):
        repair_request = self._create_repair_request()

        self.client.force_authenticate(user=self.sales)
        sales_response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "repair_request", "target_id": repair_request.id},
            format="json",
        )

        self.client.force_authenticate(user=self.assignee)
        employee_response = self.client.get(
            "/api/messaging/object-room/",
            {"target_type": "repair_request", "target_id": repair_request.id},
        )

        self.assertEqual(sales_response.status_code, 201)
        self.assertEqual(employee_response.status_code, 200)

    def test_object_room_repair_request_denies_unrelated_user(self):
        repair_request = self._create_repair_request()
        self.client.force_authenticate(user=self.unrelated)

        response = self.client.post(
            "/api/messaging/object-room/",
            {"target_type": "repair_request", "target_id": repair_request.id},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_room_list_handles_missing_object_room_target(self):
        target_content_type = ContentType.objects.get_for_model(
            PurchaseRequest,
            for_concrete_model=False,
        )
        room = ChatRoom.objects.create(
            room_type=ChatRoom.RoomType.OBJECT,
            target_content_type=target_content_type,
            target_object_id=999999,
        )
        ChatParticipant.objects.create(room=room, user=self.creator)
        self.client.force_authenticate(user=self.creator)

        response = self.client.get("/api/messaging/rooms/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["display_title"], "purchase_request #999999")
        self.assertEqual(
            response.data["results"][0]["target"],
            {
                "type": "purchase_request",
                "id": 999999,
                "label": "purchase_request #999999",
            },
        )

    def test_room_list_prefetches_participants_last_messages_and_unread_counts(self):
        for index in range(3):
            room = ChatRoom.objects.create(
                room_type=ChatRoom.RoomType.GROUP,
                title=f"Team {index}",
            )
            ChatParticipant.objects.create(room=room, user=self.creator)
            ChatParticipant.objects.create(room=room, user=self.assignee)
            ChatMessage.objects.create(room=room, author=self.creator, body=f"Message {index}")
        self.client.force_authenticate(user=self.assignee)

        with self.assertNumQueries(6):
            response = self.client.get("/api/messaging/rooms/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(
            [row["last_message"]["body"] for row in response.data["results"]],
            ["Message 2", "Message 1", "Message 0"],
        )
        self.assertEqual([row["unread_count"] for row in response.data["results"]], [1, 1, 1])

    def test_room_list_bounds_latest_message_query_for_large_history(self):
        room = ChatRoom.objects.create(room_type=ChatRoom.RoomType.GROUP, title="Long history")
        ChatParticipant.objects.create(room=room, user=self.creator)
        ChatParticipant.objects.create(room=room, user=self.assignee)
        for index in range(30):
            ChatMessage.objects.create(room=room, author=self.creator, body=f"Message {index}")
        self.client.force_authenticate(user=self.assignee)

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/messaging/rooms/")

        chat_message_queries = [
            query["sql"]
            for query in queries
            if 'FROM "messaging_chatmessage"' in query["sql"]
        ]

        self.assertLessEqual(len(queries), 7)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["last_message"]["body"], "Message 29")
        self.assertEqual(response.data["results"][0]["unread_count"], 30)
        self.assertTrue(any("ROW_NUMBER()" in query for query in chat_message_queries))
        self.assertTrue(any("COUNT(" in query and "GROUP BY" in query for query in chat_message_queries))
