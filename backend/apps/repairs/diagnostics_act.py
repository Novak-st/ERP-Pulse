from io import BytesIO
from copy import deepcopy
from pathlib import Path
from re import sub

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.repairs.models import RepairUnit


DOCX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEMPLATE_PATH = (
    Path(settings.BASE_DIR)
    / "apps"
    / "repairs"
    / "templates"
    / "repairs"
    / "diagnostics_act_template.docx"
)


def repair_request_act_number(repair_request):
    return repair_request.display_number or repair_request.number or f"RR-{repair_request.pk:06d}"


def diagnostics_act_filename(repair_request):
    visible_number = repair_request_act_number(repair_request)
    safe_number = sub(r"[^A-Za-z0-9А-Яа-я._-]+", "-", visible_number).strip("-")
    return f"diagnostics-act-{safe_number or repair_request.pk}.docx"


def _complete_units(repair_request):
    units = (
        RepairUnit.objects.select_related("repair_line", "repair_line__item")
        .filter(repair_line__repair_request=repair_request)
        .exclude(status=RepairUnit.Status.CANCELLED)
        .order_by("unit_no", "id")
    )
    return list(units)


def _assert_units_ready(units):
    if not units:
        raise ValidationError({"units": "Repair request has no units for diagnostics act."})

    incomplete_numbers = [unit.number for unit in units if not unit.is_diagnostics_complete]
    if incomplete_numbers:
        raise ValidationError(
            {"units": "Complete diagnostics for all active units before generating the act."}
        )


def _set_cell_text(cell, value):
    text = str(value or "")
    if not cell.paragraphs:
        cell.text = text
        return
    paragraph = cell.paragraphs[0]
    if not paragraph.runs:
        paragraph.add_run(text)
        return
    first_run = paragraph.runs[0]
    for run in paragraph.runs[1:]:
        run._element.getparent().remove(run._element)
    first_run.text = text
    for extra_paragraph in list(cell.paragraphs[1:]):
        extra_paragraph._element.getparent().remove(extra_paragraph._element)


def _remove_row(table, row):
    table._tbl.remove(row._tr)


def _copy_row_after(table, template_row):
    new_tr = deepcopy(template_row._tr)
    table._tbl.append(new_tr)
    return table.rows[-1]


def _reset_table_rows(table, data_row_count, *, keep_header):
    first_data_index = 1 if keep_header else 0
    template_row = table.rows[first_data_index] if len(table.rows) > first_data_index else table.rows[-1]
    for row in list(table.rows[first_data_index:]):
        _remove_row(table, row)
    while len(table.rows) < first_data_index + data_row_count:
        _copy_row_after(table, template_row)


def _format_date(value):
    if not value:
        return ""
    return timezone.localtime(value).strftime("%d.%m.%Y")


def _build_template_document(repair_request, units):
    from docx import Document

    document = Document(TEMPLATE_PATH)
    visible_number = repair_request_act_number(repair_request)
    generation_date = timezone.localdate().strftime("%d.%m.%Y")

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text.startswith("№ ") and " ОТ " in text:
            paragraph.text = f"№ {visible_number} ОТ {generation_date}"
            break

    if len(document.tables) < 3:
        raise ValidationError({"template": "Diagnostics act template must contain three tables."})

    info_table = document.tables[0]
    _set_cell_text(info_table.cell(0, 1), visible_number)
    _set_cell_text(info_table.cell(1, 1), _format_date(repair_request.received_at))
    _set_cell_text(info_table.cell(2, 1), repair_request.client_name)
    _set_cell_text(info_table.cell(3, 1), repair_request.client_contact)
    accepted_by = ""
    if repair_request.accepted_by_id:
        accepted_by = repair_request.accepted_by.full_name or repair_request.accepted_by.username
    _set_cell_text(info_table.cell(4, 1), accepted_by)

    equipment_table = document.tables[1]
    _reset_table_rows(equipment_table, len(units), keep_header=False)
    for row, unit in zip(equipment_table.rows, units):
        _set_cell_text(row.cells[0], unit.number)
        _set_cell_text(row.cells[1], unit.repair_line.equipment_label)

    warranty_labels = {
        RepairUnit.WarrantyStatus.WARRANTY: "Гарантийный",
        RepairUnit.WarrantyStatus.NON_WARRANTY: "Не гарантийный",
        RepairUnit.WarrantyStatus.UNKNOWN: "Не выбран",
    }

    defects_table = document.tables[2]
    _reset_table_rows(defects_table, len(units), keep_header=True)
    for row, unit in zip(defects_table.rows[1:], units):
        _set_cell_text(row.cells[0], unit.number)
        _set_cell_text(row.cells[1], unit.defect_description)
        _set_cell_text(row.cells[2], unit.failure_reason)
        _set_cell_text(row.cells[3], unit.repair_recommendation)
        _set_cell_text(row.cells[4], warranty_labels[unit.warranty_status])
        _set_cell_text(row.cells[5], "")

    return document


def build_diagnostics_act_docx(repair_request):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    units = _complete_units(repair_request)
    _assert_units_ready(units)

    if TEMPLATE_PATH.exists():
        document = _build_template_document(repair_request, units)
        buffer = BytesIO()
        document.save(buffer)
        return buffer.getvalue()

    document = Document()
    title = document.add_heading("Акт диагностики", level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    document.add_paragraph(f"Заявка: {repair_request_act_number(repair_request)}")
    document.add_paragraph(f"Дата формирования: {timezone.localtime().strftime('%d.%m.%Y %H:%M')}")
    document.add_paragraph(f"Клиент: {repair_request.client_name}")
    if repair_request.client_contact:
        document.add_paragraph(f"Контакт: {repair_request.client_contact}")
    if repair_request.accepted_by_id:
        accepted_by = repair_request.accepted_by.full_name or repair_request.accepted_by.username
        document.add_paragraph(f"Принял: {accepted_by}")

    document.add_paragraph("")
    table = document.add_table(rows=1, cols=7)
    table.style = "Table Grid"
    headers = [
        "№",
        "Изделие",
        "Дефект",
        "Причина",
        "Рекомендация",
        "Случай",
        "Решение клиента",
    ]
    for cell, header in zip(table.rows[0].cells, headers):
        cell.text = header

    warranty_labels = {
        RepairUnit.WarrantyStatus.WARRANTY: "Гарантийный",
        RepairUnit.WarrantyStatus.NON_WARRANTY: "Не гарантийный",
        RepairUnit.WarrantyStatus.UNKNOWN: "Не выбран",
    }
    decision_labels = {
        RepairUnit.CustomerDecision.REPAIR: "Ремонтировать",
        RepairUnit.CustomerDecision.RETURN_UNREPAIRED: "Вернуть без ремонта",
        RepairUnit.CustomerDecision.UNKNOWN: "Нет решения",
    }
    for unit in units:
        row = table.add_row().cells
        row[0].text = unit.number
        row[1].text = unit.repair_line.equipment_label
        row[2].text = unit.defect_description
        row[3].text = unit.failure_reason
        row[4].text = unit.repair_recommendation
        row[5].text = warranty_labels[unit.warranty_status]
        row[6].text = decision_labels[unit.customer_decision]

    document.add_paragraph("")
    document.add_paragraph("Представитель сервиса: ____________________")
    document.add_paragraph("Клиент: ____________________")

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
