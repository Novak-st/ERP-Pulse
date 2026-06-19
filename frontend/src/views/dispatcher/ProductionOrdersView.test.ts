import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "ProductionOrdersView.vue")
const view = readFileSync(viewPath, "utf8")

describe("ProductionOrdersView production type tabs", () => {
  it("filters orders by production type with table tabs", () => {
    expect(view).toContain("productionTypeFilter")
    expect(view).toContain("productionTypeTabs")
    expect(view).toContain('const productionTypeFilter = ref("to_order")')
    expect(view).toContain("Все")
    expect(view).toContain("Под заказ")
    expect(view).toContain("На склад")
    expect(view).toContain("Выполненные")
    expect(view).not.toContain("Микроэлектроника")
    expect(view).toContain("order.production_type")
    expect(view).toContain("productionTypeMatches(order)")
  })

  it("moves shipped production orders to the completed tab", () => {
    expect(view).toContain('{ title: "Выполненные", value: "completed" }')
    expect(view).toContain('const activeProductionStatuses = ["new", "in_work", "ready", "partially_shipped"]')
    expect(view).toContain('const completedProductionStatuses = ["shipped"]')
    expect(view).toContain("effectiveStatusFilter")
    expect(view).toContain('productionTypeFilter.value === "completed"')
    expect(view).toContain('return order.status === "shipped"')
    expect(view).toContain('if (order.status === "shipped") return false')
  })

  it("counts KPI cards only for to-order production orders", () => {
    expect(view).toContain("getProductionOrderKpis")
    expect(view).toContain("productionOrderKpis")
    expect(view).toContain("productionKpis.value")
    expect(view).not.toContain("const kpiOrders = computed(() =>")
    expect(view).not.toContain("kpiOrders.value.filter")
  })

  it("shows the requested production KPI set from all orders", () => {
    expect(view).toContain("loadProductionKpis")
    expect(view).toContain("in_work")
    expect(view).toContain("company_io_technology")
    expect(view).toContain("company_io_solar")
    expect(view).toContain("overdue")
    expect(view).toContain("ready")
    expect(view).toContain("shipped")
    expect(view).toContain("shipped_late")
    expect(view).toContain("В работе")
    expect(view).toContain("ИО Технолоджи / ИО Солар")
    expect(view).toContain("Просрочены")
    expect(view).toContain("Готовы")
    expect(view).toContain("Отгружены")
    expect(view).toContain("Отгружены с нарушением сроков")
  })

  it("highlights due production dates and shows overdue KPI", () => {
    expect(view).toContain("productionDueState")
    expect(view).toContain('<td class="production-date-cell" :class="productionDueClass(order)">')
    expect(view).toContain("production-date-badge")
    expect(view).toContain("productionDueIcon(order)")
    expect(view).toContain("productionKpis.value.overdue")
    expect(view).toContain("Просрочены")
    expect(view).toContain("production-order--due-today")
    expect(view).toContain("production-order--overdue")
    expect(view).not.toContain(':class="productionDueClass(order)"\n            @click="openOrder(order)"')
  })

  it("uses shared operational KPI cards instead of local KPI items", () => {
    expect(view).toContain('v-for="kpi in productionOrderKpis"')
    expect(view).toContain("metric-card--operational")
    expect(view).toContain(":class=\"[`metric-card--${kpi.tone}`]\"")
    expect(view).toContain(":icon=\"kpi.icon\"")
    expect(view).not.toContain("metric-card__detail")
    expect(view).not.toContain("metric-card__delta")
    expect(view).not.toContain('class="kpi-item')
  })

  it("supports multi-status filtering, requested sort options, and actual shipment date column", () => {
    expect(view).toContain("statusFilter = ref<string[]>([")
    expect(view).toContain(":multiple=\"true\"")
    expect(view).toContain('type SortField = "number" | "status" | "planned_finish_at"')
    expect(view).toContain("actual_shipped_at")
    expect(view).toContain("Факт отгрузки")
  })

  it("sorts production orders from clickable table headers instead of a select", () => {
    expect(view).toContain("toggleOrdering(")
    expect(view).toContain("sortIcon(")
    expect(view).toContain("sortable-header")
    expect(view).not.toContain('v-model="ordering" :items="orderSortOptions"')
  })

  it("separates stock production orders from microelectronics orders", () => {
    expect(view).not.toContain('value: "microelectronics"')
    expect(view).toContain('order.production_type === "to_stock" && order.production_area !== "microelectronics"')
    expect(view).toContain('order.production_area !== "microelectronics"')
  })

  it("loads tab-filtered order pages from the API instead of filtering after pagination", () => {
    expect(view).toContain("productionOrderListParams")
    expect(view).toContain('productionType: "to_order"')
    expect(view).toContain('productionType: "to_stock"')
    expect(view).toContain('productionArea: "general"')
    expect(view).not.toContain('productionArea: "microelectronics"')
    expect(view).toContain("...productionOrderListParams.value")
    expect(view).toContain('@update:model-value="reloadFromFirstPage"')
  })

  it("shows nomenclature instead of customer columns for internal production orders", () => {
    expect(view).toContain("isInternalProductionView")
    expect(view).toContain("primary_item_name")
    expect(view).toContain('v-if="isInternalProductionView"')
    expect(view).toContain('v-if="!isInternalProductionView"')
    expect(view).toContain("order.primary_item_name || '-'")
  })

  it("hides production order places in internal production table views", () => {
    expect(view).toContain("places_count")
    expect(view).toContain('v-if="!isInternalProductionView" class="text-right small-col"')
    expect(view).toContain('v-if="!isInternalProductionView" class="text-right"')
    expect(view).toContain('{{ order.places_count ?? "-" }}')
  })

  it("shows shipped quantity instead of readiness in the main table", () => {
    const tableStart = view.indexOf('<v-table density="compact" class="production-table">')
    const tableEnd = view.indexOf("</v-table>", tableStart)
    const table = view.slice(tableStart, tableEnd)

    expect(table).toContain('<th class="text-right qty-col">Отгружено</th>')
    expect(table).toContain("formatQuantity(order.shipped_quantity_total)")
    expect(table).not.toContain("<th>Готовность</th>")
    expect(table).not.toContain("readiness-cell")
  })

  it("uses the requested production order columns in the main table", () => {
    const tableStart = view.indexOf('<v-table density="compact" class="production-table">')
    const tableEnd = view.indexOf("</v-table>", tableStart)
    const table = view.slice(tableStart, tableEnd)

    expect(table).toContain("<span>ЗК/ЗП</span>")
    expect(table).toContain("<th>Компания</th>")
    expect(table).toContain("<th>Доставка</th>")
    expect(table).toContain("production-order-code")
    expect(table).toContain("order.customer_order_number")
    expect(table).toContain("order.company || \"-\"")
    expect(table).toContain("order.delivery || \"-\"")
    expect(table).not.toContain("<th>Заказ клиента</th>")
    expect(table).not.toContain('<th class="text-right small-col">Строки</th>')
    expect(table).not.toContain("<th>Задания</th>")
    expect(table).not.toContain("<th>План старт</th>")
    expect(table).not.toContain("formatDate(order.planned_start_at)")
    expect(table).not.toContain("tasksLabel(order.tasks_status)")
  })

  it("hides the production order delete action when module delete access is disabled", () => {
    expect(view).toContain("const auth = useAuthStore()")
    expect(view).toContain('canDeleteInModule(auth.moduleAccess, "production")')
    expect(view).toContain('v-if="canDeleteProductionOrders"')
    expect(view).toContain("if (!canDeleteProductionOrders.value) return")
  })
})
