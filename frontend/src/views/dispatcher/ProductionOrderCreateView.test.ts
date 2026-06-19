import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "ProductionOrderCreateView.vue")
const view = readFileSync(viewPath, "utf8")

describe("ProductionOrderCreateView item labels", () => {
  function fieldPosition(source: string, model: string) {
    const position = source.indexOf(`v-model="${model}"`)
    expect(position).toBeGreaterThanOrEqual(0)
    return position
  }

  function expectFieldOrder(source: string, models: string[]) {
    const positions = models.map((model) => fieldPosition(source, model))
    expect(positions).toEqual([...positions].sort((a, b) => a - b))
  }

  it("shows only item names in the production line autocomplete", () => {
    const optionStart = view.indexOf("function toItemOption")
    const optionEnd = view.indexOf("function addUniqueProduct", optionStart)
    const toItemOption = view.slice(optionStart, optionEnd)

    expect(toItemOption).toContain("title: item.name")
    expect(toItemOption).not.toContain("item.sku")
  })

  it("shows cost, sale price, and profitability in production lines", () => {
    expect(view).toContain("sale_price")
    expect(view).toContain("unitCostForDraftLine(line)")
    expect(view).toContain("profitabilityForDraftLine(line)")
    expect(view).toContain("Себестоимость")
    expect(view).toContain("Цена")
    expect(view).toContain("Рентабельность")
  })

  it("defaults new microelectronics orders from route query or route meta", () => {
    expect(view).toContain("isMicroelectronicsCreateRoute")
    expect(view).toContain('route.query.area === "microelectronics"')
    expect(view).toContain('route.meta.productionArea === "microelectronics"')
    expect(view).toContain('production_type: "to_stock"')
    expect(view).toContain('production_area: "microelectronics"')
  })

  it("filters product choices to microelectronics-produced items in microelectronics orders", () => {
    expect(view).toContain("productListParams")
    expect(view).toContain("producedInMicroelectronics: true")
    expect(view).toContain("...productListParams.value")

    const searchStart = view.indexOf("async function searchProducts")
    const searchEnd = view.indexOf("async function searchSpecifications", searchStart)
    const searchProducts = view.slice(searchStart, searchEnd)
    expect(searchProducts).toContain("...productListParams.value")

    const initialLoadStart = view.indexOf("const [productRows")
    const initialLoadEnd = view.indexOf("listSpecificationsPage", initialLoadStart)
    const initialProductLoad = view.slice(initialLoadStart, initialLoadEnd)
    expect(initialProductLoad).toContain("...productListParams.value")
  })

  it("returns microelectronics orders back to the microelectronics page", () => {
    expect(view).toContain("backRoute")
    expect(view).toContain('"/dispatcher/microelectronics"')
    expect(view).toContain('"/dispatcher/production"')
    expect(view).toContain("@click=\"router.push(backRoute)\"")
  })

  it("does not open the old order card after saving microelectronics orders", () => {
    expect(view).toContain("saved.production_area === \"microelectronics\"")
    expect(view).toContain('router.push({ name: "dispatcher-microelectronics" })')
    expect(view).toContain('router.push(`/dispatcher/production/${saved.id}`)')
  })

  it("preserves production area and electronics fields while editing", () => {
    expect(view).toContain("orderForm.production_area = existingOrder.production_area")
    expect(view).toContain("orderForm.pcb_revision = existingOrder.pcb_revision")
    expect(view).toContain("orderForm.firmware_version = existingOrder.firmware_version")
    expect(view).toContain("orderForm.defect_notes = existingOrder.defect_notes")
    expect(view).toContain("orderForm.microelectronics_tags = [...existingOrder.microelectronics_tags]")
    expect(view).toContain("production-order-header--microelectronics")
    expect(view).toContain('v-model="orderForm.pcb_revision"')
    expect(view).toContain('v-model="orderForm.firmware_version"')
    expect(view).toContain('v-model="orderForm.defect_notes"')
    expect(view).toContain('v-model="orderForm.microelectronics_tags"')
  })

  it("loads and saves selectable microelectronics tags", () => {
    expect(view).toContain("listMicroelectronicsTags")
    expect(view).toContain("microelectronicsTags")
    expect(view).toContain("microelectronicsTagOptions")
    expect(view).toContain("tag.name")
    expect(view).toContain("tag.id")
    expect(view).toContain("microelectronics_tags: []")
    expect(view).toContain('label="Теги"')
    expect(view).toContain(":items=\"microelectronicsTagOptions\"")
    expect(view).toContain("const payload = {")
    expect(view).toContain("...orderForm")
  })

  it("captures order company, delivery, responsible, and packaging in the header", () => {
    expect(view).toContain("companyOptions")
    expect(view).toContain("deliveryOptions")
    expect(view).toContain('company: ""')
    expect(view).toContain('delivery: ""')
    expect(view).toContain('responsible: ""')
    expect(view).toContain('packaging: ""')
    expect(view).toContain("orderForm.company = existingOrder.company")
    expect(view).toContain("orderForm.delivery = existingOrder.delivery")
    expect(view).toContain("orderForm.responsible = existingOrder.responsible")
    expect(view).toContain("orderForm.packaging = existingOrder.packaging")
    expect(view).toContain('v-model="orderForm.company"')
    expect(view).toContain('v-model="orderForm.delivery"')
    expect(view).toContain('v-model="orderForm.responsible"')
    expect(view).toContain('v-model="orderForm.packaging"')
    expect(view).toContain('label="Компания"')
    expect(view).toContain('label="Доставка"')
    expect(view).toContain('label="Ответственный"')
    expect(view).toContain('label="Упаковка"')
  })

  it("lays out the order header by production scenario", () => {
    expect(view).toContain("production-order-header--to-order")
    expect(view).toContain("production-order-header--to-stock-general")
    expect(view).toContain("production-order-header--microelectronics")
    expect(view).toContain("production-type-field")

    const toOrderStart = view.indexOf('class="production-order-header production-order-header--to-order"')
    const toStockStart = view.indexOf('class="production-order-header production-order-header--to-stock-general"')
    const microelectronicsStart = view.indexOf('class="production-order-header production-order-header--microelectronics"')
    expect(toOrderStart).toBeGreaterThanOrEqual(0)
    expect(toStockStart).toBeGreaterThan(toOrderStart)
    expect(microelectronicsStart).toBeGreaterThan(toStockStart)

    const toOrderHeader = view.slice(toOrderStart, toStockStart)
    expectFieldOrder(toOrderHeader, [
      "orderForm.production_type",
      "orderForm.company",
      "orderForm.number",
      "orderForm.customer_order_number",
      "orderForm.customer_name",
      "orderForm.planned_start_at",
      "orderForm.planned_finish_at",
      "orderForm.responsible",
      "orderForm.delivery",
      "orderForm.packaging",
      "orderForm.notes",
    ])

    const toStockHeader = view.slice(toStockStart, microelectronicsStart)
    expectFieldOrder(toStockHeader, [
      "orderForm.production_type",
      "orderForm.number",
      "orderForm.notes",
    ])
    expect(toStockHeader).not.toContain('v-model="orderForm.company"')
    expect(toStockHeader).not.toContain('v-model="orderForm.customer_order_number"')

    const microelectronicsHeader = view.slice(microelectronicsStart, view.indexOf("<v-card", microelectronicsStart + 1))
    expectFieldOrder(microelectronicsHeader, [
      "orderForm.production_type",
      "orderForm.pcb_revision",
      "orderForm.microelectronics_tags",
      "orderForm.notes",
    ])
    expect(microelectronicsHeader).toContain("microelectronicsNumberDisplay")
  })

  it("uses single-border header fields and a select delivery field", () => {
    expect(view).toContain('label="Тип производства"')
    expect(view).toContain('label="Доставка"')
    expect(view).not.toContain("<fieldset")
    expect(view).not.toContain("<legend")
    expect(view).not.toContain("order-header-field__label")

    const deliveryStart = view.indexOf('v-model="orderForm.delivery"')
    const deliveryField = view.slice(view.lastIndexOf("<v-select", deliveryStart), view.indexOf("/>", deliveryStart))
    expect(deliveryField).toContain("<v-select")
    expect(deliveryField).toContain(":items=\"deliveryOptions\"")
    expect(deliveryField).not.toContain("<v-combobox")

    expect(view).not.toContain(".production-type-field {")
    expect(view).toContain(".production-type-field :deep(.v-field)")
  })

  it("hides customer, warehouse, and price fields for microelectronics creation", () => {
    expect(view).toContain("mainWarehouse")
    expect(view).toContain('v-if="!isMicroelectronicsOrder"')
    expect(view).toContain('v-if="showMicroelectronicsCreateMetadata"')

    const microelectronicsStart = view.indexOf('class="production-order-header production-order-header--microelectronics"')
    const microelectronicsHeader = view.slice(microelectronicsStart, view.indexOf("<v-card", microelectronicsStart + 1))
    expect(microelectronicsHeader).not.toContain('v-model="orderForm.customer_order_number"')
    expect(microelectronicsHeader).not.toContain('v-model="orderForm.customer_name"')
    expect(microelectronicsHeader).not.toContain('v-model="orderForm.company"')
    expect(microelectronicsHeader).toContain(":model-value=\"microelectronicsNumberDisplay\"")
    expect(microelectronicsHeader).toContain('v-model="orderForm.production_type"')

    const customerOrderStart = view.indexOf('v-model="orderForm.customer_order_number"')
    const customerOrderBranch = view.slice(view.lastIndexOf("<div", customerOrderStart), customerOrderStart)
    expect(customerOrderBranch).not.toContain("production-order-header--microelectronics")

    const firmwareStart = view.indexOf('v-model="orderForm.firmware_version"')
    const firmwareColumn = view.slice(view.lastIndexOf("<div", firmwareStart), firmwareStart)
    expect(firmwareColumn).toContain("order-header-field")
    expect(view.lastIndexOf('v-if="showMicroelectronicsCreateMetadata"', firmwareStart)).toBeGreaterThanOrEqual(0)

    const warehouseStart = view.indexOf('v-model="lineForm.warehouse"')
    const warehouseColumn = view.slice(view.lastIndexOf("<v-col", warehouseStart), warehouseStart)
    expect(warehouseColumn).toContain('v-if="!isMicroelectronicsOrder"')

    const salePriceStart = view.indexOf('v-model="lineForm.sale_price"')
    const salePriceColumn = view.slice(view.lastIndexOf("<v-col", salePriceStart), salePriceStart)
    expect(salePriceColumn).toContain('v-if="!isMicroelectronicsOrder"')
  })

  it("hides production line delete controls when module delete access is disabled", () => {
    expect(view).toContain("const auth = useAuthStore()")
    expect(view).toContain('canDeleteInModule(auth.moduleAccess, "production")')
    expect(view).toContain("canDeleteProductionLines")
    expect(view).toContain("if (!canDeleteProductionLines.value) return")
    expect(view).toContain('v-if="canDeleteProductionLines"')
  })
})
