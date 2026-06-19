import { describe, expect, it } from "vitest"

import type { Specification } from "@/api/bom"
import type { Item } from "@/api/catalog"
import type { ProductionOrderLinePayload } from "@/api/production"
import {
  applyProductionLineDefaults,
  canAddProductionLine,
  profitabilityPercent,
  specificationUnitCost,
  mergeUniqueById,
  nextProductionLineNo,
  normalizeOptionalId,
} from "./productionOrderFormState"

const unit = 7
const product: Item = {
  id: 1,
  sku: "FG-1",
  name: "Product",
  item_type: "product",
  produced_in_microelectronics: false,
  purchase_price: "0.00",
  minimum_stock_quantity: "0.000",
  minimum_production_quantity: "0.000",
  notes: "",
  category: 1,
  category_name: "Products",
  base_unit: unit,
  base_unit_symbol: "шт",
}
const material: Item = {
  id: 2,
  sku: "MAT-1",
  name: "Material",
  item_type: "material",
  produced_in_microelectronics: false,
  purchase_price: "12.000",
  minimum_stock_quantity: "0.000",
  minimum_production_quantity: "0.000",
  notes: "",
  category: 1,
  category_name: "Materials",
  base_unit: unit,
  base_unit_symbol: "С€С‚",
}
const specification: Specification = {
  id: 3,
  code: "BOM-FG-1",
  product: product.id,
  product_sku: product.sku,
  product_name: product.name,
  version: "v1",
  is_active: true,
  has_materials: false,
  effective_from: null,
  effective_to: null,
  lines: [],
}

function linePayload(): ProductionOrderLinePayload {
  return {
    order: 0,
    line_no: 10,
    item: 0,
    specification: null,
    warehouse: 0,
    planned_quantity: "1.000",
    sale_price: "0.000",
    unit: null,
    status: "new",
    notes: "",
  }
}

describe("production order form state", () => {
  it("calculates the next production line number", () => {
    expect(nextProductionLineNo([])).toBe(10)
    expect(nextProductionLineNo([{ line_no: 10 }, { line_no: 30 }])).toBe(40)
  })

  it("applies product, unit, and active specification defaults", () => {
    const payload = linePayload()

    applyProductionLineDefaults(payload, product, [specification])

    expect(payload.item).toBe(product.id)
    expect(payload.unit).toBe(unit)
    expect(payload.specification).toBe(specification.id)
  })

  it("clears specification defaults for material lines", () => {
    const payload = linePayload()
    payload.specification = specification.id

    applyProductionLineDefaults(payload, material, [specification])

    expect(payload.item).toBe(material.id)
    expect(payload.unit).toBe(unit)
    expect(payload.specification).toBe(null)
  })

  it("allows adding material lines without specification", () => {
    expect(
      canAddProductionLine(
        { item: 2, specification: null, warehouse: 1, planned_quantity: "1.000" },
        material,
      ),
    ).toBe(true)
    expect(
      canAddProductionLine(
        { item: 1, specification: null, warehouse: 1, planned_quantity: "1.000" },
        product,
      ),
    ).toBe(false)
  })

  it("normalizes cleared autocomplete values to an empty form id", () => {
    expect(normalizeOptionalId(null)).toBe(0)
    expect(normalizeOptionalId(undefined)).toBe(0)
    expect(normalizeOptionalId("")).toBe(0)
    expect(normalizeOptionalId("17")).toBe(17)
  })

  it("preserves selected row options when search returns a smaller list", () => {
    const otherProduct = { ...product, id: 4, sku: "FG-4" }

    expect(mergeUniqueById([otherProduct], [product, otherProduct])).toEqual([otherProduct, product])
  })

  it("calculates unit cost from specification lines and profitability from sale price", () => {
    expect(
      specificationUnitCost({
        lines: [
          { quantity: "2.000", component_purchase_price: "25.000" },
          { quantity: "1.000", component_purchase_price: "10.000" },
        ],
      }),
    ).toBe(60)
    expect(profitabilityPercent("150.000", 60)).toBe(150)
    expect(profitabilityPercent("0.000", 60)).toBeNull()
    expect(profitabilityPercent("150.000", 0)).toBeNull()
  })
})
