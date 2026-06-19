import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

function readView(path: string) {
  return readFileSync(join(process.cwd(), "src", ...path.split("/")), "utf8")
}

describe("numeric input focus behavior", () => {
  it("uses shared select-on-focus helper on quantity and price forms", () => {
    const expectations: Array<[string, string[]]> = [
      ["views/dispatcher/ItemCatalogView.vue", ["v-model=\"form.purchase_price\"", "v-model=\"form.minimum_stock_quantity\""]],
      ["views/dispatcher/ProductionOrderCreateView.vue", ["v-model=\"lineForm.planned_quantity\""]],
      ["views/dispatcher/SpecificationsView.vue", ["v-model=\"lineForm.quantity\"", ":model-value=\"routingStepForm.planned_minutes ?? ''\""]],
      ["views/dispatcher/StockView.vue", ["v-model=\"receiptQuantity\"", "v-model=\"adjustActualQuantity\""]],
      ["views/dispatcher/ProductionOrderDetailView.vue", ["v-model=\"readyQuantity\"", "v-model=\"shipmentQuantity\"", "v-model=\"stockQuantity\"", "v-model=\"productionQuantity\""]],
      ["views/dispatcher/ReceiptsView.vue", ["v-model=\"form.quantity\""]],
      ["views/dispatcher/PurchaseBoardView.vue", ["v-model=\"line.ordered_quantity\"", "v-model=\"receiptQuantities[line.id]\""]],
      ["views/dispatcher/RepairRequestsView.vue", ["v-model=\"line.quantity\""]],
      ["views/employee/MyTasksView.vue", ["v-model=\"completeQuantity\""]],
    ]

    for (const [path, models] of expectations) {
      const view = readView(path)
      expect(view).toContain('from "@/utils/formInputs"')
      for (const model of models) {
        const modelIndex = view.indexOf(model)
        expect(modelIndex).toBeGreaterThan(-1)
        const fieldStart = view.lastIndexOf("<v-text-field", modelIndex)
        const fieldEnd = view.indexOf(">", modelIndex)
        const field = view.slice(fieldStart, fieldEnd)
        expect(field).toContain("@focus=\"selectInputText\"")
      }
    }
  })
})
