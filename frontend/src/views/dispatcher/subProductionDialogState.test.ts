import { describe, expect, it } from "vitest"

import {
  buildSubProductionPayload,
  suggestedSubProductionQuantity,
  type SubProductionRequirementRow,
} from "./subProductionDialogState"

function makeRequirementRow(
  overrides: Partial<SubProductionRequirementRow> = {},
): SubProductionRequirementRow {
  return {
    line_id: 25,
    line_no: 3,
    item_id: 410,
    item_sku: "COMP-410",
    item_name: "Component 410",
    item_type: "product",
    supply_warehouse_id: 7,
    supply_warehouse_code: "MAIN",
    supply_balance_id: 12,
    is_manufacturable: true,
    active_specification_id: 99,
    needed_quantity: "12.000",
    on_hand_quantity: "2.000",
    available_quantity: "2.000",
    reserved_for_order_quantity: "1.000",
    production_shortage_quantity: "8.000",
    remaining_shortage_quantity: "9.000",
    shortage_quantity: "10.000",
    suggested_production_quantity: "15.000",
    supply_status: "needs_supply",
    ...overrides,
  }
}

describe("subProductionDialogState", () => {
  it("seeds sub-production quantity from the suggested production quantity", () => {
    const row = makeRequirementRow({
      remaining_shortage_quantity: "9.000",
      suggested_production_quantity: "15.000",
    })

    expect(suggestedSubProductionQuantity(row)).toBe("15.000")
  })

  it("falls back to remaining shortage when no suggested production quantity exists", () => {
    const row = makeRequirementRow({
      remaining_shortage_quantity: "9.000",
      suggested_production_quantity: "",
    })

    expect(suggestedSubProductionQuantity(row)).toBe("9.000")
  })

  it("builds the createSubProduction payload from the selected requirement row and notes", () => {
    const row = makeRequirementRow()
    const notes = "current production notes"

    expect(buildSubProductionPayload(row, suggestedSubProductionQuantity(row), notes)).toEqual({
      source_order_line: row.line_id,
      component: row.item_id,
      specification: row.active_specification_id,
      warehouse: row.supply_warehouse_id,
      shortage_quantity: row.production_shortage_quantity,
      planned_quantity: row.suggested_production_quantity,
      notes,
    })
  })

  it("falls back to remaining shortage for older requirement rows without production shortage", () => {
    const row = makeRequirementRow({ production_shortage_quantity: undefined })

    expect(buildSubProductionPayload(row, suggestedSubProductionQuantity(row), "notes")?.shortage_quantity).toBe(
      row.remaining_shortage_quantity,
    )
  })

  it("does not build a payload without an active specification", () => {
    expect(
      buildSubProductionPayload(makeRequirementRow({ active_specification_id: null }), "9.000", "notes"),
    ).toBeNull()
  })
})
