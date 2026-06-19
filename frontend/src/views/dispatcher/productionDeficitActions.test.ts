import { describe, expect, it } from "vitest"

import {
  canAdjustStock,
  canCreateProduction,
  canReceiveStock,
  componentTypeLabel,
  quantityAfterRequirement,
  shouldCreateSpecification,
  suggestedProductionQuantityLabel,
  type DeficitRequirement,
} from "./productionDeficitActions"

function row(overrides: Partial<DeficitRequirement>): DeficitRequirement {
  return {
    active_specification_id: null,
    is_manufacturable: false,
    item_type: "material",
    available_quantity: "0.000",
    needed_quantity: "5.000",
    production_shortage_quantity: "5.000",
    remaining_shortage_quantity: "5.000",
    reserved_for_order_quantity: "0.000",
    shortage_quantity: "5.000",
    supply_balance_id: null,
    ...overrides,
  }
}

describe("production deficit actions", () => {
  it("uses stock actions for material deficits", () => {
    expect(canReceiveStock(row({ item_type: "material" }))).toBe(true)
    expect(canAdjustStock(row({ item_type: "material", supply_balance_id: 12 }))).toBe(true)
    expect(canCreateProduction(row({ item_type: "material" }))).toBe(false)
  })

  it("uses production actions for manufacturable component deficits", () => {
    const product = row({
      active_specification_id: 7,
      is_manufacturable: true,
      item_type: "product",
    })

    expect(canCreateProduction(product)).toBe(true)
    expect(shouldCreateSpecification(product)).toBe(false)
  })

  it("routes manufacturable components without active BOM to specification creation", () => {
    expect(shouldCreateSpecification(row({
      active_specification_id: null,
      is_manufacturable: true,
      item_type: "semi_finished",
    }))).toBe(true)
  })

  it("keeps production action for manufacturable physical shortage after soft reserve", () => {
    const reserved = row({
      active_specification_id: 7,
      is_manufacturable: true,
      item_type: "semi_finished",
      remaining_shortage_quantity: "0.000",
      production_shortage_quantity: "6.000",
      shortage_quantity: "6.000",
    })

    expect(canCreateProduction(reserved)).toBe(true)
    expect(shouldCreateSpecification({ ...reserved, active_specification_id: null })).toBe(true)
  })

  it("still hides stock actions when material reserve covers the requirement", () => {
    const reserved = row({
      item_type: "material",
      remaining_shortage_quantity: "0.000",
      production_shortage_quantity: "0.000",
      shortage_quantity: "6.000",
    })

    expect(canReceiveStock(reserved)).toBe(false)
    expect(canAdjustStock({ ...reserved, supply_balance_id: 12 })).toBe(false)
    expect(canCreateProduction({ ...reserved, is_manufacturable: false, active_specification_id: null })).toBe(false)
    expect(shouldCreateSpecification({ ...reserved, is_manufacturable: false })).toBe(false)
  })

  it("labels component types for the analysis table", () => {
    expect(componentTypeLabel("material")).toBe("Материал")
    expect(componentTypeLabel("semi_finished")).toBe("Полуфабрикат")
    expect(componentTypeLabel("product")).toBe("Продукт")
  })
  it("shows the stock quantity left after the component requirement", () => {
    expect(quantityAfterRequirement(row({
      available_quantity: "181.990",
      needed_quantity: "100.000",
    }))).toBe(81.99)
    expect(quantityAfterRequirement(row({
      available_quantity: "386.000",
      needed_quantity: "1000.000",
    }))).toBe(-614)
    expect(quantityAfterRequirement(row({
      available_quantity: "1414.000",
      needed_quantity: "245.000",
      reserved_for_order_quantity: "245.000",
    }))).toBe(1414)
    expect(quantityAfterRequirement(row({
      available_quantity: "-143.000",
      on_hand_quantity: "22.000",
      needed_quantity: "15.000",
      reserved_for_order_quantity: "15.000",
    }))).toBe(7)
  })

  it("formats suggested production quantity from the backend", () => {
    expect(suggestedProductionQuantityLabel("12.000")).toBe("12")
    expect(suggestedProductionQuantityLabel("4.800")).toBe("4,8")
    expect(suggestedProductionQuantityLabel("0.000")).toBe("0")
  })
})
