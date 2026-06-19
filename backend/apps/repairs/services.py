from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.repairs.models import (
    RepairRequest,
    RepairRequestEvent,
    RepairRequestLine,
    RepairUnit,
    RepairTask,
    RepairTaskExecution,
)


def record_repair_event(
    request_obj,
    event_type,
    actor=None,
    line=None,
    task=None,
    comment="",
    payload=None,
):
    summary = comment or RepairRequestEvent.EventType(event_type).label
    metadata = payload or {}
    if comment:
        metadata = {**metadata, "comment": comment}
    return RepairRequestEvent.objects.create(
        repair_request=request_obj,
        repair_line=line,
        repair_task=task,
        actor=actor,
        actor_username=getattr(actor, "username", "") if actor else "",
        event_type=event_type,
        summary=summary[:255],
        metadata=metadata,
    )


def sync_repair_request_status(request_obj):
    if request_obj.status in {
        RepairRequest.Status.SHIPPED,
        RepairRequest.Status.CLOSED,
        RepairRequest.Status.CANCELLED,
    }:
        return request_obj

    statuses = set(request_obj.lines.values_list("status", flat=True))
    if not statuses:
        next_status = RepairRequest.Status.RECEIVED
    elif statuses <= {RepairRequestLine.Status.CANCELLED}:
        next_status = RepairRequest.Status.CANCELLED
    elif statuses <= {
        RepairRequestLine.Status.REPAIRED,
        RepairRequestLine.Status.RETURN_UNREPAIRED,
        RepairRequestLine.Status.RETURNED,
        RepairRequestLine.Status.CANCELLED,
    }:
        next_status = RepairRequest.Status.COMPLETED
    elif RepairRequestLine.Status.WAITING_SALES_DECISION in statuses:
        if request_obj.status == RepairRequest.Status.AWAITING_CUSTOMER_APPROVAL:
            next_status = RepairRequest.Status.AWAITING_CUSTOMER_APPROVAL
        else:
            next_status = RepairRequest.Status.WAITING_SALES_DECISION
    elif RepairRequestLine.Status.REPAIRING in statuses:
        next_status = RepairRequest.Status.IN_REPAIR
    elif RepairRequestLine.Status.DIAGNOSTICS in statuses:
        next_status = RepairRequest.Status.DIAGNOSTICS
    elif statuses & {
        RepairRequestLine.Status.WARRANTY_REPAIR,
        RepairRequestLine.Status.APPROVED_REPAIR,
    }:
        next_status = RepairRequest.Status.REPAIR_APPROVED
    else:
        next_status = RepairRequest.Status.RECEIVED

    if request_obj.status != next_status:
        previous_status = request_obj.status
        request_obj.status = next_status
        request_obj.save(update_fields=["status", "updated_at"])
        record_repair_event(
            request_obj,
            RepairRequestEvent.EventType.STATUS_CHANGED,
            comment="Repair request status changed",
            payload={"from": previous_status, "to": next_status, "source": "sync"},
        )
    return request_obj


def _repair_request_visible_number(request_obj):
    return request_obj.display_number or request_obj.number or f"RR-{request_obj.pk:06d}"


def _repair_unit_number(request_obj, unit_no):
    return f"{_repair_request_visible_number(request_obj)}-{unit_no:02d}"


def _sync_line_status_from_units(line):
    active_units = list(line.units.exclude(status=RepairUnit.Status.CANCELLED))
    all_unit_statuses = set(line.units.values_list("status", flat=True))
    if not all_unit_statuses:
        return line
    if not active_units:
        next_status = RepairRequestLine.Status.CANCELLED
        if line.status != next_status:
            line.status = next_status
            line.save(update_fields=["status", "updated_at"])
        return line
    unit_statuses = {unit.status for unit in active_units}

    if all(
        unit.is_diagnostics_complete
        and unit.warranty_status == RepairUnit.WarrantyStatus.WARRANTY
        and unit.status in {RepairUnit.Status.RECEIVED, RepairUnit.Status.DIAGNOSTICS}
        for unit in active_units
    ):
        next_status = RepairRequestLine.Status.WARRANTY_REPAIR
    elif unit_statuses <= {
        RepairUnit.Status.REPAIRED,
        RepairUnit.Status.RETURN_UNREPAIRED,
        RepairUnit.Status.RETURNED,
        RepairUnit.Status.CANCELLED,
    }:
        next_status = RepairRequestLine.Status.REPAIRED
    elif RepairUnit.Status.WAITING_SALES_DECISION in unit_statuses:
        next_status = RepairRequestLine.Status.WAITING_SALES_DECISION
    elif RepairUnit.Status.REPAIRING in unit_statuses:
        next_status = RepairRequestLine.Status.REPAIRING
    elif RepairUnit.Status.APPROVED_REPAIR in unit_statuses:
        next_status = RepairRequestLine.Status.APPROVED_REPAIR
    elif RepairUnit.Status.DIAGNOSTICS in unit_statuses:
        next_status = RepairRequestLine.Status.DIAGNOSTICS
    else:
        next_status = RepairRequestLine.Status.RECEIVED

    if line.status != next_status:
        line.status = next_status
        line.save(update_fields=["status", "updated_at"])
    return line


def sync_repair_line_status_from_units(line):
    return _sync_line_status_from_units(line)


def create_repair_units_for_line(line):
    if line.quantity != line.quantity.to_integral_value():
        raise ValidationError({"quantity": "Repair line quantity must be a whole number."})

    quantity = int(line.quantity)
    request_obj = line.repair_request
    start_no = (
        RepairUnit.objects.filter(repair_line__repair_request=request_obj).count()
        + 1
    )
    units = [
        RepairUnit(
            repair_line=line,
            unit_no=start_no + index,
            number=_repair_unit_number(request_obj, start_no + index),
        )
        for index in range(quantity)
    ]
    RepairUnit.objects.bulk_create(units)
    return units


@transaction.atomic
def send_repair_request_to_sales(request_obj, *, actor=None):
    request_obj = (
        RepairRequest.objects.select_for_update()
        .prefetch_related("lines", "lines__units")
        .get(pk=request_obj.pk)
    )
    units = list(
        RepairUnit.objects.select_for_update()
        .select_related("repair_line", "repair_line__repair_request")
        .filter(repair_line__repair_request=request_obj)
        .exclude(status=RepairUnit.Status.CANCELLED)
        .order_by("unit_no", "id")
    )
    if not units:
        raise ValidationError({"units": "Repair request has no units to send to sales."})

    sales_units = [
        unit
        for unit in units
        if unit.warranty_status == RepairUnit.WarrantyStatus.NON_WARRANTY
    ]
    if not sales_units:
        raise ValidationError(
            {"units": "Repair request has no non-warranty units to send to sales."}
        )

    incomplete_numbers = [
        unit.number for unit in sales_units if not unit.is_diagnostics_complete
    ]
    if incomplete_numbers:
        raise ValidationError(
            {"units": "Complete diagnostics for all non-warranty units before sending to sales."}
        )
    locked_numbers = [
        unit.number
        for unit in sales_units
        if unit.status
        not in {
            RepairUnit.Status.RECEIVED,
            RepairUnit.Status.DIAGNOSTICS,
            RepairUnit.Status.WAITING_SALES_DECISION,
        }
    ]
    if locked_numbers:
        raise ValidationError(
            {"units": "Repair request has units that are already past diagnostics."}
        )

    for unit in sales_units:
        if unit.status != RepairUnit.Status.WAITING_SALES_DECISION:
            unit.status = RepairUnit.Status.WAITING_SALES_DECISION
            unit.save(update_fields=["status", "updated_at"])

    for line in request_obj.lines.all():
        _sync_line_status_from_units(line)

    record_repair_event(
        request_obj,
        RepairRequestEvent.EventType.SENT_TO_SALES,
        actor=actor,
        comment="Repair request sent to sales",
        payload={"units": [unit.number for unit in sales_units]},
    )
    sync_repair_request_status(request_obj)
    return request_obj


@transaction.atomic
def mark_repair_request_awaiting_customer_approval(request_obj, *, actor=None):
    request_obj = (
        RepairRequest.objects.select_for_update()
        .prefetch_related("lines", "lines__units")
        .get(pk=request_obj.pk)
    )
    units_waiting = RepairUnit.objects.filter(
        repair_line__repair_request=request_obj,
        status=RepairUnit.Status.WAITING_SALES_DECISION,
    ).exists()
    if not units_waiting:
        raise ValidationError(
            {"status": "Repair request has no units waiting for sales decision."}
        )
    if request_obj.status not in {
        RepairRequest.Status.WAITING_SALES_DECISION,
        RepairRequest.Status.AWAITING_CUSTOMER_APPROVAL,
    }:
        raise ValidationError(
            {"status": "Customer approval can be requested only while waiting for sales."}
        )

    previous_status = request_obj.status
    request_obj.status = RepairRequest.Status.AWAITING_CUSTOMER_APPROVAL
    request_obj.save(update_fields=["status", "updated_at"])
    record_repair_event(
        request_obj,
        RepairRequestEvent.EventType.CUSTOMER_APPROVAL_REQUESTED,
        actor=actor,
        comment="Repair request is awaiting customer approval",
        payload={"from": previous_status, "to": request_obj.status},
    )
    return request_obj


@transaction.atomic
def mark_repair_request_shipped(request_obj, *, actor=None):
    request_obj = RepairRequest.objects.select_for_update().get(pk=request_obj.pk)
    if request_obj.status not in {
        RepairRequest.Status.COMPLETED,
        RepairRequest.Status.READY_FOR_PICKUP,
    }:
        raise ValidationError(
            {"status": "Repair request can be shipped only after completion."}
        )

    previous_status = request_obj.status
    request_obj.status = RepairRequest.Status.SHIPPED
    request_obj.save(update_fields=["status", "updated_at"])
    record_repair_event(
        request_obj,
        RepairRequestEvent.EventType.SHIPPED,
        actor=actor,
        comment="Repair request shipped",
        payload={"from": previous_status, "to": request_obj.status},
    )
    return request_obj


@transaction.atomic
def record_unit_sales_decision(
    unit,
    *,
    decision,
    reason="",
    assignee=None,
    actor=None,
):
    unit = (
        RepairUnit.objects.select_for_update()
        .select_related("repair_line", "repair_line__repair_request")
        .get(pk=unit.pk)
    )
    if decision not in {
        RepairUnit.CustomerDecision.REPAIR,
        RepairUnit.CustomerDecision.RETURN_UNREPAIRED,
    }:
        raise ValidationError({"decision": "Invalid sales decision."})
    if unit.customer_decision != RepairUnit.CustomerDecision.UNKNOWN:
        raise ValidationError({"decision": "Sales decision has already been recorded."})
    if unit.status != RepairUnit.Status.WAITING_SALES_DECISION:
        raise ValidationError(
            {"status": "Sales decision is allowed only while the unit is waiting for sales decision."}
        )
    if not unit.is_diagnostics_complete:
        raise ValidationError({"units": "Complete diagnostics before sales decision."})

    unit.customer_decision = decision
    unit.sales_decision_reason = reason
    created_task = None
    if decision == RepairUnit.CustomerDecision.REPAIR:
        unit.status = RepairUnit.Status.APPROVED_REPAIR
    else:
        unit.status = RepairUnit.Status.RETURN_UNREPAIRED
    unit.save(
        update_fields=[
            "customer_decision",
            "sales_decision_reason",
            "status",
            "updated_at",
        ]
    )

    line = unit.repair_line
    line.customer_decision = decision
    if reason:
        line.notes = reason
    _sync_line_status_from_units(line)
    line.save(update_fields=["customer_decision", "notes", "updated_at"])

    record_repair_event(
        line.repair_request,
        RepairRequestEvent.EventType.SALES_DECISION_RECORDED,
        actor=actor,
        line=line,
        comment="Sales decision recorded",
        payload={"decision": decision, "reason": reason, "unit": unit.number},
    )

    sync_repair_request_status(line.repair_request)
    return unit, created_task


@transaction.atomic
def record_line_diagnostics(
    line,
    *,
    is_warranty,
    failure_reason="",
    notes="",
    photos=None,
    actor=None,
):
    line.warranty_status = (
        RepairRequestLine.WarrantyStatus.WARRANTY
        if is_warranty
        else RepairRequestLine.WarrantyStatus.NON_WARRANTY
    )
    line.status = (
        RepairRequestLine.Status.WARRANTY_REPAIR
        if is_warranty
        else RepairRequestLine.Status.WAITING_SALES_DECISION
    )
    line.failure_reason = failure_reason
    line.diagnostics_result = notes
    line.save(
        update_fields=[
            "warranty_status",
            "status",
            "failure_reason",
            "diagnostics_result",
            "updated_at",
        ]
    )
    record_repair_event(
        line.repair_request,
        RepairRequestEvent.EventType.DIAGNOSTICS_RECORDED,
        actor=actor,
        line=line,
        comment="Diagnostics recorded",
        payload={
            "is_warranty": is_warranty,
            "failure_reason": failure_reason,
            "notes": notes,
            "photos": photos or [],
        },
    )
    sync_repair_request_status(line.repair_request)
    return line


@transaction.atomic
def record_sales_decision(
    line,
    *,
    decision,
    reason="",
    assignee=None,
    actor=None,
):
    line = (
        RepairRequestLine.objects.select_for_update()
        .select_related("repair_request")
        .get(pk=line.pk)
    )
    if decision not in RepairRequestLine.CustomerDecision.values:
        raise ValidationError({"decision": "Invalid sales decision."})
    if decision == RepairRequestLine.CustomerDecision.UNKNOWN:
        raise ValidationError({"decision": "Decision is required."})
    if line.customer_decision != RepairRequestLine.CustomerDecision.UNKNOWN:
        raise ValidationError({"decision": "Sales decision has already been recorded."})
    if line.status != RepairRequestLine.Status.WAITING_SALES_DECISION:
        raise ValidationError(
            {"status": "Sales decision is allowed only while the line is waiting for sales decision."}
        )
    if line.warranty_status != RepairRequestLine.WarrantyStatus.NON_WARRANTY:
        raise ValidationError(
            {"warranty_status": "Sales decision is allowed only for non-warranty repair lines."}
        )
    line.customer_decision = decision
    line.notes = reason
    created_task = None
    if decision == RepairRequestLine.CustomerDecision.REPAIR:
        line.status = RepairRequestLine.Status.APPROVED_REPAIR
    else:
        line.status = RepairRequestLine.Status.RETURN_UNREPAIRED
    line.save(update_fields=["customer_decision", "notes", "status", "updated_at"])

    record_repair_event(
        line.repair_request,
        RepairRequestEvent.EventType.SALES_DECISION_RECORDED,
        actor=actor,
        line=line,
        comment="Sales decision recorded",
        payload={"decision": decision, "reason": reason},
    )

    sync_repair_request_status(line.repair_request)
    return line, created_task


@transaction.atomic
def update_repair_task_status(task, *, status, actor=None, quantity_done=None, notes=""):
    task = (
        RepairTask.objects.select_for_update()
        .select_related("repair_line", "repair_line__repair_request")
        .get(pk=task.pk)
    )
    if status not in RepairTask.Status.values:
        raise ValidationError({"status": "Invalid repair task status."})
    if actor is None:
        raise ValidationError({"actor": "Actor is required."})

    now = timezone.now()
    previous_status = task.status
    terminal_statuses = {RepairTask.Status.DONE, RepairTask.Status.CANCELLED}
    if previous_status in terminal_statuses and status in terminal_statuses:
        raise ValidationError({"status": "Terminal repair task status has already been recorded."})

    quantity = quantity_done
    if quantity is None and status == RepairTask.Status.DONE:
        quantity = task.planned_quantity - task.actual_quantity
    if quantity is None:
        quantity = Decimal("0.000")

    if quantity < 0:
        raise ValidationError({"quantity_done": "Quantity done cannot be negative."})
    if status == RepairTask.Status.DONE:
        if quantity <= 0:
            raise ValidationError({"quantity_done": "Done quantity must be greater than zero."})
        new_actual_quantity = task.actual_quantity + quantity
        if new_actual_quantity > task.planned_quantity:
            raise ValidationError({"quantity_done": "Done quantity exceeds planned quantity."})
        if new_actual_quantity < task.planned_quantity:
            raise ValidationError(
                {"quantity_done": "Done status requires completing the planned quantity."}
            )

    open_execution = task.executions.filter(finished_at__isnull=True).order_by("-started_at").first()
    if status == RepairTask.Status.IN_PROGRESS:
        if task.actual_start_at is None:
            task.actual_start_at = now
        task.actual_finish_at = None
        if open_execution is None:
            RepairTaskExecution.objects.create(
                task=task,
                employee=actor,
                started_at=now,
                result=status,
                comment=notes,
            )
    elif status in {RepairTask.Status.PAUSED, RepairTask.Status.DONE, RepairTask.Status.CANCELLED}:
        if task.actual_start_at is None:
            task.actual_start_at = now
        if open_execution is None:
            open_execution = RepairTaskExecution.objects.create(
                task=task,
                employee=actor,
                started_at=now,
                result=status,
                comment=notes,
            )
        open_execution.finished_at = now
        open_execution.result = status
        open_execution.quantity_done = quantity
        open_execution.comment = notes
        open_execution.save(
            update_fields=[
                "finished_at",
                "result",
                "quantity_done",
                "comment",
                "updated_at",
            ]
        )
        if status == RepairTask.Status.DONE:
            task.actual_quantity += quantity
            task.actual_finish_at = now
            if task.actual_quantity == task.planned_quantity:
                task.repair_line.status = RepairRequestLine.Status.REPAIRED
                task.repair_line.save(update_fields=["status", "updated_at"])
    else:
        if task.actual_start_at is None and status == RepairTask.Status.ASSIGNED:
            task.actual_finish_at = None

    task.status = status
    if notes:
        task.notes = notes
    task.save()
    record_repair_event(
        task.repair_line.repair_request,
        RepairRequestEvent.EventType.REPAIR_TASK_STATUS_CHANGED,
        actor=actor,
        line=task.repair_line,
        task=task,
        comment="Repair task status changed",
        payload={"from": previous_status, "to": task.status, "quantity_done": str(quantity)},
    )
    sync_repair_request_status(task.repair_line.repair_request)
    return task
