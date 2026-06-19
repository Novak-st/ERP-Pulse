from django.contrib.contenttypes.models import ContentType

from apps.logistics.models import LogisticsTask
from apps.production.models import ProductionOrder
from apps.purchasing.models import PurchaseRequest
from apps.repairs.models import RepairRequest
from apps.tasks.models import ProductionTask


TARGET_MODELS = {
    "purchase_request": PurchaseRequest,
    "production_order": ProductionOrder,
    "production_task": ProductionTask,
    "logistics_task": LogisticsTask,
    "repair_request": RepairRequest,
}


def content_type_for_target_type(target_type):
    return ContentType.objects.get_for_model(
        TARGET_MODELS[target_type],
        for_concrete_model=False,
    )


def target_type_for_content_type(content_type):
    for target_type, model in TARGET_MODELS.items():
        if content_type == ContentType.objects.get_for_model(model, for_concrete_model=False):
            return target_type
    return content_type.model
