import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const view = readFileSync(
  join(process.cwd(), "src", "views", "dispatcher", "ItemCatalogView.vue"),
  "utf8",
)

describe("item catalog drawer", () => {
  it("keeps item details in a right drawer with expected tabs, shared file list, and movement history tab", () => {
    expect(view).toContain("DetailDrawer")
    expect(view).toContain("<DetailDrawer")
    expect(view).toContain('v-model="isDrawerOpen"')
    expect(view).toContain('width="720"')
    expect(view).toContain("InventoryMovementHistoryList")
    expect(view).not.toContain("HistoryDrawer")
    expect(view).not.toContain("isHistoryDrawerOpen")
    expect(view).not.toContain("openHistoryDrawer")
    expect(view).toContain('value="info"')
    expect(view).toContain('value="stock"')
    expect(view).toContain('<v-tab value="stock">Остатки</v-tab>')
    expect(view).toContain('value="where-used"')
    expect(view).toContain('<v-tab value="where-used">Состав</v-tab>')
    expect(view).toContain('<v-tab value="history"')
    expect(view).toContain('<v-window-item value="history"')
    expect(view).toContain('value="files"')
    expect(view).toContain("FileAttachmentList")
  })

  it("shows compact where-used rows with product stock on hand", () => {
    expect(view).toContain("{{ row.product_name }}")
    expect(view).toContain("{{ row.specification_version }}")
    expect(view).toContain("{{ formatQuantity(row.product_quantity_on_hand) }} {{ row.product_unit_symbol || \"\" }}")
    expect(view).not.toContain("{{ row.product_sku }} - {{ row.product_name }}")
    expect(view).not.toContain("{{ row.specification_code }} / {{ row.specification_version }}")
    expect(view).not.toContain("{{ row.line_no }}")
    expect(view).not.toContain("{{ row.note || \"-\" }}")
  })

  it("exposes stock filters and low-stock row marker in the catalog list", () => {
    expect(view).toContain("setNonzeroOnly")
    expect(view).toContain("setBelowMinimumOnly")
    expect(view).toContain("itemBelowMinimum(item)")
    expect(view).toContain("below-minimum-row")
    expect(view).toContain("Ниже минимума")
  })

  it("exposes microelectronics production flag in catalog filters and item form", () => {
    expect(view).toContain('label="Производит микроэлектроника"')
    expect(view).toContain("setProducedInMicroelectronicsOnly")
    expect(view).toContain("producedInMicroelectronicsOnly.value = value")
    expect(view).toContain("query.page.value = 1")
    expect(view).toContain("producedInMicroelectronics: true")
    expect(view).toContain('label="Производится в микроэлектронике"')
    expect(view).toContain('v-model="form.produced_in_microelectronics"')
    expect(view).toContain(':disabled="form.item_type === \'material\'"')
    expect(view).toContain("form.produced_in_microelectronics = false")
    expect(view).toContain("item.produced_in_microelectronics")
    expect(view).toContain("payload.produced_in_microelectronics = false")
  })

  it("shows catalog KPI summary above the list", () => {
    expect(view).toContain("catalogKpis")
    expect(view).toContain("catalog-kpi-strip")
    expect(view).toContain('v-for="kpi in catalogKpis"')
    expect(view).toContain("metric-card--operational")
    expect(view).toContain(":class=\"[`metric-card--${kpi.tone}`]\"")
    expect(view).toContain(":icon=\"kpi.icon\"")
    expect(view).not.toContain("metric-card__detail")
    expect(view).not.toContain("metric-card__delta")
    expect(view).toContain("Всего позиций")
    expect(view).toContain("Всего продуктов")
    expect(view).toContain("Всего материалов")
    expect(view).toContain("Всего п/ф")
    expect(view).toContain("Всего ниже минимума")
    expect(view).not.toContain("catalog-kpi-item")
    expect(view).not.toContain("Сумма склада")
  })

  it("loads catalog KPI summary once without search or filter params", () => {
    expect(view).toContain("function loadKpis()")
    expect(view).toContain('listAllGroupedStockBalances({ ordering: "item__name", includePrices: false })')
    expect(view).toContain("void loadKpis()")
    expect(view).not.toContain("summaryRequestParams")
  })

  it("opens an edit dialog from the drawer header instead of editing inline", () => {
    expect(view).toContain('prepend-icon="mdi-pencil"')
    expect(view).toContain("@click=\"openEditDialog(selectedItem)\"")
    expect(view).toContain("<v-dialog")
    expect(view).toContain("editDialog")
  })

  it("uses shared compact info fields and deep styles for Vuetify surfaces", () => {
    expect(view).toContain('class="drawer-info-grid"')
    expect(view).toContain('class="drawer-info-field drawer-info-field--wide"')
    expect(view).toContain(":deep(.edit-form)")
  })

  it("keeps the catalog drawer and KPI strip within tablet width", () => {
    expect(view).toContain('width="720"')
    expect(view).toContain("@media (max-width: 1100px)")
    expect(view).toContain("grid-template-columns: repeat(3, minmax(0, 1fr))")
  })
})
