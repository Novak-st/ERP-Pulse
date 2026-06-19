import type { AvailabilityRequirement, SubProductionPayload } from "@/api/production"

export type SubProductionRequirementRow = AvailabilityRequirement & {
  line_id: number
  line_no: number | string
}

export function suggestedSubProductionQuantity(
  row: Pick<SubProductionRequirementRow, "suggested_production_quantity" | "remaining_shortage_quantity">,
) {
  return row.suggested_production_quantity || row.remaining_shortage_quantity
}

export function physicalProductionShortage(
  row: Pick<SubProductionRequirementRow, "production_shortage_quantity" | "remaining_shortage_quantity">,
) {
  return row.production_shortage_quantity || row.remaining_shortage_quantity
}

export function buildSubProductionPayload(
  row: SubProductionRequirementRow,
  plannedQuantity: string,
  notes: string,
): SubProductionPayload | null {
  if (!row.active_specification_id) return null

  return {
    source_order_line: row.line_id,
    component: row.item_id,
    specification: row.active_specification_id,
    warehouse: row.supply_warehouse_id,
    shortage_quantity: physicalProductionShortage(row),
    planned_quantity: plannedQuantity,
    notes,
  }
}
