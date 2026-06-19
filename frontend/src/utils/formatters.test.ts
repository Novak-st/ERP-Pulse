import { describe, expect, it } from "vitest"

import { formatMoney, formatQuantity, formatSignedQuantity } from "./formatters"

describe("display formatters", () => {
  it("formats decimal quantities without redundant zeroes", () => {
    expect(formatQuantity("0.000")).toBe("0")
    expect(formatQuantity("12.500")).toBe("12,5")
    expect(formatQuantity("12.345")).toBe("12,345")
  })

  it("keeps invalid display values readable", () => {
    expect(formatQuantity("-")).toBe("-")
    expect(formatQuantity(null)).toBe("-")
  })

  it("formats money as ruble currency", () => {
    expect(formatMoney("0.000")).toBe("0,00\u00a0\u20bd")
    expect(formatMoney("1234.5")).toBe("1\u00a0234,50\u00a0\u20bd")
  })

  it("formats signed stock operation quantities", () => {
    expect(formatSignedQuantity("in", "2.000")).toBe("+2")
    expect(formatSignedQuantity("out", "2.500")).toBe("-2,5")
    expect(formatSignedQuantity("neutral", "2.250")).toBe("2,25")
  })
})
