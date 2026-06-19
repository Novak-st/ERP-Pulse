from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Count, F, Prefetch, Q, Window
from django.db.models.functions import RowNumber
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ReadOnlyModelViewSet

from apps.accounts.models import User
from apps.common.models import FileAttachment
from apps.messaging.models import ChatMessage, ChatParticipant, ChatRoom
from apps.messaging.serializers import (
    ChatMessageSerializer,
    ChatRoomSerializer,
    DirectRoomSerializer,
    GroupRoomSerializer,
    ObjectRoomSerializer,
    RoomParticipantAddSerializer,
)
from apps.messaging.target_types import TARGET_MODELS, content_type_for_target_type


class ChatRoomViewSet(ReadOnlyModelViewSet):
    serializer_class = ChatRoomSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        participant_queryset = ChatParticipant.objects.select_related("user")
        return (
            ChatRoom.objects.filter(participants__user=self.request.user)
            .select_related("target_content_type")
            .prefetch_related(Prefetch("participants", queryset=participant_queryset))
            .distinct()
            .order_by("-updated_at", "-created_at", "-id")
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        rooms = list(page) if page is not None else list(queryset)
        context = {
            **self.get_serializer_context(),
            **self._room_list_context(rooms),
        }
        serializer = self.get_serializer(rooms, many=True, context=context)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    def _room_list_context(self, rooms):
        room_ids = [room.id for room in rooms]
        return {
            "unread_count_by_room_id": self._unread_counts_for_rooms(rooms),
            "last_message_by_room_id": self._latest_messages_for_rooms(room_ids),
        }

    def _unread_counts_for_rooms(self, rooms):
        if not rooms:
            return {}
        unread_filter = Q(pk__in=[])
        for room in rooms:
            participant = self._current_participant_from_prefetch(room)
            if participant is None:
                continue
            room_filter = Q(room_id=room.id)
            if participant.last_read_at is not None:
                room_filter &= Q(created_at__gt=participant.last_read_at)
            unread_filter |= room_filter

        counts = {room.id: 0 for room in rooms}
        if not unread_filter:
            return counts
        rows = (
            ChatMessage.objects.filter(unread_filter)
            .exclude(author=self.request.user)
            .values("room_id")
            .annotate(unread_count=Count("id"))
        )
        counts.update({row["room_id"]: row["unread_count"] for row in rows})
        return counts

    def _latest_messages_for_rooms(self, room_ids):
        if not room_ids:
            return {}
        messages = (
            ChatMessage.objects.filter(room_id__in=room_ids)
            .select_related("author")
            .prefetch_related("attachments", "attachments__uploaded_by")
            .annotate(
                row_number=Window(
                    expression=RowNumber(),
                    partition_by=[F("room_id")],
                    order_by=[F("created_at").desc(), F("id").desc()],
                )
            )
            .filter(row_number=1)
        )
        return {message.room_id: message for message in messages}

    def _current_participant_from_prefetch(self, room):
        return next(
            (
                participant
                for participant in room.participants.all()
                if participant.user_id == self.request.user.id
            ),
            None,
        )

    def _uploaded_files(self, request):
        return request.FILES.getlist("files") or request.FILES.getlist("file")

    def _target_content_type(self, target):
        return ContentType.objects.get_for_model(target, for_concrete_model=False)

    def _create_attachment(self, target, uploaded_file, user):
        return FileAttachment.objects.create(
            target_content_type=self._target_content_type(target),
            object_id=target.pk,
            uploaded_by=user,
            file=uploaded_file,
            original_name=uploaded_file.name,
            mime_type=getattr(uploaded_file, "content_type", "") or "",
            size=uploaded_file.size,
        )

    @action(detail=False, methods=["post"], url_path="direct")
    def direct(self, request):
        serializer = DirectRoomSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        target_user = serializer.validated_data["user"]
        direct_key = ChatRoom.make_direct_key(request.user.id, target_user.id)

        with transaction.atomic():
            room, created = ChatRoom.objects.get_or_create(
                room_type=ChatRoom.RoomType.DIRECT,
                direct_key=direct_key,
                defaults={"created_by": request.user},
            )
            ChatParticipant.objects.get_or_create(
                room=room,
                user=request.user,
                defaults={"role": ChatParticipant.Role.OWNER},
            )
            ChatParticipant.objects.get_or_create(room=room, user=target_user)

        response_serializer = self.get_serializer(room)
        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=False, methods=["post"], url_path="group")
    def group(self, request):
        serializer = GroupRoomSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        users = {request.user, *serializer.validated_data.get("participants", [])}

        with transaction.atomic():
            room = ChatRoom.objects.create(
                room_type=ChatRoom.RoomType.GROUP,
                title=serializer.validated_data["title"],
                created_by=request.user,
            )
            for user in users:
                ChatParticipant.objects.create(
                    room=room,
                    user=user,
                    role=(
                        ChatParticipant.Role.OWNER
                        if user == request.user
                        else ChatParticipant.Role.MEMBER
                    ),
                )

        return Response(self.get_serializer(room).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get", "post"], url_path="messages")
    def messages(self, request, pk=None):
        room = self.get_object()
        if request.method == "GET":
            messages = (
                room.messages.select_related("author")
                .prefetch_related("attachments", "attachments__uploaded_by")
                .order_by("created_at", "id")
            )
            page = self.paginate_queryset(messages)
            if page is not None:
                serializer = ChatMessageSerializer(
                    page,
                    many=True,
                    context=self.get_serializer_context(),
                )
                return self.get_paginated_response(serializer.data)
            serializer = ChatMessageSerializer(
                messages,
                many=True,
                context=self.get_serializer_context(),
            )
            return Response(serializer.data)

        body = str(request.data.get("body", "")).strip()
        files = self._uploaded_files(request)
        if not body and not files:
            return Response(
                {"detail": "Message must contain body or attachments."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            message = ChatMessage.objects.create(
                room=room,
                author=request.user,
                body=body,
                has_attachments=bool(files),
            )
            for uploaded_file in files:
                self._create_attachment(message, uploaded_file, request.user)
            room.save(update_fields=["updated_at"])

        response_serializer = ChatMessageSerializer(
            message,
            context=self.get_serializer_context(),
        )
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="read")
    def read(self, request, pk=None):
        room = self.get_object()
        participant = get_object_or_404(ChatParticipant, room=room, user=request.user)
        participant.last_read_at = timezone.now()
        participant.save(update_fields=["last_read_at", "updated_at"])
        return Response(self.get_serializer(room).data)

    @action(detail=True, methods=["post"], url_path="participants")
    def add_participant(self, request, pk=None):
        room = self.get_object()
        production_task_content_type = content_type_for_target_type("production_task")
        if (
            room.room_type != ChatRoom.RoomType.OBJECT
            or room.target_content_type_id != production_task_content_type.id
        ):
            return Response(
                {"detail": "Participants can only be added to production task chats."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = RoomParticipantAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ChatParticipant.objects.get_or_create(
            room=room,
            user=serializer.validated_data["user"],
            defaults={"role": ChatParticipant.Role.MEMBER},
        )
        room = self.get_queryset().get(pk=room.pk)
        return Response(self.get_serializer(room).data)


class ObjectRoomView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request):
        target_type, target = self._validate_target(request, request.query_params)
        target_content_type = self._target_content_type(target_type)
        room = get_object_or_404(
            ChatRoom,
            room_type=ChatRoom.RoomType.OBJECT,
            target_content_type=target_content_type,
            target_object_id=target.pk,
        )
        ChatParticipant.objects.get_or_create(room=room, user=request.user)
        response_serializer = ChatRoomSerializer(room, context={"request": request})
        return Response(response_serializer.data)

    def post(self, request):
        return self._get_or_create_room(request, request.data)

    def _get_or_create_room(self, request, payload):
        target_type, target = self._validate_target(request, payload)
        target_content_type = self._target_content_type(target_type)
        with transaction.atomic():
            room, created = ChatRoom.objects.get_or_create(
                room_type=ChatRoom.RoomType.OBJECT,
                target_content_type=target_content_type,
                target_object_id=target.pk,
                defaults={"created_by": request.user},
            )
            if created:
                for user in self._participants_for_target(target_type, target):
                    ChatParticipant.objects.get_or_create(room=room, user=user)
            elif not room.participants.filter(user=request.user).exists():
                ChatParticipant.objects.create(room=room, user=request.user)

        response_serializer = ChatRoomSerializer(room, context={"request": request})
        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def _validate_target(self, request, payload):
        serializer = ObjectRoomSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        target_type = serializer.validated_data["target_type"]
        target_id = serializer.validated_data["target_id"]
        model = TARGET_MODELS[target_type]
        target = get_object_or_404(model, pk=target_id)

        if not self._can_access_target(request.user, target_type, target):
            raise PermissionDenied("You cannot access this object discussion.")
        return target_type, target

    def _target_content_type(self, target_type):
        return content_type_for_target_type(target_type)

    def _active_dispatchers(self):
        return User.objects.filter(
            Q(role=User.ROLE_DISPATCHER) | Q(roles__role=User.ROLE_DISPATCHER),
            is_active=True,
        ).distinct()

    def _participants_for_target(self, target_type, target):
        users = []
        if target_type == "purchase_request":
            users.append(target.created_by)
            users.extend(target.assignees.filter(is_active=True))
            users.extend(self._active_dispatchers())
        elif target_type == "production_order":
            if target.author_id:
                users.append(target.author)
            users.extend(
                User.objects.filter(
                    production_tasks__order=target,
                    production_tasks__assignee__isnull=False,
                    is_active=True,
                )
            )
            users.extend(self._active_dispatchers())
        elif target_type == "production_task":
            if target.assignee_id:
                users.append(target.assignee)
            users.extend(self._active_dispatchers())
        elif target_type == "logistics_task":
            users.extend([target.created_by, target.assignee])
            users.extend(self._active_dispatchers())
        elif target_type == "repair_request":
            users.extend([target.created_by, target.accepted_by, target.sales_assignee])
            users.extend(
                User.objects.filter(
                    repair_tasks__repair_line__repair_request=target,
                    is_active=True,
                )
            )
            users.extend(self._active_dispatchers())

        unique_users = []
        seen = set()
        for user in users:
            if user and user.is_active and user.id not in seen:
                unique_users.append(user)
                seen.add(user.id)
        return unique_users

    def _can_access_target(self, user, target_type, target):
        if user.has_role(User.ROLE_DISPATCHER):
            return True
        if target_type == "purchase_request":
            return (
                target.created_by_id == user.id
                or target.assignees.filter(pk=user.pk).exists()
            )
        if target_type == "production_order":
            return target.author_id == user.id or target.tasks.filter(assignee=user).exists()
        if target_type == "production_task":
            return target.assignee_id == user.id
        if target_type == "logistics_task":
            return target.created_by_id == user.id or target.assignee_id == user.id
        if target_type == "repair_request":
            if user.id in {
                target.created_by_id,
                target.accepted_by_id,
                target.sales_assignee_id,
            }:
                return True
            return target.lines.filter(tasks__assignee=user).exists()
        return False
