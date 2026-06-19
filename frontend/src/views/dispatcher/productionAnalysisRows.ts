import type { AvailabilityReport, AvailabilityRequirement } from "@/api/production"

export type AnalysisRequirementRow = AvailabilityRequirement & {
  line_id: number
  line_ids: number[]
  line_no: string
}

type OrderLineRef = {
  id: number
  line_no: number
}

function quantitySum(...values: string[]) {
  return values
    .reduce((total, value) => total + Number(value || "0"), 0)
    .toFixed(3)
}

function groupKey(requirement: AvailabilityRequirement) {
  return [
    requirement.item_id,
    requirement.supply_warehouse_id,
    requirement.active_specification_id ?? "none",
  ].join(":")
}

export function groupAnalysisRequirementRows(
  analysis: AvailabilityReport | null,
  orderLines: OrderLineRef[],
): AnalysisRequirementRow[] {
  const rows = new Map<string, AnalysisRequirementRow>()

  for (const line of analysis?.lines ?? []) {
    const orderLine = orderLines.find((row) => row.id === line.line_id)
    const lineNo = String(orderLine?.line_no ?? line.line_id)

    for (const requirement of line.required) {
      const key = groupKey(requirement)
      const existing = rows.get(key)

      if (!existing) {
        rows.set(key, {
          ...requirement,
          line_id: line.line_id,
          line_ids: [line.line_id],
          line_no: lineNo,
        })
        continue
      }

      existing.line_ids.push(line.line_id)
      existing.line_no = `${existing.line_no}/${lineNo}`
      existing.needed_quantity = quantitySum(existing.needed_quantity, requirement.needed_quantity)
      existing.reserved_for_order_quantity = quantitySum(
        existing.reserved_for_order_quantity,
        requirement.reserved_for_order_quantity,
      )
      existing.remaining_shortage_quantity = quantitySum(
        existing.remaining_shortage_quantity,
        requirement.remaining_shortage_quantity,
      )
      existing.shortage_quantity = quantitySum(existing.shortage_quantity, requirement.shortage_quantity)
      existing.production_shortage_quantity = quantitySum(
        existing.production_shortage_quantity,
        requirement.production_shortage_quantity,
      )
      existing.suggested_production_quantity = quantitySum(
        existing.suggested_production_quantity,
        requirement.suggested_production_quantity,
      )
    }
  }

  return [...rows.values()]
}
