import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "SpecificationsView.vue")
const view = readFileSync(viewPath, "utf8")

describe("SpecificationsView", () => {
  it("uses a full-width table, create dialog, and shared detail drawer", () => {
    expect(view).toContain("<DetailDrawer")
    expect(view).toContain('v-model="isDetailDrawerOpen"')
    expect(view).toContain("<v-dialog")
    expect(view).toContain('v-model="isSpecificationDialogOpen"')
    expect(view).toContain("openNewSpecification")
    expect(view).not.toContain("isSpecificationPanelOpen")
    expect(view).not.toContain("spec-detail-panel")
  })

  it("shows the requested main table columns", () => {
    expect(view).toContain("<th class=\"sku-col\">SKU</th>")
    expect(view).toContain("<th>Название продукта</th>")
    expect(view).toContain("<th>Название спецификации</th>")
    expect(view).toContain("<th class=\"version-col\">Версия</th>")
    expect(view).toContain("<th class=\"active-col\">Активность</th>")
    expect(view).toContain("<th class=\"composition-state-col\">Состав</th>")
    expect(view).toContain("{{ specification.product_sku }}")
    expect(view).toContain("{{ specification.product_name }}")
    expect(view).toContain("{{ specification.code }}")
    expect(view).toContain("specification.has_materials")
  })

  it("creates a specification with composition lines and routing operations from the dialog", () => {
    expect(view).toContain("createLines")
    expect(view).toContain("createRoutingSteps")
    expect(view).toContain("createSpecificationLine")
    expect(view).toContain("createRoutingStep")
    expect(view).toContain("Строки состава")
    expect(view).toContain("Операции маршрута")
    expect(view).toContain("selectCreateComponent")
  })

  it("keeps object details in the standard drawer tabs with shared files and history components", () => {
    expect(view).toContain('<v-tab value="info">Информация</v-tab>')
    expect(view).toContain('<v-tab value="composition">Состав</v-tab>')
    expect(view).toContain('<v-tab value="files">Файлы</v-tab>')
    expect(view).toContain('<v-tab value="history">История</v-tab>')
    expect(view).toContain("FileAttachmentList")
    expect(view).toContain("BusinessEventHistoryList")
    expect(view).toContain("listSpecificationFiles")
    expect(view).toContain("uploadSpecificationFiles")
    expect(view).toContain("deleteSpecificationFile")
  })

  it("lets dispatcher edit composition quantities and routing minutes inline", () => {
    expect(view).toContain("lineQuantityValue")
    expect(view).toContain("saveLineQuantity")
    expect(view).toContain("stepMinutesValue")
    expect(view).toContain("saveStepMinutes")
    expect(view).toContain("@blur=\"saveLineQuantity(line)\"")
    expect(view).toContain("@blur=\"saveStepMinutes(step)\"")
  })
})
