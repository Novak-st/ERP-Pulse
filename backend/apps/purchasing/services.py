from decimal import Decimal

from django.db import transaction

from apps.inventory.services import receive_stock
from apps.purchasing.models import PurchaseRequest, PurchaseRequestEvent, PurchaseRequestLine


def record_purchase_request_event(
    *,
    purchase_request: PurchaseRequest,
    event_type: str,
    actor,
    summary: str,
    metadata=None,
):
    return PurchaseRequestEvent.objects.create(
        purchase_request=purchase_request,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        actor_username=actor.get_username() if getattr(actor, "is_authenticated", False) else "",
        event_type=event_type,
        summary=summary,
        metadata=metadata or {},
    )


@transaction.atomic
def confirm_purchase_receipt(*, purchase_request: PurchaseRequest, receipt_lines, user, comment=""):
    locked_request = (
        PurchaseRequest.objects.select_for_update()
        .prefetch_related("lines")
        .get(pk=purchase_request.pk)
    )
    line_ids = [receipt_line["line"].id for receipt_line in receipt_lines]
    lines_by_id = {
        line.id: line
        for line in PurchaseRequestLine.objects.select_for_update().filter(
            purchase_request=locked_request,
            id__in=line_ids,
        )
    }
    if len(lines_by_id) != len(set(line_ids)):
        raise ValueError("Receipt line does not belong to this purchase request.")

    previous_status = locked_request.status
    total_quantity = Decimal("0.000")
    received_lines = []
    for receipt_line in receipt_lines:
        line = lines_by_id[receipt_line["line"].id]
        quantity = receipt_line["quantity"]
        if quantity <= Decimal("0.000"):
            raise ValueError("Receipt quantity must be positive.")
        if quantity > line.remaining_quantity:
            raise ValueError("Receipt quantity exceeds remaining ordered quantity.")

        receive_stock(
            warehouse=line.warehouse,
            item=line.item,
            quantity=quantity,
            comment=comment,
            user=user,
            purchase_request_line=line,
        )
        line.received_quantity += quantity
        line.save(update_fields=["received_quantity", "updated_at"])
        total_quantity += quantity
        received_lines.append(
            {
                "line": line.id,
                "item": line.item_id,
                "quantity": str(quantity),
                "received_quantity": str(line.received_quantity),
                "ordered_quantity": str(line.ordered_quantity),
            }
        )

    locked_request.refresh_receipt_status()
    locked_request.refresh_from_db()
    record_purchase_request_event(
        purchase_request=locked_request,
        event_type=PurchaseRequestEvent.EventType.RECEIPT_CONFIRMED,
        actor=user,
        summary="Приход подтвержден",
        metadata={
            "total_quantity": str(total_quantity),
            "lines": received_lines,
            "comment": comment or "",
        },
    )
    if previous_status != locked_request.status:
        record_purchase_request_event(
            purchase_request=locked_request,
            event_type=PurchaseRequestEvent.EventType.STATUS_CHANGED,
            actor=user,
            summary="Статус заявки изменен",
            metadata={
                "from": previous_status,
                "to": locked_request.status,
                "source": "receipt",
            },
        )
    return locked_request
