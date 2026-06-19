import { describe, expect, it } from "vitest"

import type { SpecificationLinePayload } from "@/api/bom"
import type { Item } from "@/api/catalog"

import { applyComponentDefaults, nextLineNo, specificationCode } from "./specificationFormState"

describe("specification form state", () => {
  it("calculates the next composition line number", () => {
    expect(nextLineNo(null)).toBe(10)
    expect(nextLineNo({ lines: [{ line_no: 10 }, { line_no: 30 }] } as never)).toBe(40)
  })

  it("fills unit and component type from the selected component", () => {
    const payload = {
      specification: 1,
      line_no: 10,
      component: 0,
      quantity: "1.000",
      unit: 0,
      component_type: "material",
      note: "",
    } satisfies SpecificationLinePayload
    const component = {
      id: 5,
      base_unit: 3,
      item_type: "product",
    } as Item

    applyComponentDefaults(payload, component)

    expect(payload.component).toBe(5)
    expect(payload.unit).toBe(3)
    expect(payload.component_type).toBe("product")
  })

  it("builds a compact generated specification code", () => {
    expect(specificationCode({ sku: "НФ-00000127" } as Item, "1")).toBe("BOM-НФ-00000127-1")
  })
})
