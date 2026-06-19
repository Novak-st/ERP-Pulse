from decimal import Decimal

from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.production.models import (
    MicroelectronicsStageAssignment,
    MicroelectronicsWipMovement,
    ProductionOrder,
    ProductionOrderLine,
)
from apps.production.services import (
    _consume_material_reservations_for_production,
    complete_order_line_status,
    reserve_order_line,
)


Stage = MicroelectronicsWipMovement.Stage

BALANCE_STAGES = (
    Stage.PLAN,
    Stage.SMT,
    Stage.MANUAL_ASSEMBLY,
    Stage.FLASHING,
    Stage.QC,
    Stage.READY_FOR_STOCK,
    Stage.REWORK,
    Stage.SCRAP,
)
START_TARGET_STAGES = {
    Stage.SMT,
    Stage.MANUAL_ASSEMBLY,
    Stage.FLASHING,
    Stage.QC,
}
VALID_STAGE_VALUES = {stage.value for stage in Stage}
ASSIGNABLE_STAGES = {
    Stage.SMT,
    Stage.MANUAL_ASSEMBLY,
    Stage.FLASHING,
    Stage.QC,
    Stage.READY_FOR_STOCK,
    Stage.REWORK,
}


def _to_decimal_quantity(quantity) -> Decimal:
    decimal_quantity = quantity if isinstance(quantity, Decimal) else Decimal(str(quantity))
    if decimal_quantity <= Decimal("0.000"):
        raise ValueError("Quantity must be positive.")
    return decimal_quantity


def _validate_stage(stage: str) -> str:
    if stage not in VALID_STAGE_VALUES:
        raise ValueError("Unknown microelectronics WIP stage.")
    return stage


def _validate_microelectronics_order(order: ProductionOrder) -> None:
    if order.production_area != ProductionOrder.ProductionArea.MICROELECTRONICS:
        raise ValueError("Order must belong to microelectronics production.")
    if order.production_type != ProductionOrder.ProductionType.TO_STOCK:
        raise ValueError("Microelectronics WIP is supported only for to-stock orders.")


def _lock_microelectronics_order(order: ProductionOrder) -> ProductionOrder:
    return _lock_microelectronics_order_by_id(order.pk)


def _lock_microelectronics_order_by_id(order_id: int) -> ProductionOrder:
    locked_order = ProductionOrder.objects.select_for_update().get(pk=order_id)
    _validate_microelectronics_order(locked_order)
    return locked_order


def _single_order_line(order: ProductionOrder) -> ProductionOrderLine:
    lines = list(order.lines.select_related("item", "specification", "warehouse").all())
    if len(lines) != 1:
        raise ValueError("Microelectronics WIP MVP supports exactly one order line.")
    return lines[0]


def _locked_single_order_line(order: ProductionOrder) -> ProductionOrderLine:
    lines = list(
        order.lines.select_for_update()
        .select_related("item", "specification", "warehouse")
        .all()
    )
    if len(lines) != 1:
        raise ValueError("Microelectronics WIP MVP supports exactly one order line.")
    return lines[0]


def _locked_requested_single_order_line(
    order: ProductionOrder,
    requested_order_line_id: int,
) -> ProductionOrderLine:
    line = _locked_single_order_line(order)
    if line.pk != requested_order_line_id:
        raise ValueError("Order line must be the microelectronics order line.")
    return line


def _create_movement(
    *,
    order_line: ProductionOrderLine,
    source_stage: str,
    target_stage: str,
    quantity: Decimal,
    actor,
    comment: str = "",
    defect_reason: str = "",
) -> MicroelectronicsWipMovement:
    return MicroelectronicsWipMovement.objects.create(
        order=order_line.order,
        order_line=order_line,
        source_stage=source_stage,
        target_stage=target_stage,
        quantity=quantity,
        actor=actor,
        comment=comment or "",
        defect_reason=defect_reason or "",
    )


def _effective_assignees(*, assignees, actor):
    if assignees is not None:
        return list(assignees)
    if actor and actor.has_role(User.ROLE_EMPLOYEE):
        return [actor]
    return []


def _create_stage_assignment(
    *,
    movement: MicroelectronicsWipMovement,
    stage: str,
    quantity: Decimal,
    assignees,
    actor,
    comment: str = "",
) -> None:
    if stage not in ASSIGNABLE_STAGES:
        return
    assignment = MicroelectronicsStageAssignment.objects.create(
        order=movement.order,
        order_line=movement.order_line,
        movement=movement,
        stage=stage,
        quantity=quantity,
        comment=comment or "",
    )
    assignment.assignees.set(_effective_assignees(assignees=assignees, actor=actor))


def _consume_stage_assignments(
    *,
    order_line: ProductionOrderLine,
    stage: str,
    quantity: Decimal,
) -> None:
    if stage not in ASSIGNABLE_STAGES:
        return
    remaining = quantity
    assignments = (
        MicroelectronicsStageAssignment.objects.select_for_update()
        .filter(
            order_line=order_line,
            stage=stage,
            status=MicroelectronicsStageAssignment.Status.ACTIVE,
            quantity__gt=0,
        )
        .order_by("created_at", "id")
    )
    for assignment in assignments:
        if remaining <= Decimal("0.000"):
            break
        if assignment.quantity <= remaining:
            remaining -= assignment.quantity
            assignment.quantity = Decimal("0.000")
            assignment.status = MicroelectronicsStageAssignment.Status.CLOSED
            assignment.save(update_fields=["quantity", "status", "updated_at"])
        else:
            assignment.quantity -= remaining
            remaining = Decimal("0.000")
            assignment.save(update_fields=["quantity", "updated_at"])


def calculate_microelectronics_balances(order: ProductionOrder) -> dict[str, Decimal]:
    line = _single_order_line(order)
    balances = {stage.value: Decimal("0.000") for stage in BALANCE_STAGES}
    balances[Stage.PLAN] = line.planned_quantity

    movements = order.microelectronics_wip_movements.filter(order_line=line).order_by(
        "created_at",
        "id",
    )
    for movement in movements:
        quantity = movement.quantity
        if movement.source_stage in balances:
            balances[movement.source_stage] -= quantity
        if movement.target_stage in balances:
            balances[movement.target_stage] += quantity
    return balances


@transaction.atomic
def start_microelectronics_batch(
    order: ProductionOrder,
    target_stage: str,
    actor,
    comment: str = "",
    assignees=None,
) -> MicroelectronicsWipMovement:
    target_stage = _validate_stage(target_stage)
    if target_stage not in START_TARGET_STAGES:
        raise ValueError("Microelectronics batch must start in SMT, manual assembly, flashing, or QC.")

    locked_order = _lock_microelectronics_order(order)
    line = _locked_single_order_line(locked_order)
    if locked_order.microelectronics_wip_movements.exists():
        raise ValueError("Microelectronics batch has already been started.")

    reserve_order_line(order_line=line)
    try:
        with transaction.atomic():
            movement = _create_movement(
                order_line=line,
                source_stage=Stage.PLAN,
                target_stage=target_stage,
                quantity=line.planned_quantity,
                actor=actor,
                comment=comment,
            )
            _create_stage_assignment(
                movement=movement,
                stage=target_stage,
                quantity=line.planned_quantity,
                assignees=assignees,
                actor=actor,
                comment=comment,
            )
            return movement
    except IntegrityError as exc:
        raise ValueError("Microelectronics batch has already been started.") from exc


@transaction.atomic
def transfer_microelectronics_wip(
    order: ProductionOrder,
    source_stage: str,
    target_stage: str,
    quantity,
    actor,
    comment: str = "",
    assignees=None,
) -> MicroelectronicsWipMovement:
    source_stage = _validate_stage(source_stage)
    target_stage = _validate_stage(target_stage)
    quantity = _to_decimal_quantity(quantity)
    if source_stage == Stage.PLAN:
        raise ValueError("Use start_microelectronics_batch to move quantity out of plan.")
    if source_stage == Stage.SCRAP:
        raise ValueError("Scrap quantity cannot be moved through WIP transfer.")
    if source_stage == Stage.STOCK:
        raise ValueError("Stock quantity cannot be moved through WIP transfer.")
    if target_stage in {Stage.PLAN, Stage.SCRAP, Stage.STOCK}:
        raise ValueError("Target stage must be an active WIP stage.")
    defect_reason = ""
    if target_stage == Stage.REWORK:
        defect_reason = comment.strip()
        if not defect_reason:
            raise ValueError("Rework requires a comment.")
        comment = defect_reason

    locked_order = _lock_microelectronics_order(order)
    line = _locked_single_order_line(locked_order)
    balances = calculate_microelectronics_balances(locked_order)
    if quantity > balances.get(source_stage, Decimal("0.000")):
        raise ValueError("Quantity exceeds source WIP balance.")

    _consume_stage_assignments(order_line=line, stage=source_stage, quantity=quantity)
    movement = _create_movement(
        order_line=line,
        source_stage=source_stage,
        target_stage=target_stage,
        quantity=quantity,
        actor=actor,
        comment=comment,
        defect_reason=defect_reason,
    )
    _create_stage_assignment(
        movement=movement,
        stage=target_stage,
        quantity=quantity,
        assignees=assignees,
        actor=actor,
        comment=comment,
    )
    return movement


@transaction.atomic
def receive_microelectronics_ready_quantity(
    order_line: ProductionOrderLine,
    quantity,
    actor,
    comment: str = "",
) -> ProductionOrderLine:
    quantity = _to_decimal_quantity(quantity)
    locked_order = _lock_microelectronics_order_by_id(order_line.order_id)
    line = _locked_requested_single_order_line(locked_order, order_line.pk)
    balances = calculate_microelectronics_balances(locked_order)
    if quantity > balances[Stage.READY_FOR_STOCK]:
        raise ValueError("Quantity exceeds ready-for-stock WIP balance.")

    completed_line = complete_order_line_status(
        order_line=line,
        quantity=quantity,
    )
    _consume_stage_assignments(order_line=completed_line, stage=Stage.READY_FOR_STOCK, quantity=quantity)
    _create_movement(
        order_line=completed_line,
        source_stage=Stage.READY_FOR_STOCK,
        target_stage=Stage.STOCK,
        quantity=quantity,
        actor=actor,
        comment=comment,
    )
    return completed_line


@transaction.atomic
def record_microelectronics_final_scrap(
    order_line: ProductionOrderLine,
    source_stage: str,
    quantity,
    actor,
    reason: str,
) -> MicroelectronicsWipMovement:
    source_stage = _validate_stage(source_stage)
    quantity = _to_decimal_quantity(quantity)
    if source_stage in {Stage.PLAN, Stage.SCRAP, Stage.STOCK}:
        raise ValueError("Final scrap must come from an active WIP stage.")
    if not reason or not reason.strip():
        raise ValueError("Scrap reason is required.")

    locked_order = _lock_microelectronics_order_by_id(order_line.order_id)
    line = _locked_requested_single_order_line(locked_order, order_line.pk)
    balances = calculate_microelectronics_balances(locked_order)
    if quantity > balances.get(source_stage, Decimal("0.000")):
        raise ValueError("Quantity exceeds source WIP balance.")

    _consume_stage_assignments(order_line=line, stage=source_stage, quantity=quantity)
    _consume_material_reservations_for_production(order_line=line, quantity=quantity)
    line.scrapped_quantity += quantity
    line.save(update_fields=["scrapped_quantity", "updated_at"])
    return _create_movement(
        order_line=line,
        source_stage=source_stage,
        target_stage=Stage.SCRAP,
        quantity=quantity,
        actor=actor,
        defect_reason=reason.strip(),
    )


def microelectronics_defect_report_rows() -> list[dict]:
    orders = (
        ProductionOrder.objects.filter(
            microelectronics_wip_movements__target_stage__in=[
                Stage.REWORK,
                Stage.SCRAP,
            ],
        )
        .distinct()
        .order_by("number", "id")
    )
    rows = []
    for order in orders:
        line = _single_order_line(order)
        defect_movements = list(
            order.microelectronics_wip_movements.filter(
                order_line=line,
                target_stage__in=[Stage.REWORK, Stage.SCRAP],
            ).order_by("created_at", "id")
        )
        rework_quantity = sum(
            (
                movement.quantity
                for movement in defect_movements
                if movement.target_stage == Stage.REWORK
            ),
            Decimal("0.000"),
        )
        scrap_quantity = sum(
            (
                movement.quantity
                for movement in defect_movements
                if movement.target_stage == Stage.SCRAP
            ),
            Decimal("0.000"),
        )
        if rework_quantity <= 0 and scrap_quantity <= 0:
            continue
        latest_scrap = next(
            (
                movement
                for movement in reversed(defect_movements)
                if movement.target_stage == Stage.SCRAP and movement.defect_reason
            ),
            None,
        )
        rows.append(
            {
                "order_id": order.id,
                "order_number": order.number,
                "order_line_id": line.id,
                "item_id": line.item_id,
                "item_sku": line.item.sku,
                "item_name": line.item.name,
                "rework_quantity": rework_quantity,
                "scrap_quantity": scrap_quantity,
                "latest_defect_reason": latest_scrap.defect_reason if latest_scrap else "",
            }
        )
    return rows
