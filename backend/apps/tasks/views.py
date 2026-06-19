from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from rest_framework import status as response_status
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from apps.accounts.access import action_scope, view_scope
from apps.accounts.models import ModuleAccessRule, User
from apps.accounts.permissions import IsDispatcher
from apps.common.models import FileAttachment
from apps.common.pagination import StandardPageNumberPagination
from apps.purchasing.serializers import FileAttachmentSerializer
from apps.production.models import ProductionOrder
from apps.production.services import sync_order_line_from_task
from apps.repairs.models import RepairTask
from apps.tasks.models import ProductionTask, SoftwareDevelopmentTask, TaskExecution
from apps.tasks.serializers import (
    ProductionTaskSerializer,
    SoftwareDevelopmentTaskSerializer,
    SoftwareDevelopmentTaskStatusSerializer,
    TaskExecutionSerializer,
    TaskStatusUpdateSerializer,
)


def _module_for_order(order):
    if order.production_area == ProductionOrder.ProductionArea.MICROELECTRONICS:
        return ModuleAccessRule.Module.MICROELECTRONICS
    return ModuleAccessRule.Module.PRODUCTION


def _visible_production_tasks(user):
    queryset = ProductionTaskViewSet.queryset
    production_scope = view_scope(user, ModuleAccessRule.Module.PRODUCTION)
    micro_scope = view_scope(user, ModuleAccessRule.Module.MICROELECTRONICS)
    visibility = Q(pk__in=[])
    if production_scope == ModuleAccessRule.Scope.ALL:
        visibility |= Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
    elif production_scope == ModuleAccessRule.Scope.OWN:
        visibility |= Q(
            Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
            & (Q(order__author=user) | Q(order__tasks__assignee=user))
        )
    if micro_scope == ModuleAccessRule.Scope.ALL:
        visibility |= Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
    elif micro_scope == ModuleAccessRule.Scope.OWN:
        visibility |= Q(
            Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
            & (
                Q(order__author=user)
                | Q(order__tasks__assignee=user)
                | Q(
                    order__microelectronics_stage_assignments__status="active",
                    order__microelectronics_stage_assignments__assignees=user,
                )
            )
        )
    return queryset.filter(visibility).distinct()


def _visible_software_tasks(user):
    queryset = SoftwareDevelopmentTaskViewSet.queryset
    production_scope = view_scope(user, ModuleAccessRule.Module.PRODUCTION)
    micro_scope = view_scope(user, ModuleAccessRule.Module.MICROELECTRONICS)
    visibility = Q(assignee=user)
    if production_scope == ModuleAccessRule.Scope.ALL:
        visibility |= Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
    elif production_scope == ModuleAccessRule.Scope.OWN:
        visibility |= Q(
            Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
            & (
                Q(order__author=user)
                | Q(order__tasks__assignee=user)
                | Q(order__software_tasks__assignee=user)
            )
        )
    if micro_scope == ModuleAccessRule.Scope.ALL:
        visibility |= Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
    elif micro_scope == ModuleAccessRule.Scope.OWN:
        visibility |= Q(
            Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
            & (
                Q(order__author=user)
                | Q(order__tasks__assignee=user)
                | Q(order__software_tasks__assignee=user)
                | Q(
                    order__microelectronics_stage_assignments__status="active",
                    order__microelectronics_stage_assignments__assignees=user,
                )
            )
        )
    return queryset.filter(visibility).distinct()


def _visible_repair_tasks(user):
    queryset = (
        RepairTask.objects.select_related(
            "repair_line",
            "repair_line__repair_request",
            "repair_line__item",
            "assignee",
        )
        .prefetch_related("executions", "executions__employee")
        .order_by("created_at", "id")
    )
    scope = view_scope(user, ModuleAccessRule.Module.REPAIRS)
    if scope == ModuleAccessRule.Scope.ALL:
        return queryset
    if scope == ModuleAccessRule.Scope.OWN:
        return queryset.filter(
            Q(repair_line__repair_request__created_by=user)
            | Q(repair_line__repair_request__accepted_by=user)
            | Q(repair_line__repair_request__sales_assignee=user)
            | Q(assignee=user)
        ).distinct()
    return queryset.none()


def _iso(value):
    return value.isoformat() if value is not None else None


def _decimal(value):
    return str(value) if value is not None else None


def _user_full_name(user):
    return user.full_name if user is not None else ""


def _user_username(user):
    return user.username if user is not None else ""


def _production_order_title(order):
    return " · ".join(
        value
        for value in [
            order.customer_order_number,
            order.customer_name,
            order.company,
        ]
        if value
    )


def _work_is_overdue(row):
    if row["status"] in {"done", "cancelled"}:
        return False
    finish = row.get("_finish_sort")
    if finish is None:
        return False
    now = timezone.now()
    if hasattr(finish, "date"):
        return finish < now
    return finish < timezone.localdate()


def _production_work_row(task):
    return {
        "id": f"production:{task.id}",
        "source_type": "production",
        "source_id": task.id,
        "request_id": task.order_id,
        "request_number": task.order.number,
        "request_display_number": task.order.number,
        "request_title": _production_order_title(task.order),
        "line_id": task.order_line_id,
        "line_no": task.order_line.line_no,
        "item_label": task.order_line.item.name,
        "work_title": task.operation.name,
        "work_code": task.operation.code,
        "assignee": task.assignee_id,
        "assignee_username": _user_username(task.assignee),
        "assignee_full_name": _user_full_name(task.assignee),
        "status": task.status,
        "planned_start_at": _iso(task.planned_start_at),
        "planned_finish_at": _iso(task.planned_finish_at),
        "actual_start_at": _iso(task.actual_start_at),
        "actual_finish_at": _iso(task.actual_finish_at),
        "planned_quantity": _decimal(task.planned_quantity),
        "actual_quantity": _decimal(task.actual_quantity),
        "notes": task.notes,
        "source_url": f"/dispatcher/production/{task.order_id}",
        "created_at": _iso(task.created_at),
        "updated_at": _iso(task.updated_at),
        "_finish_sort": task.planned_finish_at,
        "_created_sort": task.created_at,
        "_search": " ".join(
            [
                task.order.number,
                task.order_line.item.name,
                task.operation.name,
                task.operation.code,
                task.notes,
                _user_full_name(task.assignee),
                _user_username(task.assignee),
            ]
        ).lower(),
    }


def _repair_work_row(task):
    repair_request = task.repair_line.repair_request
    item_label = task.repair_line.equipment_label
    return {
        "id": f"repair:{task.id}",
        "source_type": "repair",
        "source_id": task.id,
        "request_id": repair_request.id,
        "request_number": repair_request.number,
        "request_display_number": repair_request.display_number or repair_request.number,
        "request_title": repair_request.client_name,
        "line_id": task.repair_line_id,
        "line_no": task.repair_line.line_no,
        "item_label": item_label,
        "work_title": "Ремонт",
        "work_code": "",
        "assignee": task.assignee_id,
        "assignee_username": _user_username(task.assignee),
        "assignee_full_name": _user_full_name(task.assignee),
        "status": task.status,
        "planned_start_at": _iso(task.planned_start_at),
        "planned_finish_at": _iso(task.planned_finish_at),
        "actual_start_at": _iso(task.actual_start_at),
        "actual_finish_at": _iso(task.actual_finish_at),
        "planned_quantity": _decimal(task.planned_quantity),
        "actual_quantity": _decimal(task.actual_quantity),
        "notes": task.notes,
        "source_url": "/dispatcher/repairs",
        "created_at": _iso(task.created_at),
        "updated_at": _iso(task.updated_at),
        "_finish_sort": task.planned_finish_at,
        "_created_sort": task.created_at,
        "_search": " ".join(
            [
                repair_request.number,
                repair_request.display_number,
                repair_request.client_name,
                item_label,
                task.repair_line.serial_number,
                task.notes,
                _user_full_name(task.assignee),
                _user_username(task.assignee),
            ]
        ).lower(),
    }


def _software_work_row(task):
    title_details = " ".join(
        value
        for value in [
            task.controller,
            task.power_supply,
            task.software_version,
        ]
        if value
    )
    return {
        "id": f"software:{task.id}",
        "source_type": "software",
        "source_id": task.id,
        "request_id": task.order_id,
        "request_number": task.order.number,
        "request_display_number": task.order.number,
        "request_title": _production_order_title(task.order),
        "line_id": task.order_line_id,
        "line_no": task.order_line.line_no if task.order_line_id else None,
        "item_label": task.order_line.item.name if task.order_line_id else "",
        "work_title": "Прошивка и тест",
        "work_code": title_details,
        "assignee": task.assignee_id,
        "assignee_username": _user_username(task.assignee),
        "assignee_full_name": _user_full_name(task.assignee),
        "status": task.status,
        "planned_start_at": None,
        "planned_finish_at": _iso(task.due_date),
        "actual_start_at": _iso(task.actual_start_at),
        "actual_finish_at": _iso(task.actual_finish_at),
        "planned_quantity": None,
        "actual_quantity": None,
        "notes": task.request_comment or task.result_comment,
        "source_url": f"/dispatcher/production/{task.order_id}",
        "created_at": _iso(task.created_at),
        "updated_at": _iso(task.updated_at),
        "_finish_sort": task.due_date,
        "_created_sort": task.created_at,
        "_search": " ".join(
            [
                task.order.number,
                task.order_line.item.name if task.order_line_id else "",
                task.controller,
                task.power_supply,
                task.software_version,
                task.request_comment,
                task.result_comment,
                _user_full_name(task.assignee),
                _user_username(task.assignee),
            ]
        ).lower(),
    }


class ProductionTaskViewSet(ModelViewSet):
    queryset = (
        ProductionTask.objects.select_related(
            "order",
            "order_line",
            "order_line__item",
            "routing_step",
            "operation",
            "assignee",
        )
        .order_by("order_line__line_no", "routing_step__step_no", "priority", "created_at")
    )
    serializer_class = ProductionTaskSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "assignee", "order", "order_line", "operation"]
    search_fields = ["order__number", "operation__code", "operation__name", "order_line__item__name"]
    ordering_fields = ["priority", "status", "created_at", "planned_start_at"]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        production_scope = view_scope(user, ModuleAccessRule.Module.PRODUCTION)
        micro_scope = view_scope(user, ModuleAccessRule.Module.MICROELECTRONICS)
        visibility = Q(pk__in=[])
        if production_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
        elif production_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
                & (Q(order__author=user) | Q(order__tasks__assignee=user))
            )
        if micro_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
        elif micro_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
                & (
                    Q(order__author=user)
                    | Q(order__tasks__assignee=user)
                    | Q(
                        order__microelectronics_stage_assignments__status="active",
                        order__microelectronics_stage_assignments__assignees=user,
                    )
                )
            )
        return queryset.filter(visibility).distinct()

    def _ensure_can_mutate_order_tasks(self, order):
        if not self.request.user.has_role(User.ROLE_DISPATCHER):
            raise PermissionDenied("You cannot modify production tasks.")
        if action_scope(self.request.user, _module_for_order(order)) != ModuleAccessRule.Scope.ALL:
            raise PermissionDenied("You cannot modify production tasks.")

    def perform_create(self, serializer):
        self._ensure_can_mutate_order_tasks(serializer.validated_data["order"])
        serializer.save()

    def perform_update(self, serializer):
        self._ensure_can_mutate_order_tasks(serializer.instance.order)
        task = serializer.save()
        if task.assignee_id is not None and task.status == ProductionTask.Status.NEW:
            task.status = ProductionTask.Status.ASSIGNED
            task.save(update_fields=["status", "updated_at"])
        sync_order_line_from_task(task=task)

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        self._ensure_can_mutate_order_tasks(task.order)
        return super().destroy(request, *args, **kwargs)


class TaskExecutionViewSet(ModelViewSet):
    queryset = TaskExecution.objects.select_related("task", "employee").order_by("-started_at")
    serializer_class = TaskExecutionSerializer
    permission_classes = [IsDispatcher]
    filterset_fields = ["task", "employee"]
    ordering_fields = ["started_at", "finished_at", "created_at"]


class MyTaskListView(ListAPIView):
    serializer_class = ProductionTaskSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            ProductionTask.objects.select_related(
                "order",
                "order_line",
                "order_line__item",
                "routing_step",
                "operation",
                "assignee",
            )
            .filter(assignee=self.request.user)
            .order_by("order_line__line_no", "routing_step__step_no", "priority", "created_at")
        )


class TaskStatusUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        serializer = TaskStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        task = get_object_or_404(ProductionTask, pk=pk, assignee=request.user)
        if action_scope(request.user, ModuleAccessRule.Module.PRODUCTION) not in {
            ModuleAccessRule.Scope.OWN,
            ModuleAccessRule.Scope.ALL,
        }:
            raise PermissionDenied("You cannot update production task status.")
        status = serializer.validated_data["status"]
        quantity_done = serializer.validated_data.get("quantity_done")
        completion_quantity = None
        if status == ProductionTask.Status.DONE:
            remaining_quantity = task.planned_quantity - task.actual_quantity
            completion_quantity = remaining_quantity if quantity_done is None else quantity_done
            if completion_quantity <= 0:
                raise ValidationError(
                    {"quantity_done": "Количество выполнения должно быть больше 0."}
                )
            if completion_quantity > remaining_quantity:
                raise ValidationError(
                    {"quantity_done": "Количество выполнения превышает остаток по заданию."}
                )
        now = timezone.now()
        open_execution = (
            task.executions.filter(finished_at__isnull=True)
            .order_by("-started_at")
            .first()
        )

        if status == ProductionTask.Status.IN_PROGRESS:
            if task.actual_start_at is None:
                task.actual_start_at = now
            task.actual_finish_at = None
            if open_execution is None:
                TaskExecution.objects.create(
                    task=task,
                    employee=request.user,
                    started_at=now,
                    result=status,
                )
        elif status in {ProductionTask.Status.PAUSED, ProductionTask.Status.DONE}:
            if task.actual_start_at is None:
                task.actual_start_at = now
            if open_execution is None:
                open_execution = TaskExecution.objects.create(
                    task=task,
                    employee=request.user,
                    started_at=now,
                    result=status,
                )
            if status == ProductionTask.Status.DONE:
                task.actual_quantity += completion_quantity
            open_execution.finished_at = now
            open_execution.result = status
            if completion_quantity is not None:
                open_execution.quantity_done = completion_quantity
            open_execution.save(update_fields=["finished_at", "result", "quantity_done", "updated_at"])
            if status == ProductionTask.Status.DONE:
                if task.actual_quantity >= task.planned_quantity:
                    task.actual_finish_at = now
                else:
                    status = ProductionTask.Status.IN_PROGRESS
                    task.actual_finish_at = None
        elif status == ProductionTask.Status.CANCELLED:
            if open_execution is not None:
                open_execution.finished_at = now
                open_execution.result = status
                open_execution.save(update_fields=["finished_at", "result", "updated_at"])

        task.status = status
        update_fields = ["status", "updated_at"]
        if completion_quantity is not None:
            update_fields.append("actual_quantity")
        if task.actual_start_at is not None:
            update_fields.append("actual_start_at")
        if task.actual_finish_at is not None or status == ProductionTask.Status.IN_PROGRESS:
            update_fields.append("actual_finish_at")
        task.save(update_fields=update_fields)
        sync_order_line_from_task(task=task)
        task = ProductionTask.objects.prefetch_related("executions").get(pk=task.pk)
        return Response(ProductionTaskSerializer(task).data)


class DispatcherWorkListView(APIView):
    permission_classes = [IsAuthenticated]
    paginator_class = StandardPageNumberPagination

    def _source_types(self):
        source_type = (self.request.query_params.get("source_type") or "all").strip()
        allowed = {"production", "repair", "software"}
        if source_type in allowed:
            return {source_type}
        return allowed

    def _status_filter(self):
        value = (self.request.query_params.get("status") or "").strip()
        if not value or value == "all":
            return set()
        return {status for status in value.split(",") if status and status != "all"}

    def _assignee_filter(self):
        value = (self.request.query_params.get("assignee") or "").strip()
        if not value:
            return None
        try:
            return int(value)
        except ValueError:
            return None

    def _rows(self):
        source_types = self._source_types()
        rows = []
        if "production" in source_types:
            rows.extend(_production_work_row(task) for task in _visible_production_tasks(self.request.user))
        if "repair" in source_types:
            rows.extend(_repair_work_row(task) for task in _visible_repair_tasks(self.request.user))
        if "software" in source_types:
            rows.extend(_software_work_row(task) for task in _visible_software_tasks(self.request.user))

        statuses = self._status_filter()
        if statuses:
            rows = [row for row in rows if row["status"] in statuses]

        assignee = self._assignee_filter()
        if assignee is not None:
            rows = [row for row in rows if row["assignee"] == assignee]

        search = (self.request.query_params.get("search") or "").strip().lower()
        if search:
            rows = [row for row in rows if search in row["_search"]]

        overdue = (self.request.query_params.get("overdue") or "").lower()
        for row in rows:
            row["is_overdue"] = _work_is_overdue(row)
        if overdue in {"true", "1"}:
            rows = [row for row in rows if row["is_overdue"]]
        elif overdue in {"false", "0"}:
            rows = [row for row in rows if not row["is_overdue"]]

        status_order = {
            "in_progress": 0,
            "in_work": 0,
            "assigned": 1,
            "new": 2,
            "paused": 3,
            "done": 4,
            "cancelled": 5,
        }

        def finish_sort_value(row):
            finish = row["_finish_sort"]
            if finish is None:
                return timezone.datetime.max.replace(tzinfo=timezone.get_current_timezone())
            if hasattr(finish, "hour"):
                return finish
            return timezone.datetime.combine(
                finish,
                timezone.datetime.min.time(),
                tzinfo=timezone.get_current_timezone(),
            )

        rows.sort(
            key=lambda row: (
                0 if row["is_overdue"] else 1,
                0 if row["assignee"] is None else 1,
                status_order.get(row["status"], 9),
                finish_sort_value(row),
                row["_created_sort"],
                row["id"],
            )
        )
        for row in rows:
            row.pop("_finish_sort", None)
            row.pop("_created_sort", None)
            row.pop("_search", None)
        return rows

    def _assignee_summary(self, rows):
        summary = {}
        for row in rows:
            key = row["assignee"]
            if key not in summary:
                summary[key] = {
                    "assignee": key,
                    "assignee_username": row["assignee_username"],
                    "assignee_full_name": row["assignee_full_name"],
                    "count": 0,
                    "in_progress_count": 0,
                    "overdue_count": 0,
                }
            summary_row = summary[key]
            summary_row["count"] += 1
            if row["status"] in {"in_progress", "in_work"}:
                summary_row["in_progress_count"] += 1
            if row["is_overdue"]:
                summary_row["overdue_count"] += 1
        return sorted(
            summary.values(),
            key=lambda row: (
                row["assignee"] is None,
                -row["count"],
                row["assignee_full_name"] or row["assignee_username"],
            ),
        )

    def get(self, request):
        rows = self._rows()
        assignee_summary = self._assignee_summary(rows)
        paginator = self.paginator_class()
        page = paginator.paginate_queryset(rows, request, view=self)
        if page is not None:
            response = paginator.get_paginated_response(page)
            response.data["assignee_summary"] = assignee_summary
            return response
        return Response({"results": rows, "assignee_summary": assignee_summary})


class SoftwareDevelopmentTaskViewSet(ModelViewSet):
    queryset = (
        SoftwareDevelopmentTask.objects.select_related(
            "order",
            "order_line",
            "order_line__item",
            "assignee",
            "created_by",
        )
        .prefetch_related("order__lines__item")
        .order_by("status", "due_date", "created_at", "id")
    )
    serializer_class = SoftwareDevelopmentTaskSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "assignee", "order", "order_line"]
    search_fields = ["order__number", "order_line__item__name", "assignee__username", "software_version"]
    ordering_fields = ["status", "due_date", "created_at", "updated_at"]

    assignee_update_fields = {
        "status",
        "software_version",
        "result_link",
        "result_comment",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        production_scope = view_scope(user, ModuleAccessRule.Module.PRODUCTION)
        micro_scope = view_scope(user, ModuleAccessRule.Module.MICROELECTRONICS)
        visibility = Q(assignee=user)
        if production_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
        elif production_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(order__production_area=ProductionOrder.ProductionArea.GENERAL)
                & (
                    Q(order__author=user)
                    | Q(order__tasks__assignee=user)
                    | Q(order__software_tasks__assignee=user)
                )
            )
        if micro_scope == ModuleAccessRule.Scope.ALL:
            visibility |= Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
        elif micro_scope == ModuleAccessRule.Scope.OWN:
            visibility |= Q(
                Q(order__production_area=ProductionOrder.ProductionArea.MICROELECTRONICS)
                & (
                    Q(order__author=user)
                    | Q(order__tasks__assignee=user)
                    | Q(order__software_tasks__assignee=user)
                    | Q(
                        order__microelectronics_stage_assignments__status="active",
                        order__microelectronics_stage_assignments__assignees=user,
                    )
                )
            )
        return queryset.filter(visibility).distinct()

    def _ensure_can_manage_task(self, task):
        if not self.request.user.has_role(User.ROLE_DISPATCHER):
            raise PermissionDenied("You cannot modify software tasks.")
        if action_scope(self.request.user, _module_for_order(task.order)) != ModuleAccessRule.Scope.ALL:
            raise PermissionDenied("You cannot modify software tasks.")

    def _ensure_can_create_for_order(self, order):
        if not self.request.user.has_role(User.ROLE_DISPATCHER):
            raise PermissionDenied("You cannot create software tasks.")
        if action_scope(self.request.user, _module_for_order(order)) != ModuleAccessRule.Scope.ALL:
            raise PermissionDenied("You cannot create software tasks.")

    def _ensure_can_assignee_update(self, task):
        if task.assignee_id != self.request.user.id:
            raise PermissionDenied("You cannot update this software task.")

    def _apply_status_timestamps(self, task, next_status):
        now = timezone.now()
        update_fields = ["status", "updated_at"]
        if next_status == SoftwareDevelopmentTask.Status.IN_WORK and task.actual_start_at is None:
            task.actual_start_at = now
            update_fields.append("actual_start_at")
        if next_status == SoftwareDevelopmentTask.Status.DONE and task.actual_finish_at is None:
            if task.actual_start_at is None:
                task.actual_start_at = now
                update_fields.append("actual_start_at")
            task.actual_finish_at = now
            update_fields.append("actual_finish_at")
        if next_status != SoftwareDevelopmentTask.Status.DONE and task.actual_finish_at is not None:
            task.actual_finish_at = None
            update_fields.append("actual_finish_at")
        task.status = next_status
        return update_fields

    def perform_create(self, serializer):
        self._ensure_can_create_for_order(serializer.validated_data["order"])
        serializer.save(created_by=self.request.user)

    def update(self, request, *args, **kwargs):
        self._ensure_can_manage_task(self.get_object())
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        task = self.get_object()
        if task.assignee_id == request.user.id and not request.user.has_role(User.ROLE_DISPATCHER):
            extra_fields = set(request.data) - self.assignee_update_fields
            if extra_fields:
                raise PermissionDenied("You can update only status and result fields.")
            return super().partial_update(request, *args, **kwargs)
        self._ensure_can_manage_task(task)
        return super().partial_update(request, *args, **kwargs)

    def perform_update(self, serializer):
        task = serializer.save()
        if "status" in serializer.validated_data:
            update_fields = self._apply_status_timestamps(task, task.status)
            task.save(update_fields=update_fields)

    def destroy(self, request, *args, **kwargs):
        self._ensure_can_manage_task(self.get_object())
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="status")
    def status(self, request, pk=None):
        task = self.get_object()
        self._ensure_can_assignee_update(task)
        serializer = SoftwareDevelopmentTaskStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        update_fields = self._apply_status_timestamps(task, serializer.validated_data["status"])
        for field in ["software_version", "result_link", "result_comment"]:
            if field in serializer.validated_data:
                setattr(task, field, serializer.validated_data[field])
                update_fields.append(field)
        task.save(update_fields=sorted(set(update_fields)))
        return Response(self.get_serializer(task).data)

    def _uploaded_files(self, request):
        return request.FILES.getlist("files") or request.FILES.getlist("file")

    def _target_content_type(self, target):
        return ContentType.objects.get_for_model(target, for_concrete_model=False)

    def _attachments_for(self, target):
        return FileAttachment.objects.filter(
            target_content_type=self._target_content_type(target),
            object_id=target.pk,
        )

    def _can_mutate_files(self, task):
        if task.assignee_id == self.request.user.id:
            return
        self._ensure_can_manage_task(task)

    @action(detail=True, methods=["get", "post"], url_path="files")
    def files(self, request, pk=None):
        task = self.get_object()
        if request.method == "GET":
            attachments = self._attachments_for(task).select_related(
                "uploaded_by",
                "target_content_type",
            )
            serializer = FileAttachmentSerializer(
                attachments,
                many=True,
                context=self.get_serializer_context(),
            )
            return Response(serializer.data)

        self._can_mutate_files(task)
        files = self._uploaded_files(request)
        if not files:
            return Response({"files": "This field is required."}, status=response_status.HTTP_400_BAD_REQUEST)
        attachments = [
            FileAttachment.objects.create(
                target_content_type=self._target_content_type(task),
                object_id=task.pk,
                uploaded_by=request.user,
                file=uploaded_file,
                original_name=uploaded_file.name,
                mime_type=getattr(uploaded_file, "content_type", "") or "",
                size=uploaded_file.size,
            )
            for uploaded_file in files
        ]
        serializer = FileAttachmentSerializer(
            attachments,
            many=True,
            context=self.get_serializer_context(),
        )
        return Response(serializer.data, status=response_status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"files/(?P<attachment_id>[^/.]+)")
    def file_detail(self, request, pk=None, attachment_id=None):
        task = self.get_object()
        self._can_mutate_files(task)
        try:
            attachment = self._attachments_for(task).get(pk=attachment_id)
        except FileAttachment.DoesNotExist:
            return Response({"detail": "File not found."}, status=response_status.HTTP_404_NOT_FOUND)
        if attachment.file:
            attachment.file.delete(save=False)
        attachment.delete()
        return Response(status=response_status.HTTP_204_NO_CONTENT)


class MySoftwareDevelopmentTaskListView(ListAPIView):
    serializer_class = SoftwareDevelopmentTaskSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return (
            SoftwareDevelopmentTask.objects.select_related(
                "order",
                "order_line",
                "order_line__item",
                "assignee",
                "created_by",
            )
            .prefetch_related("order__lines__item")
            .filter(assignee=self.request.user)
            .order_by("status", "due_date", "created_at", "id")
        )
