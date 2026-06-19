import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "StockView.vue")
const view = readFileSync(viewPath, "utf8")
const inventoryHistory = readFileSync(join(process.cwd(), "src", "utils", "inventoryHistory.ts"), "utf8")

describe("StockView document basis", () => {
  it("shows the production order number in movements and reservations tables", () => {
    expect(view).toContain("production_order_number")
    expect(view.match(/production_order_number/g)?.length).toBeGreaterThanOrEqual(2)
  })

  it("uses independent pagination for movements and reservations tabs", () => {
    expect(view).toContain("movementPage")
    expect(view).toContain("movementPageCount")
    expect(view).toContain("setMovementPage")
    expect(view).toContain("reservationPage")
    expect(view).toContain("reservationPageCount")
    expect(view).toContain("setReservationPage")
  })

  it("splits stock balance item identity into sku and nomenclature columns", () => {
    expect(view).toContain("<th>SKU</th>")
    expect(view).toContain("<th>Номенклатура</th>")
    expect(view).toContain("<td>{{ row.item_sku }}</td>")
    expect(view).toContain("<td>{{ row.item_name }}</td>")
    expect(view).not.toContain("{{ row.item_sku }} - {{ row.item_name }}")
  })

  it("makes the stock page risk-first without duplicating the catalog structure", () => {
    expect(view).toContain('const tab = ref<StockTab>("problems")')
    expect(view).toContain('<v-tab value="problems">Проблемные</v-tab>')
    expect(view).toContain('<v-tab value="balances">Все позиции</v-tab>')
    expect(view).toContain("<th>Статус</th>")
    expect(view).toContain("<th>Последнее движение</th>")
    expect(view).toContain("stockRiskLabel(row)")
    expect(view).toContain("latestMovementForItem(row)")
  })

  it("keeps the stock detail drawer in the shared information/manage/history order", () => {
    expect(view).toContain('type StockDrawerTab = "info" | "manage" | "history"')
    expect(view).toContain('<v-tab value="info">Информация</v-tab>')
    expect(view).toContain('<v-tab value="manage">Управление</v-tab>')
    expect(view).toContain('<v-tab value="history">История</v-tab>')
    expect(view).toContain('class="drawer-info-grid"')
  })

  it("localizes stock movement types and system comments through shared history helpers", () => {
    expect(view).toContain("movementTypeLabel(row.movement_type)")
    expect(view).toContain("InventoryMovementHistoryList")
    expect(inventoryHistory).toContain('cancel_reserve: "Отмена резерва"')
    expect(inventoryHistory).toContain('transfer_out: "Перемещение со склада"')
    expect(inventoryHistory).toContain('transfer_in: "Перемещение на ГП"')
    expect(inventoryHistory).toContain('"Move reserved material to GP": "Перемещение зарезервированного материала на ГП"')
    expect(inventoryHistory).toContain('"Reverse material line ready": "Откат готовности строки материала"')
    expect(inventoryHistory).toContain("movementCommentLabel")
  })
})
