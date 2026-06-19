import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "ProductionOrderDetailView.vue")
const view = readFileSync(viewPath, "utf8")

describe("ProductionOrderDetailView deficit actions", () => {
  it("renders the create-production action as an icon-only button", () => {
    const conditionIndex = view.indexOf('v-else-if="canCreateSubProduction(row)"')
    const buttonStart = view.lastIndexOf("<v-btn", conditionIndex)
    const selfClosingEnd = view.indexOf("/>", conditionIndex)
    const closingEnd = view.indexOf("</v-btn>", conditionIndex) + "</v-btn>".length
    const buttonEnd = selfClosingEnd > -1 && selfClosingEnd < closingEnd ? selfClosingEnd + 2 : closingEnd
    const factoryButton = view.slice(buttonStart, buttonEnd)

    expect(factoryButton).toContain('icon="mdi-factory"')
    expect(factoryButton).not.toContain("prepend-icon")
    expect(factoryButton).not.toContain("<span")
  })

  it("shows order reserve separately from the remaining shortage", () => {
    expect(view).toContain("reserved_for_order_quantity")
    expect(view).toContain("remaining_shortage_quantity")
    expect(view).toContain("workflowSteps")
  })

  it("uses physical production shortage in the sub-production dialog", () => {
    expect(view).toContain("production_shortage_quantity")
  })

  it("hides assembly components when finished goods already cover the order", () => {
    expect(view).toContain("showAssemblyComponents")
    expect(view).toContain("hasFinishedGoodsShortage")
    expect(view).toContain('v-if="showAssemblyComponents"')
  })

  it("uses the order type to decide the final workflow step", () => {
    expect(view).toContain("isToStockOrder")
    expect(view).toContain('order.value?.status === "ready"')
    expect(view).toContain('order.value?.status === "shipped"')
  })

  it("redirects microelectronics orders away from the old production card", () => {
    expect(view).toContain("redirectMicroelectronicsOrder")
    expect(view).toContain('orderRow.production_area === "microelectronics"')
    expect(view).toContain('router.replace({ name: "dispatcher-microelectronics" })')
  })

  it("does not keep the old order-level status preview controls", () => {
    expect(view).not.toContain("pendingTransition")
    expect(view).not.toContain("isStatusDialogOpen")
    expect(view).not.toContain("previewProductionOrderStatus")
  })

  it("uses the component balance after requirement in the assembly table", () => {
    expect(view).toContain("quantityAfterRequirement(row)")
    expect(view).not.toContain("{{ row.remaining_shortage_quantity }}")
  })

  it("shows physical on-hand quantity instead of free quantity in the assembly table", () => {
    const start = view.indexOf("Компоненты для сборки")
    const end = view.indexOf("<empty-state", start)
    const section = view.slice(start, end)

    expect(section).toContain(">Факт<")
    expect(section).toContain("row.on_hand_quantity")
    expect(section).not.toContain(">Своб.<")
  })

  it("uses backend sub-production action with source traceability", () => {
    expect(view).toContain("createSubProduction")
    expect(view).toContain("buildSubProductionPayload")
    expect(view).toContain("source_shortage_quantity")
    expect(view).toContain("suggested_production_quantity")
  })

  it("opens the created sub-production order after creation", () => {
    expect(view).toContain("router.push({ name: \"dispatcher-production-detail\", params: { id: created.id } })")
    expect(view).toContain("await loadDetail()")
  })

  it("shows source context for stock-production orders", () => {
    expect(view).toContain("source_order_number")
    expect(view).toContain("source_component_name")
    expect(view).toContain("source_shortage_quantity")
  })

  it("shows the extended order header fields in the summary", () => {
    expect(view).toContain("order?.company")
    expect(view).toContain("order?.delivery")
    expect(view).toContain("order?.responsible")
    expect(view).toContain("order?.packaging")
    expect(view).toContain(">Компания<")
    expect(view).toContain(">Доставка<")
    expect(view).toContain(">Ответственный<")
    expect(view).toContain(">Упаковка<")
  })

  it("shows sub-productions from the source order header and dialog", () => {
    expect(view).toContain("listSubProductions")
    expect(view).toContain("subProductions")
    expect(view).toContain("isSubProductionsDialogOpen")
    expect(view).toContain("openSubProductionsDialog")
    expect(view).toContain("source_order_line_no")
    expect(view).toContain("openOrder(subProduction.id)")
    expect(view).toContain("mdi-family-tree")
  })

  it("keeps created sub-productions out of the assembly components table", () => {
    const start = view.indexOf("Компоненты для сборки")
    const end = view.indexOf("<empty-state", start)
    const section = view.slice(start, end)

    expect(section).toContain("showAssemblyActionColumn")
    expect(section).toContain("hasAssemblyAction(row)")
    expect(section).not.toContain("subProductionsForRequirement(row)")
    expect(section).not.toContain("<v-chip")
    expect(section).not.toContain("openOrder(subProduction.id)")
  })

  it("keeps analysis action buttons on one row", () => {
    const start = view.indexOf(".sub-production-actions")
    const end = view.indexOf("}", start)
    const styles = view.slice(start, end)

    expect(styles).toContain("display: inline-flex")
    expect(styles).toContain("flex-wrap: nowrap")
    expect(styles).not.toContain("flex-wrap: wrap")
  })

  it("uses a single visual style for analysis action icons", () => {
    const start = view.indexOf("sub-production-actions")
    const end = view.indexOf('v-else-if="shouldCreateSpecification(row)"', start)
    const actionBlock = view.slice(start, end)
    const factoryStart = actionBlock.indexOf('icon="mdi-factory"')
    const factoryButton = actionBlock.slice(actionBlock.lastIndexOf("<v-btn", factoryStart), actionBlock.indexOf("/>", factoryStart))

    expect(actionBlock).toContain('icon="mdi-plus"')
    expect(actionBlock).not.toContain('icon="mdi-pencil"')
    expect(actionBlock).not.toContain("openStockAction(row, 'adjust')")
    expect(factoryButton).toContain('variant="text"')
    expect(factoryButton).not.toContain('variant="tonal"')
  })

  it("lets dispatcher assign employees to production tasks", () => {
    expect(view).toContain("listEmployees")
    expect(view).toContain("updateProductionTask")
    expect(view).toContain("employeeOptions")
    expect(view).toContain("assignTaskEmployee")
    expect(view).toContain(":items=\"employeeOptions\"")
  })

  it("shows the order line number for each production task", () => {
    expect(view).toContain("<td>{{ task.order_line_no }}</td>")
    expect(view).toContain("selectedTaskDiscussionSubtitle")
    expect(view).toContain("task.order_line_no")
  })

  it("opens task discussion from the former notes icon action with unread count", () => {
    expect(view).toContain("listRoomsPage")
    expect(view).toContain("openTaskDiscussion")
    expect(view).toContain("selectedTaskForDiscussion")
    expect(view).toContain("taskDiscussionUnreadCounts")
    expect(view).toContain("taskDiscussionUnreadBadge")
    expect(view).toContain("mdi-comment-text-outline")
    expect(view).toContain("v-badge")
    expect(view).toContain('target-type="production_task"')
    expect(view).not.toContain("openTaskNotes")
    expect(view).not.toContain("saveTaskNotes")
    expect(view).not.toContain("selectedTaskForNotes")
    expect(view).not.toContain("taskNotesDraft")
  })

  it("shows compact task quantities and gives assignee more room", () => {
    expect(view).toContain("formatQuantity(task.planned_quantity)")
    expect(view).toContain("taskDoneQuantityText")
    expect(view).toContain("task.actual_quantity")
    expect(view).toContain("task.planned_quantity")
    expect(view).toContain("task-assignee-col")
    expect(view).toContain("task-quantity-col")
    expect(view).not.toContain("{{ taskProgressText(task) }}")
  })

  it("renders task KPI tabs with done counts and no duplicate toggle buttons", () => {
    const sectionStart = view.indexOf("<span>Задания</span>")
    const sectionEnd = view.indexOf('<v-navigation-drawer v-model="isSoftwareTaskDrawerOpen"', sectionStart)
    const section = view.slice(sectionStart, sectionEnd)

    expect(view).toContain('type TaskGroup = "development" | "assembly" | "packaging"')
    expect(view).toContain('const activeTaskGroup = ref<TaskGroup>("assembly")')
    expect(view).toContain("activeTaskActionLabel")
    expect(view).toContain("runActiveTaskAction")
    expect(view).toContain("taskKpis")
    expect(section).toContain(':disabled="isActiveTaskActionDisabled"')
    expect(section).toContain("@click=\"runActiveTaskAction\"")
    expect(section).toContain('v-for="kpi in taskKpis"')
    expect(section).toContain("metric-card--operational")
    expect(section).toContain(":class=\"[`metric-card--${kpi.tone}`")
    expect(section).toContain(":icon=\"kpi.icon\"")
    expect(section).toContain('class="task-kpi__value"')
    expect(section).not.toContain("metric-card__detail")
    expect(section).not.toContain("metric-card__delta")
    expect(section).toContain("{{ kpi.done }} / {{ kpi.count }}")
    expect(section).not.toContain("<small>{{ kpi.note }}</small>")
    expect(section).not.toContain("task-group-toggle")
    expect(section).toContain("task-kpi--active")
    expect(section).toContain('v-if="activeTaskGroup === \'assembly\'"')
    expect(section).toContain('v-if="activeTaskGroup === \'development\'"')
    expect(section).toContain('v-if="activeTaskGroup === \'packaging\'"')
    expect(section).toContain('v-for="task in tasks"')
    expect(section).toContain('v-for="task in softwareTasks"')
    expect(section).toContain("mdi-package-variant-closed")
    expect(view).not.toContain("packagingTasks")
  })

  it("keeps task KPI cards compact inside the tasks section", () => {
    const taskKpiRule = view.match(/\.task-kpi\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""
    const activeTaskKpiRule = view.match(/\.task-kpi--active\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""
    const taskKpiIconRule = view.match(/\.task-kpi__icon\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""
    const taskKpiValueRule = view.match(/\.task-kpi__value\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""

    expect(taskKpiRule).toContain("border-radius: 8px")
    expect(taskKpiRule).toContain("min-height: 76px")
    expect(taskKpiRule).toContain("padding: 10px")
    expect(activeTaskKpiRule).toContain("background: var(--erp-muted-soft) !important")
    expect(activeTaskKpiRule).toContain("border-color: var(--erp-border-strong) !important")
    expect(activeTaskKpiRule).not.toContain("box-shadow")
    expect(activeTaskKpiRule).not.toContain("var(--erp-brand)")
    expect(taskKpiIconRule).toContain("height: 32px")
    expect(taskKpiIconRule).toContain("width: 32px")
    expect(taskKpiValueRule).toContain("font-size: 22px")
    expect(taskKpiValueRule).toContain("font-weight: 650")
    expect(taskKpiValueRule).toContain("line-height: 1")
  })

  it("shows compact order line quantities and task operation names without codes", () => {
    expect(view).toContain("line.specification_version")
    expect(view).not.toContain("line.specification_code")
    expect(view).toContain("formatQuantity(line.planned_quantity)")
    expect(view).toContain("formatQuantity(line.produced_quantity)")
    expect(view).toContain("formatQuantity(line.shipped_quantity)")
    expect(view).toContain("<td>{{ task.operation_name }}</td>")
    expect(view).not.toContain("{{ task.operation_code }} · {{ task.operation_name }}")
  })

  it("balances availability and task columns after adding task progress", () => {
    expect(view).toContain('<v-col cols="12" lg="6">')
    expect(view).not.toContain('<v-col cols="12" lg="7">')
    expect(view).not.toContain('<v-col cols="12" lg="5">')
  })

  it("does not show the component type column in availability components", () => {
    const componentsStart = view.indexOf('v-if="showAssemblyComponents"')
    const componentsEnd = view.indexOf("<empty-state", componentsStart)
    const componentsTable = view.slice(componentsStart, componentsEnd)

    expect(componentsTable).not.toContain("<th>Тип</th>")
    expect(componentsTable).not.toContain("componentTypeLabel(row.item_type)")
  })

  it("lets dispatcher cancel a task from an icon action near comments", () => {
    expect(view).toContain("cancelTask")
    expect(view).toContain("mdi-delete")
    expect(view).toContain('status: "cancelled"')
    expect(view).toContain(":disabled=\"!canUseProductionActions || task.status === 'done'\"")
  })

  it("disables task generation for lines that are already ready", () => {
    expect(view).toContain("function canCreateLineTasks")
    expect(view).toContain('line.status === "done"')
    expect(view).toContain(":disabled=\"!canUseProductionActions || !canCreateLineTasks(line)\"")
    expect(view).toContain('if (activeTaskGroup.value === "assembly") return !canUseProductionActions.value || !canCreateTasks.value')
  })

  it("lets dispatcher restore a cancelled task from an icon action near comments", () => {
    expect(view).toContain("restoreTask")
    expect(view).toContain("mdi-restore")
    expect(view).toContain("task.status === 'cancelled'")
    expect(view).toContain('status: "new"')
    expect(view).toContain("restoreTask(task)")
  })

  it("labels material direct sale workflow separately from production components", () => {
    expect(view).toContain("isMaterialRequirement")
    expect(view).toContain("transfer_in")
    expect(view).toContain("transfer_out")
  })

  it("does not show create-production action for material requirements", () => {
    expect(view).toContain('row.item_type !== "material"')
    expect(view).toContain("canCreateProduction(row)")
  })

  it("shows only item names for order lines and finished goods availability", () => {
    expect(view).toContain("item_name: orderLine ? orderLine.item_name : \"-\"")
    expect(view).toContain("{{ line.item_name }}")
    expect(view).not.toContain("orderLine.item_sku")
    expect(view).not.toContain("{{ line.item_sku }}")
  })

  it("shows production line cost, sale price, and profitability", () => {
    expect(view).toContain("formatMoney(line.unit_cost)")
    expect(view).toContain("formatMoney(line.sale_price)")
    expect(view).toContain("formatProfitability(line.profitability_percent)")
    expect(view).toContain("Себестоимость")
    expect(view).toContain("Цена")
    expect(view).toContain("Рентабельность")
  })

  it("uses line-level workflow actions from the order card", () => {
    expect(view).toContain("reserveProductionOrderLine")
    expect(view).toContain("previewProductionOrderLineReserve")
    expect(view).toContain("previewProductionOrderLineReady")
    expect(view).toContain("markProductionOrderLineReady")
    expect(view).toContain("generateProductionOrderLineTasks")
    expect(view).toContain("shipProductionOrderLine")
  })

  it("keeps production order actions disabled for read-only production access", () => {
    expect(view).toContain("canActInModule")
    expect(view).toContain("canUseProductionActions")
    expect(view).toContain(':disabled="!canUseProductionActions"')
    expect(view).toContain(":disabled=\"!canUseProductionActions || !canCreateLineTasks(line)\"")
    expect(view).toContain(":disabled=\"!canUseProductionActions || task.status === 'done'\"")
  })

  it("does not refresh the ready preview on quantity blur before the submit click", () => {
    expect(view).toContain("await refreshReadyPreview()")
    expect(view).not.toContain('@blur="refreshReadyPreview"')
  })

  it("keeps order line status badges in sync after line and task actions", () => {
    expect(view).toContain("replaceOrderLine")
    expect(view).toContain("refreshOrder")
    expect(view).toContain("replaceOrderLine(updatedLine)")
    expect(view).toContain("await refreshOrder()")
  })

  it("places the order summary below the workflow and makes production lines full width", () => {
    const workflowIndex = view.indexOf('class="workflow-strip"')
    const summaryIndex = view.indexOf("order-summary-bar")
    const linesIndex = view.indexOf("production-lines-card")

    expect(summaryIndex).toBeGreaterThan(workflowIndex)
    expect(linesIndex).toBeGreaterThan(summaryIndex)
    expect(view).not.toContain('lg="4"')
    expect(view).not.toContain('lg="8"')
  })

  it("returns microelectronics orders back to the microelectronics page", () => {
    expect(view).toContain("backRoute")
    expect(view).toContain('"/dispatcher/microelectronics"')
    expect(view).toContain('"/dispatcher/production"')
    expect(view).toContain("@click=\"router.push(backRoute)\"")
  })

  it("shows a per-line stage indicator next to the line actions", () => {
    expect(view).toContain("lineWorkflowSteps(line)")
    expect(view).toContain("line-stage-strip")
    expect(view).toContain("line-stage--active")
    expect(view).toContain("line-stage--error")
    expect(view).toContain("mdi-lock-outline")
    expect(view).toContain("mdi-clipboard-check-outline")
    expect(view).toContain("mdi-check-circle-outline")
    expect(view).toContain("mdi-truck-delivery-outline")
  })

  it("colors reserve and task stages from their own workflow state", () => {
    const functionStart = view.indexOf("function lineWorkflowSteps")
    const functionEnd = view.indexOf("async function loadDetail", functionStart)
    const functionBody = view.slice(functionStart, functionEnd)
    const taskStateStart = view.indexOf("function lineTaskStageState")
    const taskStateEnd = view.indexOf("function lineWorkflowSteps", taskStateStart)
    const taskStateBody = view.slice(taskStateStart, taskStateEnd)

    expect(functionBody).toContain("reserveStageState")
    expect(functionBody).toContain("lineTaskStageState(line)")
    expect(taskStateBody).toContain('status === "paused"')
    expect(taskStateBody).toContain('status === "in_progress"')
    expect(taskStateBody).toContain('status === "done"')
    expect(functionBody).toContain('state: reserveStageState')
    expect(functionBody).toContain('state: taskStageState')
  })

  it("colors partial production and shipment stages as warning", () => {
    const functionStart = view.indexOf("function lineWorkflowSteps")
    const functionEnd = view.indexOf("async function loadDetail", functionStart)
    const functionBody = view.slice(functionStart, functionEnd)

    expect(functionBody).toContain("productionStageState")
    expect(functionBody).toContain("shipmentStageState")
    expect(functionBody).toContain("isQuantityComplete(line.produced_quantity, line.planned_quantity)")
    expect(functionBody).toContain("isQuantityPartial(line.produced_quantity, line.planned_quantity)")
    expect(functionBody).toContain("isQuantityComplete(line.shipped_quantity, line.planned_quantity)")
    expect(functionBody).toContain("isQuantityPartial(line.shipped_quantity, line.planned_quantity)")
    expect(functionBody).not.toContain("inProduction || hasTasks")
    expect(functionBody).not.toContain("ready\n        ? \"active\"")
    expect(view).toContain(".line-stage--warning")
  })

  it("opens a quantity dialog before marking a line ready", () => {
    expect(view).toContain("isReadyDialogOpen")
    expect(view).toContain("selectedReadyLine")
    expect(view).toContain("openReadyDialog(line)")
    expect(view).toContain("submitReadyLine")
    expect(view).toContain("refreshReadyPreview")
    expect(view).toContain("readyPreviewOperations")
    expect(view).toContain("Обновить расчет")
    expect(view).toContain("canReadyLine(line)")
    expect(view).toContain("readyQuantity.value = remainingProductionQuantity(line)")
    expect(view).toContain("markProductionOrderLineReady(line.id, {")
  })

  it("does not expose the standard ready action for microelectronics orders", () => {
    const functionStart = view.indexOf("function canReadyLine")
    const functionEnd = view.indexOf("function lineHasTasks", functionStart)
    const functionBody = view.slice(functionStart, functionEnd)

    expect(functionBody).toContain("!isMicroelectronicsOrder.value")
  })

  it("does not expose the standard reverse-ready action for microelectronics orders", () => {
    const functionStart = view.indexOf("function canReverseReadyLine")
    const functionEnd = view.indexOf("function lineHasOpenReservations", functionStart)
    const functionBody = view.slice(functionStart, functionEnd)

    expect(functionBody).toContain("!isMicroelectronicsOrder.value")
  })

  it("requires places count only when a customer order ready operation completes the order", () => {
    expect(view).toContain("readyPlacesCount")
    expect(view).toContain("readyOperationCompletesOrder")
    expect(view).toContain("readyPlacesCountRequired")
    expect(view).toContain("places_count: readyPlacesCountRequired.value ? Number(readyPlacesCount.value) : null")
    expect(view).toContain('v-if="readyPlacesCountRequired"')
    expect(view).toContain("Количество мест")
    expect(view).toContain(":disabled=\"!canUseProductionActions || isReadySaving || (readyPlacesCountRequired && !readyPlacesCount)\"")
  })

  it("opens a reserve preview dialog before reserving a line", () => {
    expect(view).toContain("isReservePreviewDialogOpen")
    expect(view).toContain("selectedReserveLine")
    expect(view).toContain("openReservePreview(line)")
    expect(view).toContain("submitReserveLine")
    expect(view).toContain("reservePreviewOperations")
    expect(view).toContain("Подтвердить резерв строки")
  })

  it("opens reverse dialogs with operation previews for reserve and ready actions", () => {
    expect(view).toContain("cancelProductionOrderLineReserve")
    expect(view).toContain("previewProductionOrderLineCancelReserve")
    expect(view).toContain("reverseProductionOrderLineReady")
    expect(view).toContain("previewProductionOrderLineReverseReady")
    expect(view).toContain("isCancelReserveDialogOpen")
    expect(view).toContain("cancelReservePreviewOperations")
    expect(view).toContain("isReverseReadyDialogOpen")
    expect(view).toContain("reverseReadyPreviewOperations")
    expect(view).toContain("Вы хотите отменить резерв?")
    expect(view).toContain("Вы хотите отменить выпуск?")
    expect(view).toContain("openCancelReserveDialog(line)")
    expect(view).toContain("openReverseReadyDialog(line)")
    expect(view).toContain("Number(remainingProductionQuantity(line)) <= 0")
    expect(view).toContain("reverse_transfer_from_gp")
    expect(view).toContain("reverse_transfer_to_source")
    expect(view).toContain("mdi-lock-off-outline")
    expect(view).toContain("mdi-close-circle-outline")
  })

  it("allows another ready operation after a partial shipment when production remains", () => {
    const functionStart = view.indexOf("function canReadyLine")
    const functionEnd = view.indexOf("function lineHasTasks", functionStart)
    const functionBody = view.slice(functionStart, functionEnd)

    expect(functionBody).toContain('line.status !== "shipped"')
    expect(functionBody).not.toContain('"partially_shipped"')
    expect(functionBody).toContain("remainingProductionQuantity(line)")
  })

  it("defaults shipment quantity from produced but unshipped quantity", () => {
    expect(view).toContain("shipmentQuantity.value = remainingShipmentQuantity(line)")
    expect(view).toContain("remainingShipmentQuantity")
    expect(view).toContain("selectedShipmentLine")
    expect(view).toContain("line.shipped_quantity")
  })

  it("shows order and line statuses as read-only badges", () => {
    const headerStart = view.indexOf("order-title-row")
    const headerEnd = view.indexOf("</div>", headerStart)
    const headerBlock = view.slice(headerStart, headerEnd)
    const summaryStart = view.indexOf("order-summary-bar")
    const summaryEnd = view.indexOf("</v-card>", summaryStart)
    const summaryBlock = view.slice(summaryStart, summaryEnd)
    const lineTableStart = view.indexOf("<status-chip :value=\"line.status\"")
    const lineTableEnd = view.indexOf("</v-card>", lineTableStart)
    const lineBlock = view.slice(lineTableStart, lineTableEnd)

    expect(headerBlock).toContain("<status-chip v-if=\"order\" :value=\"order.status\"")
    expect(summaryBlock).not.toContain("<status-chip v-if=\"order\" :value=\"order.status\"")
    expect(headerBlock).not.toContain("v-select")
    expect(lineBlock).toContain("<status-chip :value=\"line.status\"")
    expect(lineBlock).not.toContain("lineStatusOptions")
    expect(lineBlock).not.toContain("setLineStatus")
  })

  it("moves order actions into their blocks and opens order movement history from the header", () => {
    const headerStart = view.indexOf("detail-actions")
    const headerEnd = view.indexOf("</div>", headerStart)
    const headerActions = view.slice(headerStart, headerEnd)

    expect(headerActions).toContain("openHistoryDrawer")
    expect(headerActions).toContain("История")
    expect(headerActions).not.toContain("runAnalysis")
    expect(headerActions).not.toContain("createTasks")
    expect(view).toContain("listProductionOrderMovements")
    expect(view).toContain("listMicroelectronicsWipHistory")
    expect(view).toContain("isHistoryDrawerOpen")
    expect(view).toContain("HistoryDrawer")
    expect(view).toContain("ProductionOrderHistoryList")
    expect(view).not.toContain("isHistoryDialogOpen")
    expect(view).not.toContain("v-model=\"isHistoryDialogOpen\"")
    expect(view).toContain("orderMovements")
    expect(view).toContain("microelectronicsWipHistory")
    expect(view).toContain("class=\"card-title-row\"")
    expect(view).toContain("@click=\"runAnalysis\"")
    expect(view).toContain("@click=\"runActiveTaskAction\"")
    expect(view).toContain("void createTasks()")
    expect(view).toContain(":inventory-movements=\"orderMovements\"")
    expect(view).toContain(":wip-movements=\"microelectronicsWipHistory\"")
  })

  it("highlights the detail toolbar when the production order is due or overdue", () => {
    expect(view).toContain("productionDueState")
    expect(view).toContain("detailDueClass")
    expect(view).toContain(":class=\"detailDueClass\"")
    expect(view).toContain("production-detail--due-today")
    expect(view).toContain("production-detail--overdue")
  })

  it("opens the production order discussion from the header chat drawer", () => {
    const headerStart = view.indexOf("detail-actions")
    const headerEnd = view.indexOf("</div>", headerStart)
    const headerActions = view.slice(headerStart, headerEnd)

    expect(view).toContain("getObjectRoom")
    expect(view).toContain("productionOrderUnreadCount")
    expect(view).toContain("productionOrderUnreadBadge")
    expect(view).toContain("loadProductionOrderUnreadCount")
    expect(view).toContain("productionOrderUnreadCount.value = room.unread_count")
    expect(headerActions).toContain("openOrderDiscussion")
    expect(headerActions).toContain("mdi-message-text-outline")
    expect(headerActions).toContain("v-badge")
    expect(headerActions).toContain("productionOrderUnreadBadge")
    expect(headerActions).toContain("Чат")
    expect(view).toContain("isOrderDiscussionOpen")
    expect(view).toContain("<v-navigation-drawer")
    expect(view).toContain("v-model=\"isOrderDiscussionOpen\"")
    expect(view).toContain("location=\"right\"")
    expect(view).not.toContain(":scrim=\"false\"")
    expect(view).toContain("v-if=\"isOrderDiscussionOpen\"")
    expect(view).toContain("ObjectDiscussion")
    expect(view).toContain('target-type="production_order"')
    expect(view).toContain(":target-id=\"order.id\"")
    expect(view).toContain('title="Обсуждение заказа"')
    expect(view).not.toContain("order-discussion-card")
  })

  it("renders a compact microelectronics summary for microelectronics orders", () => {
    expect(view).toContain("isMicroelectronicsOrder")
    expect(view).toContain('order.value?.production_area === "microelectronics"')
    expect(view).toContain('v-if="isMicroelectronicsOrder"')
    expect(view).toContain("microelectronicsSummaryRows")
    expect(view).toContain("Ревизия платы")
    expect(view).toContain("Версия прошивки")
    expect(view).toContain("Плановое количество")
    expect(view).toContain("SMT")
    expect(view).toContain("Ручная сборка")
    expect(view).toContain("Прошивка")
    expect(view).toContain("ОТК")
    expect(view).toContain("Доработка")
    expect(view).toContain("Итоговый брак")
    expect(view).toContain("Принято")
    expect(view).toContain("Заметки")
    expect(view).not.toContain("Готово на склад")
    expect(view).toContain("currentOrder.pcb_revision")
    expect(view).toContain("currentOrder.firmware_version")
    expect(view).toContain("currentOrder.defect_notes")
  })

  it("uses microelectronics-specific summary rows and production line columns", () => {
    expect(view).toContain("microelectronicsSummaryRows")
    expect(view).toContain("microelectronicsLineHeaders")
    expect(view).toContain("<v-table v-else density=\"compact\">")

    const summaryStart = view.indexOf("microelectronics-summary-card")
    const summaryEnd = view.indexOf("production-lines-card", summaryStart)
    const summaryBlock = view.slice(summaryStart, summaryEnd)
    expect(summaryBlock).toContain("microelectronics-summary-row")
    expect(summaryBlock).toContain("microelectronics-summary-row--notes")

    const lineTableStart = view.indexOf("production-lines-card")
    const lineTableEnd = view.indexOf("</v-table>", lineTableStart)
    const lineTable = view.slice(lineTableStart, lineTableEnd)
    expect(lineTable).toContain("microelectronicsLineHeaders")
    expect(lineTable).toContain("line.item_name")
    expect(lineTable).toContain("formatQuantity(line.planned_quantity)")
    expect(lineTable).not.toContain("formatMoney(line.unit_cost)")
    expect(lineTable).not.toContain("formatMoney(line.sale_price)")
    expect(lineTable).not.toContain("formatProfitability(line.profitability_percent)")
    expect(lineTable).not.toContain("line.shipped_quantity")
    expect(lineTable).not.toContain("<status-chip :value=\"line.status\"")
  })
})
