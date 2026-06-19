import { describe, expect, it } from "vitest"

import { productionDueState, type ProductionDueOrder } from "./productionDue"

function order(overrides: Partial<ProductionDueOrder>): ProductionDueOrder {
  return {
    planned_finish_at: "2026-05-29T10:00:00+03:00",
    lines_done_count: 0,
    lines_total_count: 1,
    ...overrides,
  }
}

describe("production due highlighting", () => {
  const today = new Date("2026-05-29T12:00:00+03:00")

  it("marks unfinished orders due today as warning", () => {
    expect(productionDueState(order({}), today)).toBe("due-today")
  })

  it("marks unfinished orders with past finish dates as overdue", () => {
    expect(productionDueState(order({ planned_finish_at: "2026-05-28T23:00:00+03:00" }), today)).toBe("overdue")
  })

  it("does not highlight finished, future, empty, or undated orders", () => {
    expect(productionDueState(order({ lines_done_count: 1, lines_total_count: 1 }), today)).toBe("none")
    expect(productionDueState(order({ planned_finish_at: "2026-05-30T10:00:00+03:00" }), today)).toBe("none")
    expect(productionDueState(order({ lines_done_count: 0, lines_total_count: 0 }), today)).toBe("none")
    expect(productionDueState(order({ planned_finish_at: null }), today)).toBe("none")
  })

  it("uses explicit unready-line flag when the API provides it", () => {
    expect(productionDueState(order({
      has_unready_lines: true,
      lines_done_count: 1,
      lines_total_count: 1,
    }), today)).toBe("due-today")
    expect(productionDueState(order({
      has_unready_lines: false,
      lines_done_count: 0,
      lines_total_count: 1,
    }), today)).toBe("none")
  })
})
