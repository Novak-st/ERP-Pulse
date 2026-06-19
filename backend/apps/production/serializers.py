import re
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.bom.models import Specification
from apps.accounts.models import User
from apps.catalog.models import Item
from apps.inventory.models import StockReservation
from apps.production.models import (
    MicroelectronicsStageAssignment,
    MicroelectronicsTag,
    MicroelectronicsWipMovement,
    ProductionOrder,
    ProductionOrderLine,
    ProductionShipment,
    ProductionShipmentLine,
)
from apps.production.microelectronics import calculate_microelectronics_balances
from apps.production.services import (
    analyze_order_availability,
    availability_status_from_report,
    calculate_lines_readiness,
)
from apps.tasks.models import ProductionTask
from apps.warehouses.models import Warehouse

MONEY_QUANT = Decimal("0.001")
PERCENT_QUANT = Decimal("0.001")
QUANTITY_QUANT = Decimal("0.001")
MICROELECTRONICS_NUMBER_RE = re.compile(r"^МЭ-(\d{4})$")


Stage = MicroelectronicsWipMovement.Stage
MICROELECTRONICS_START_STAGE_CHOICES = [
    (Stage.SMT, Stage.SMT.label),
    (Stage.MANUAL_ASSEMBLY, Stage.MANUAL_ASSEMBLY.label),
    (Stage.FLASHING, Stage.FLASHING.label),
    (Stage.QC, Stage.QC.label),
]
MICROELECTRONICS_ACTIVE_STAGE_CHOICES = [
    (Stage.SMT, Stage.SMT.label),
    (Stage.MANUAL_ASSEMBLY, Stage.MANUAL_ASSEMBLY.label),
    (Stage.FLASHING, Stage.FLASHING.label),
    (Stage.QC, Stage.QC.label),
    (Stage.READY_FOR_STOCK, Stage.READY_FOR_STOCK.label),
    (Stage.REWORK, Stage.REWORK.label),
]


def format_quantity(value):
    return str(value.quantize(QUANTITY_QUANT))


def next_microelectronics_order_number():
    max_number = 0
    for number in ProductionOrder.objects.filter(number__startswith="МЭ-").values_list("number", flat=True):
        match = MICROELECTRONICS_NUMBER_RE.match(number)
        if match:
            max_number = max(max_number, int(match.group(1)))
    return f"МЭ-{max_number + 1:04d}"


def format_microelectronics_balances(order):
    if order.production_area != ProductionOrder.ProductionArea.MICROELECTRONICS:
        return {}
    try:
        balances = calculate_microelectronics_balances(order)
    except ValueError:
        return {}
    return {
        stage: format_quantity(quantity)
        for stage, quantity in balances.items()
    }


def format_microelectronics_assignments(order):
    if order.production_area != ProductionOrder.ProductionArea.MICROELECTRONICS:
        return {}
    rows = (
        order.microelectronics_stage_assignments.filter(
            status=MicroelectronicsStageAssignment.Status.ACTIVE,
            quantity__gt=0,
        )
        .prefetch_related("assignees")
        .order_by("created_at", "id")
    )
    assignments = {}
    for row in rows:
        assignments.setdefault(row.stage, []).append(
            {
                "id": row.id,
                "stage": row.stage,
                "quantity": format_quantity(row.quantity),
                "assignees": [
                    {
                        "id": assignee.id,
                        "username": assignee.username,
                        "full_name": assignee.full_name,
                    }
                    for assignee in row.assignees.all()
                ],
                "comment": row.comment,
            }
        )
    return assignments


def specification_unit_cost(specification):
    if specification is None:
        return Decimal("0.000")
    return sum(
        (line.quantity * line.component.purchase_price for line in specification.lines.all()),
        Decimal("0.000"),
    ).quantize(MONEY_QUANT)


def order_line_unit_cost(order_line):
    if order_line.specification_id:
        return specification_unit_cost(order_line.specification)
    return order_line.item.purchase_price.quantize(MONEY_QUANT)


def profitability_percent(*, sale_price, unit_cost):
    if sale_price <= 0 or unit_cost <= 0:
        return Decimal("0.000")
    return (((sale_price - unit_cost) / unit_cost) * Decimal("100")).quantize(PERCENT_QUANT)


def production_tasks_status(tasks):
    active_tasks = [
        task
        for task in tasks
        if task.status != ProductionTask.Status.CANCELLED
    ]
    if not active_tasks:
        return "none"
    statuses = {task.status for task in active_tasks}
    if statuses == {ProductionTask.Status.DONE}:
        return "done"
    if statuses & {ProductionTask.Status.IN_PROGRESS, ProductionTask.Status.PAUSED}:
        return "in_progress"
    if statuses <= {ProductionTask.Status.NEW, ProductionTask.Status.ASSIGNED}:
        return "created"
    return "mixed"


def open_material_reservations_count(order):
    if not hasattr(order, "_serializer_open_material_reservations_count"):
        order._serializer_open_material_reservations_count = StockReservation.objects.filter(
            production_order=order,
            reservation_type=StockReservation.ReservationType.MATERIAL,
            is_closed=False,
        ).count()
    return order._serializer_open_material_reservations_count


def coerce_microelectronics_production_type(attrs, instance=None):
    production_area = attrs.get(
        "production_area",
        getattr(instance, "production_area", ProductionOrder.ProductionArea.GENERAL),
    )
    if production_area == ProductionOrder.ProductionArea.MICROELECTRONICS:
        attrs["production_type"] = ProductionOrder.ProductionType.TO_STOCK
    return attrs


def assign_microelectronics_number(attrs, instance=None):
    production_area = attrs.get(
        "production_area",
        getattr(instance, "production_area", ProductionOrder.ProductionArea.GENERAL),
    )
    if instance is None and production_area == ProductionOrder.ProductionArea.MICROELECTRONICS:
        if not attrs.get("number"):
            attrs["number"] = next_microelectronics_order_number()
        return attrs
    if instance is None and not attrs.get("number"):
        raise serializers.ValidationError({"number": "This field is required."})
    return attrs


def validate_microelectronics_area_lock(attrs, instance=None):
    if (
        instance
        and instance.production_area == ProductionOrder.ProductionArea.MICROELECTRONICS
        and instance.microelectronics_wip_movements.exists()
        and attrs.get("production_area", instance.production_area) != instance.production_area
    ):
        raise serializers.ValidationError(
            {
                "production_area": (
                    "Production area cannot be changed after microelectronics WIP "
                    "movements have been recorded."
                )
            }
        )
    return attrs


class MicroelectronicsTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = MicroelectronicsTag
        fields = ["id", "name", "color", "is_active", "sort_order", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


class ProductionOrderLineSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    specification_code = serializers.CharField(source="specification.code", read_only=True)
    specification_version = serializers.CharField(source="specification.version", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    unit_symbol = serializers.CharField(source="unit.symbol", read_only=True)
    has_open_reservations = serializers.SerializerMethodField()
    unit_cost = serializers.SerializerMethodField()
    profitability_percent = serializers.SerializerMethodField()

    class Meta:
        model = ProductionOrderLine
        fields = [
            "id",
            "order",
            "line_no",
            "item",
            "item_sku",
            "item_name",
            "specification",
            "specification_code",
            "specification_version",
            "warehouse",
            "warehouse_code",
            "planned_quantity",
            "unit_cost",
            "sale_price",
            "profitability_percent",
            "produced_quantity",
            "scrapped_quantity",
            "shipped_quantity",
            "has_open_reservations",
            "unit",
            "unit_symbol",
            "status",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "produced_quantity",
            "scrapped_quantity",
            "shipped_quantity",
            "has_open_reservations",
            "unit_cost",
            "profitability_percent",
            "created_at",
            "updated_at",
        ]

    def get_has_open_reservations(self, obj):
        return StockReservation.objects.filter(
            production_order=obj.order,
            production_order_line=obj,
            is_closed=False,
        ).exists()

    def get_unit_cost(self, obj):
        return str(order_line_unit_cost(obj))

    def get_profitability_percent(self, obj):
        return str(
            profitability_percent(
                sale_price=obj.sale_price,
                unit_cost=order_line_unit_cost(obj),
            )
        )


class ProductionOrderSerializer(serializers.ModelSerializer):
    lines = ProductionOrderLineSerializer(many=True, read_only=True)
    author_username = serializers.CharField(source="author.username", read_only=True)
    author_full_name = serializers.CharField(source="author.full_name", read_only=True)
    source_order_number = serializers.CharField(source="source_order.number", read_only=True)
    source_order_line_no = serializers.IntegerField(source="source_order_line.line_no", read_only=True)
    source_component_name = serializers.CharField(source="source_component.name", read_only=True)
    source_component_sku = serializers.CharField(source="source_component.sku", read_only=True)
    lines_count = serializers.SerializerMethodField()
    primary_item_name = serializers.SerializerMethodField()
    primary_unit_symbol = serializers.SerializerMethodField()
    planned_quantity_total = serializers.SerializerMethodField()
    produced_quantity_total = serializers.SerializerMethodField()
    shipped_quantity_total = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    tasks_status = serializers.SerializerMethodField()
    has_shortage = serializers.SerializerMethodField()
    lines_done_count = serializers.SerializerMethodField()
    lines_total_count = serializers.SerializerMethodField()
    lines_readiness_status = serializers.SerializerMethodField()
    has_unready_lines = serializers.SerializerMethodField()
    wip_balances = serializers.SerializerMethodField()
    wip_assignments = serializers.SerializerMethodField()
    has_open_material_reservations = serializers.SerializerMethodField()
    open_material_reservations_count = serializers.SerializerMethodField()

    class Meta:
        model = ProductionOrder
        fields = [
            "id",
            "number",
            "customer_order_number",
            "customer_name",
            "company",
            "delivery",
            "responsible",
            "packaging",
            "status",
            "production_type",
            "production_area",
            "pcb_revision",
            "firmware_version",
            "defect_notes",
            "microelectronics_tags",
            "planned_start_at",
            "planned_finish_at",
            "actual_start_at",
            "actual_finish_at",
            "actual_shipped_at",
            "places_count",
            "author",
            "author_username",
            "author_full_name",
            "source_order",
            "source_order_number",
            "source_order_line",
            "source_order_line_no",
            "source_component",
            "source_component_name",
            "source_component_sku",
            "source_shortage_quantity",
            "availability_checked_at",
            "cancellation_reason",
            "notes",
            "lines",
            "lines_count",
            "primary_item_name",
            "primary_unit_symbol",
            "planned_quantity_total",
            "produced_quantity_total",
            "shipped_quantity_total",
            "availability_status",
            "tasks_status",
            "has_shortage",
            "lines_done_count",
            "lines_total_count",
            "lines_readiness_status",
            "has_unready_lines",
            "has_open_material_reservations",
            "open_material_reservations_count",
            "wip_balances",
            "wip_assignments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "author",
            "source_order",
            "source_order_line",
            "source_component",
            "source_shortage_quantity",
            "actual_shipped_at",
            "places_count",
            "availability_checked_at",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "number": {"required": False, "allow_blank": True},
        }

    def validate(self, attrs):
        validate_microelectronics_area_lock(attrs, self.instance)
        assign_microelectronics_number(attrs, self.instance)
        return coerce_microelectronics_production_type(attrs, self.instance)

    def get_lines_count(self, obj):
        return len(self._order_lines(obj))

    def get_primary_item_name(self, obj):
        lines = self._order_lines(obj)
        return lines[0].item.name if lines else ""

    def get_primary_unit_symbol(self, obj):
        lines = self._order_lines(obj)
        if not lines:
            return ""
        line = lines[0]
        if line.unit_id:
            return line.unit.symbol
        return line.item.base_unit.symbol

    def get_planned_quantity_total(self, obj):
        return self._format_quantity(
            sum((line.planned_quantity for line in self._order_lines(obj)), Decimal("0.000"))
        )

    def get_produced_quantity_total(self, obj):
        return self._format_quantity(
            sum((line.produced_quantity for line in self._order_lines(obj)), Decimal("0.000"))
        )

    def get_shipped_quantity_total(self, obj):
        return self._format_quantity(
            sum((line.shipped_quantity for line in self._order_lines(obj)), Decimal("0.000"))
        )

    def get_availability_status(self, obj):
        return self._availability_status(obj)

    def _calculate_availability_status(self, obj):
        return availability_status_from_report(analyze_order_availability(order=obj))

    def get_tasks_status(self, obj):
        return production_tasks_status(obj.tasks.all())

    def get_has_shortage(self, obj):
        return self._availability_status(obj) == "shortage"

    def get_lines_done_count(self, obj):
        return self._line_readiness(obj)["lines_done_count"]

    def get_lines_total_count(self, obj):
        return self._line_readiness(obj)["lines_total_count"]

    def get_lines_readiness_status(self, obj):
        return self._line_readiness(obj)["lines_readiness_status"]

    def get_has_unready_lines(self, obj):
        ready_statuses = {
            ProductionOrderLine.Status.DONE,
            ProductionOrderLine.Status.PARTIALLY_SHIPPED,
            ProductionOrderLine.Status.SHIPPED,
        }
        return any(line.status not in ready_statuses for line in self._order_lines(obj))

    def get_wip_balances(self, obj):
        return format_microelectronics_balances(obj)

    def get_wip_assignments(self, obj):
        return format_microelectronics_assignments(obj)

    def get_has_open_material_reservations(self, obj):
        return open_material_reservations_count(obj) > 0

    def get_open_material_reservations_count(self, obj):
        return open_material_reservations_count(obj)

    def _order_lines(self, obj):
        if not hasattr(obj, "_serializer_order_lines"):
            obj._serializer_order_lines = list(obj.lines.all())
        return obj._serializer_order_lines

    def _availability_status(self, obj):
        if not hasattr(obj, "_serializer_availability_status"):
            obj._serializer_availability_status = self._calculate_availability_status(obj)
        return obj._serializer_availability_status

    def _line_readiness(self, obj):
        if not hasattr(obj, "_line_readiness_summary"):
            obj._line_readiness_summary = calculate_lines_readiness(order=obj)
        return obj._line_readiness_summary

    def _format_quantity(self, value):
        return format_quantity(value)


class ProductionOrderListSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True)
    author_full_name = serializers.CharField(source="author.full_name", read_only=True)
    source_order_number = serializers.CharField(source="source_order.number", read_only=True)
    source_order_line_no = serializers.IntegerField(source="source_order_line.line_no", read_only=True)
    source_component_name = serializers.CharField(source="source_component.name", read_only=True)
    source_component_sku = serializers.CharField(source="source_component.sku", read_only=True)
    lines_count = serializers.SerializerMethodField()
    primary_item_name = serializers.SerializerMethodField()
    primary_unit_symbol = serializers.SerializerMethodField()
    planned_quantity_total = serializers.SerializerMethodField()
    produced_quantity_total = serializers.SerializerMethodField()
    shipped_quantity_total = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    tasks_status = serializers.SerializerMethodField()
    has_shortage = serializers.SerializerMethodField()
    lines_done_count = serializers.SerializerMethodField()
    lines_total_count = serializers.SerializerMethodField()
    lines_readiness_status = serializers.SerializerMethodField()
    has_unready_lines = serializers.SerializerMethodField()
    wip_balances = serializers.SerializerMethodField()
    wip_assignments = serializers.SerializerMethodField()
    has_open_material_reservations = serializers.SerializerMethodField()
    open_material_reservations_count = serializers.SerializerMethodField()

    class Meta:
        model = ProductionOrder
        fields = [
            "id",
            "number",
            "customer_order_number",
            "customer_name",
            "company",
            "delivery",
            "responsible",
            "packaging",
            "status",
            "production_type",
            "production_area",
            "pcb_revision",
            "firmware_version",
            "defect_notes",
            "microelectronics_tags",
            "planned_start_at",
            "planned_finish_at",
            "actual_start_at",
            "actual_finish_at",
            "actual_shipped_at",
            "places_count",
            "author",
            "author_username",
            "author_full_name",
            "source_order",
            "source_order_number",
            "source_order_line",
            "source_order_line_no",
            "source_component",
            "source_component_name",
            "source_component_sku",
            "source_shortage_quantity",
            "availability_checked_at",
            "cancellation_reason",
            "notes",
            "lines_count",
            "primary_item_name",
            "primary_unit_symbol",
            "planned_quantity_total",
            "produced_quantity_total",
            "shipped_quantity_total",
            "availability_status",
            "tasks_status",
            "has_shortage",
            "lines_done_count",
            "lines_total_count",
            "lines_readiness_status",
            "has_unready_lines",
            "has_open_material_reservations",
            "open_material_reservations_count",
            "wip_balances",
            "wip_assignments",
            "created_at",
            "updated_at",
        ]

    def get_lines_count(self, obj):
        return len(self._order_lines(obj))

    def get_primary_item_name(self, obj):
        lines = self._order_lines(obj)
        return lines[0].item.name if lines else ""

    def get_primary_unit_symbol(self, obj):
        lines = self._order_lines(obj)
        if not lines:
            return ""
        line = lines[0]
        if line.unit_id:
            return line.unit.symbol
        return line.item.base_unit.symbol

    def get_planned_quantity_total(self, obj):
        return self._format_quantity(
            sum((line.planned_quantity for line in self._order_lines(obj)), Decimal("0.000"))
        )

    def get_produced_quantity_total(self, obj):
        return self._format_quantity(
            sum((line.produced_quantity for line in self._order_lines(obj)), Decimal("0.000"))
        )

    def get_shipped_quantity_total(self, obj):
        return self._format_quantity(
            sum((line.shipped_quantity for line in self._order_lines(obj)), Decimal("0.000"))
        )

    def get_availability_status(self, obj):
        if not self._order_lines(obj):
            return ProductionOrder.AvailabilityStatus.NO_LINES
        return obj.availability_status

    def get_tasks_status(self, obj):
        return production_tasks_status(obj.tasks.all())

    def get_has_shortage(self, obj):
        return obj.availability_status == ProductionOrder.AvailabilityStatus.SHORTAGE

    def get_lines_done_count(self, obj):
        return self._line_readiness(obj)["lines_done_count"]

    def get_lines_total_count(self, obj):
        return self._line_readiness(obj)["lines_total_count"]

    def get_lines_readiness_status(self, obj):
        return self._line_readiness(obj)["lines_readiness_status"]

    def get_has_unready_lines(self, obj):
        ready_statuses = {
            ProductionOrderLine.Status.DONE,
            ProductionOrderLine.Status.PARTIALLY_SHIPPED,
            ProductionOrderLine.Status.SHIPPED,
        }
        return any(line.status not in ready_statuses for line in self._order_lines(obj))

    def get_wip_balances(self, obj):
        return format_microelectronics_balances(obj)

    def get_wip_assignments(self, obj):
        return format_microelectronics_assignments(obj)

    def get_has_open_material_reservations(self, obj):
        return open_material_reservations_count(obj) > 0

    def get_open_material_reservations_count(self, obj):
        return open_material_reservations_count(obj)

    def _order_lines(self, obj):
        if not hasattr(obj, "_serializer_order_lines"):
            obj._serializer_order_lines = list(obj.lines.all())
        return obj._serializer_order_lines

    def _line_readiness(self, obj):
        if not hasattr(obj, "_line_readiness_summary"):
            obj._line_readiness_summary = calculate_lines_readiness(order=obj)
        return obj._line_readiness_summary

    def _format_quantity(self, value):
        return format_quantity(value)


class MicroelectronicsStartSerializer(serializers.Serializer):
    target_stage = serializers.ChoiceField(choices=MICROELECTRONICS_START_STAGE_CHOICES)
    comment = serializers.CharField(required=False, allow_blank=True)
    assignees = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=User.objects.filter(roles__role=User.ROLE_EMPLOYEE, is_active=True).distinct(),
        required=False,
    )


class MicroelectronicsTransferSerializer(serializers.Serializer):
    source_stage = serializers.ChoiceField(choices=MICROELECTRONICS_ACTIVE_STAGE_CHOICES)
    target_stage = serializers.ChoiceField(choices=MICROELECTRONICS_ACTIVE_STAGE_CHOICES)
    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )
    comment = serializers.CharField(required=False, allow_blank=True)
    assignees = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=User.objects.filter(roles__role=User.ROLE_EMPLOYEE, is_active=True).distinct(),
        required=False,
    )


class MicroelectronicsReceiptSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )
    comment = serializers.CharField(required=False, allow_blank=True)


class MicroelectronicsScrapSerializer(serializers.Serializer):
    source_stage = serializers.ChoiceField(choices=MICROELECTRONICS_ACTIVE_STAGE_CHOICES)
    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )
    reason = serializers.CharField(allow_blank=False, trim_whitespace=True)


class MicroelectronicsWipMovementSerializer(serializers.ModelSerializer):
    order_line_no = serializers.IntegerField(source="order_line.line_no", read_only=True)
    item_name = serializers.CharField(source="order_line.item.name", read_only=True)
    actor_username = serializers.CharField(source="actor.username", read_only=True)
    actor_full_name = serializers.CharField(source="actor.full_name", read_only=True)
    assignees = serializers.SerializerMethodField()

    class Meta:
        model = MicroelectronicsWipMovement
        fields = [
            "id",
            "order",
            "order_line",
            "order_line_no",
            "item_name",
            "source_stage",
            "target_stage",
            "quantity",
            "actor",
            "actor_username",
            "actor_full_name",
            "assignees",
            "comment",
            "defect_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_assignees(self, obj):
        assignments = getattr(obj, "_prefetched_objects_cache", {}).get("stage_assignments")
        if assignments is None:
            assignments = obj.stage_assignments.prefetch_related("assignees").all()
        assignees = []
        seen = set()
        for assignment in assignments:
            for assignee in assignment.assignees.all():
                if assignee.id in seen:
                    continue
                seen.add(assignee.id)
                assignees.append(
                    {
                        "id": assignee.id,
                        "username": assignee.username,
                        "full_name": assignee.full_name,
                    }
                )
        return assignees


class ProductionOrderLineCreateSerializer(serializers.ModelSerializer):
    specification = serializers.PrimaryKeyRelatedField(
        queryset=Specification.objects.all(),
        allow_null=True,
        required=False,
    )
    planned_quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )

    class Meta:
        model = ProductionOrderLine
        fields = [
            "line_no",
            "item",
            "specification",
            "warehouse",
            "planned_quantity",
            "sale_price",
            "unit",
            "status",
            "notes",
        ]

    def validate(self, attrs):
        item = attrs["item"]
        specification = attrs.get("specification")
        if item.item_type == Item.ItemType.MATERIAL:
            attrs["specification"] = None
            return attrs
        if specification is None:
            raise serializers.ValidationError(
                {
                    "specification": (
                        "Specification is required for product and semi-finished lines."
                    )
                }
            )
        if specification.product_id != item.id:
            raise serializers.ValidationError(
                {"specification": "Specification product must match the line item."}
            )
        return attrs


class ProductionOrderCreateWithLinesSerializer(serializers.ModelSerializer):
    lines = ProductionOrderLineCreateSerializer(many=True)

    class Meta:
        model = ProductionOrder
        fields = [
            "number",
            "customer_order_number",
            "customer_name",
            "company",
            "delivery",
            "responsible",
            "packaging",
            "status",
            "production_type",
            "production_area",
            "pcb_revision",
            "firmware_version",
            "defect_notes",
            "microelectronics_tags",
            "planned_start_at",
            "planned_finish_at",
            "notes",
            "lines",
        ]
        extra_kwargs = {
            "number": {"required": False, "allow_blank": True},
        }

    def validate(self, attrs):
        validate_microelectronics_area_lock(attrs, self.instance)
        assign_microelectronics_number(attrs, self.instance)
        return coerce_microelectronics_production_type(attrs, self.instance)

    def validate_lines(self, value):
        if not value:
            raise serializers.ValidationError("At least one production line is required.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        lines_data = validated_data.pop("lines")
        microelectronics_tags = validated_data.pop("microelectronics_tags", [])
        order = ProductionOrder.objects.create(**validated_data)
        order.microelectronics_tags.set(microelectronics_tags)
        for line_data in lines_data:
            ProductionOrderLine.objects.create(order=order, **line_data)
        return order

    @transaction.atomic
    def update(self, instance, validated_data):
        lines_data = validated_data.pop("lines")
        microelectronics_tags = validated_data.pop("microelectronics_tags", None)
        existing_lines = {
            line.line_no: line
            for line in instance.lines.select_for_update()
        }
        previous_signature = self._availability_signature(existing_lines.values())
        next_signature = self._availability_signature_from_data(lines_data)
        if (
            instance.production_area == ProductionOrder.ProductionArea.MICROELECTRONICS
            and instance.microelectronics_wip_movements.exists()
            and self._line_mutation_signature(existing_lines.values())
            != self._line_mutation_signature_from_data(lines_data)
        ):
            raise serializers.ValidationError(
                {
                    "lines": (
                        "Production lines cannot be changed after microelectronics WIP "
                        "movements have been recorded."
                    )
                }
            )
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if microelectronics_tags is not None:
            instance.microelectronics_tags.set(microelectronics_tags)
        seen_line_numbers = set()
        for line_data in lines_data:
            line_no = line_data["line_no"]
            seen_line_numbers.add(line_no)
            line = existing_lines.get(line_no)
            if line is None:
                ProductionOrderLine.objects.create(order=instance, **line_data)
                continue
            for field, value in line_data.items():
                setattr(line, field, value)
            line.save()
        for line_no, line in existing_lines.items():
            if line_no not in seen_line_numbers:
                line.delete()
        instance._production_lines_changed = previous_signature != next_signature
        return instance

    def _availability_signature(self, lines):
        return tuple(
            sorted(
                (
                    line.line_no,
                    line.item_id,
                    line.specification_id,
                    line.warehouse_id,
                    line.planned_quantity,
                    line.unit_id,
                )
                for line in lines
            )
        )

    def _availability_signature_from_data(self, lines_data):
        return tuple(
            sorted(
                (
                    line_data["line_no"],
                    line_data["item"].id,
                    line_data.get("specification").id if line_data.get("specification") else None,
                    line_data["warehouse"].id,
                    line_data["planned_quantity"],
                    line_data.get("unit").id if line_data.get("unit") else None,
                )
                for line_data in lines_data
            )
        )

    def _line_mutation_signature(self, lines):
        return tuple(
            sorted(
                (
                    line.line_no,
                    line.item_id,
                    line.specification_id,
                    line.warehouse_id,
                    line.planned_quantity,
                    line.unit_id,
                    line.status,
                    line.notes,
                )
                for line in lines
            )
        )

    def _line_mutation_signature_from_data(self, lines_data):
        return tuple(
            sorted(
                (
                    line_data["line_no"],
                    line_data["item"].id,
                    line_data.get("specification").id if line_data.get("specification") else None,
                    line_data["warehouse"].id,
                    line_data["planned_quantity"],
                    line_data.get("unit").id if line_data.get("unit") else None,
                    line_data["status"],
                    line_data.get("notes", ""),
                )
                for line_data in lines_data
            )
        )


class MaterialIssueRowSerializer(serializers.Serializer):
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.all())
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    unit_cost = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.000"),
        required=False,
        default=Decimal("0.000"),
    )
    reserved_quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.000"),
        required=False,
        default=Decimal("0.000"),
    )


class MaterialIssueSerializer(serializers.Serializer):
    rows = MaterialIssueRowSerializer(many=True)


class FinishedGoodsReceiptSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=Decimal("0.001"))
    unit_cost = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.000"),
        required=False,
        default=Decimal("0.000"),
    )


class SubProductionCreateSerializer(serializers.Serializer):
    source_order_line = serializers.PrimaryKeyRelatedField(
        queryset=ProductionOrderLine.objects.select_related("order").all(),
    )
    component = serializers.PrimaryKeyRelatedField(queryset=Item.objects.all())
    specification = serializers.PrimaryKeyRelatedField(queryset=Specification.objects.all())
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.all())
    shortage_quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )
    planned_quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
    )
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        source_order = self.context["source_order"]
        source_order_line = attrs["source_order_line"]
        component = attrs["component"]
        specification = attrs["specification"]
        if source_order_line.order_id != source_order.id:
            raise serializers.ValidationError(
                {"source_order_line": "Source line must belong to the source order."}
            )
        if component.item_type == Item.ItemType.MATERIAL:
            raise serializers.ValidationError(
                {"component": "Only manufacturable items can start stock production."}
            )
        if specification.product_id != component.id:
            raise serializers.ValidationError(
                {"specification": "Specification product must match the component."}
            )
        requirement = self._find_current_shortage_requirement(
            source_order=source_order,
            source_order_line=source_order_line,
            component=component,
        )
        if requirement is None:
            raise serializers.ValidationError(
                {"component": "Component must appear in the source line BOM."}
            )
        production_shortage = requirement["production_shortage_quantity"]
        if production_shortage <= Decimal("0.000"):
            raise serializers.ValidationError(
                {"component": "Component has no remaining physical shortage for this source line."}
            )
        if attrs["shortage_quantity"] > production_shortage:
            raise serializers.ValidationError(
                {
                    "shortage_quantity": (
                        "Shortage quantity cannot exceed current physical shortage."
                    )
                }
            )
        return attrs

    def _find_current_shortage_requirement(
        self,
        *,
        source_order,
        source_order_line,
        component,
    ):
        report = analyze_order_availability(order=source_order)
        for line in report["lines"]:
            if line["line_id"] != source_order_line.id:
                continue
            for requirement in line["required"]:
                if requirement["item_id"] == component.id:
                    return requirement
        return None


class ProductionOrderLineStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ProductionOrderLine.Status.choices)


class ProductionOrderLineReadySerializer(serializers.Serializer):
    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
        required=False,
        allow_null=True,
    )
    places_count = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class ProductionShipmentLineSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name", read_only=True)
    item_sku = serializers.CharField(source="item.sku", read_only=True)
    warehouse_code = serializers.CharField(source="warehouse.code", read_only=True)
    order_line_no = serializers.IntegerField(source="order_line.line_no", read_only=True)

    class Meta:
        model = ProductionShipmentLine
        fields = [
            "id",
            "order_line",
            "order_line_no",
            "item",
            "item_sku",
            "item_name",
            "warehouse",
            "warehouse_code",
            "quantity",
        ]


class ProductionShipmentSerializer(serializers.ModelSerializer):
    lines = ProductionShipmentLineSerializer(many=True, read_only=True)

    class Meta:
        model = ProductionShipment
        fields = [
            "id",
            "number",
            "order",
            "status",
            "shipped_at",
            "notes",
            "lines",
            "created_at",
            "updated_at",
        ]


class ProductionOrderLineShipmentSerializer(serializers.Serializer):
    quantity = serializers.DecimalField(
        max_digits=14,
        decimal_places=3,
        min_value=Decimal("0.001"),
        required=False,
        allow_null=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True)


class ProductionOrderReadySerializer(serializers.Serializer):
    places_count = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class ProductionOrderStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ProductionOrder.Status.choices)
    places_count = serializers.IntegerField(min_value=1, required=False, allow_null=True)
