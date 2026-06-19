import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

function readView(path: string) {
  return readFileSync(join(process.cwd(), "src", ...path.split("/")), "utf8")
}

describe("display formatter usage", () => {
  it("uses shared quantity and money formatters on stock balances", () => {
    const view = readView("views/dispatcher/StockView.vue")

    expect(view).toContain('from "@/utils/formatters"')
    expect(view).toContain("formatQuantity(row.quantity_on_hand)")
    expect(view).toContain("formatMoney(row.unit_price)")
    expect(view).not.toContain("formatMoney,\n  formatQuantity,\n  initialSelectedWarehouseId")
  })

  it("uses shared quantity formatting across quantity-heavy pages", () => {
    const expectations: Array<[string, string[]]> = [
      ["views/employee/MyTasksView.vue", [
        "formatQuantity(task.planned_quantity)",
        "taskProgressText(task)",
        "formatQuantity(remainingTaskQuantity(task))",
      ]],
      ["views/dispatcher/DashboardView.vue", ["formatQuantity(row.quantity_available)"]],
      ["views/dispatcher/ProductionOrdersView.vue", [
        "formatQuantity(order.planned_quantity_total)",
        "formatQuantity(order.produced_quantity_total)",
      ]],
      ["views/dispatcher/ProductionOrderCreateView.vue", ["formatQuantity(line.planned_quantity)"]],
      ["views/dispatcher/ProductionOrderDetailView.vue", [
        "formatQuantity(row.planned_quantity)",
        "formatQuantity(operation.quantity_before)",
        "formatSignedQuantity(direction, quantity)",
      ]],
    ]

    for (const [path, snippets] of expectations) {
      const view = readView(path)
      expect(view).toContain('from "@/utils/formatters"')
      for (const snippet of snippets) expect(view).toContain(snippet)
    }
  })
})
