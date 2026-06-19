<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue"
import { useRouter } from "vue-router"

import {
  deleteProductionOrder,
  deleteProductionOrderFile,
  getProductionOrderMaterialRequirements,
  getProductionOrder,
  listMicroelectronicsDefects,
  listMicroelectronicsTags,
  listMicroelectronicsWipHistory,
  listProductionOrderFiles,
  listProductionOrdersPage,
  receiveMicroelectronicsReadyQuantity,
  scrapMicroelectronicsQuantity,
  startMicroelectronicsBatch,
  transferMicroelectronicsWip,
  uploadProductionOrderFiles,
  type MicroelectronicsActiveStage,
  type AvailabilityReport,
  type AvailabilityRequirement,
  type MicroelectronicsDefectReportRow,
  type MicroelectronicsStage,
  type MicroelectronicsStartStage,
  type MicroelectronicsTag,
  type MicroelectronicsWipMovement,
  type ProductionOrder,
  type ProductionOrderSummary,
} from "@/api/production"
import { listEmployees, type Employee } from "@/api/accounts"
import { listProductionOrderMovements, type InventoryMovement } from "@/api/inventory"
import type { FileAttachment } from "@/api/purchasing"
import DataTableShell from "@/components/DataTableShell.vue"
import DetailDrawer from "@/components/DetailDrawer.vue"
import EmptyState from "@/components/EmptyState.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import ObjectDiscussion from "@/components/ObjectDiscussion.vue"
import PageHeader from "@/components/PageHeader.vue"
import ProductionOrderHistoryList from "@/components/ProductionOrderHistoryList.vue"
import { canActInModule, moduleActionScope } from "@/router/access"
import { useAuthStore } from "@/stores/auth"
import { useToastStore } from "@/stores/toasts"
import { selectInputText } from "@/utils/formInputs"
import { formatQuantity } from "@/utils/formatters"
import { userDisplayName } from "@/utils/users"

type StageColumn = {
  key: MicroelectronicsStage
  title: string
}
type BoardStage = MicroelectronicsStage | "stock"
type BoardColumn = {
  key: BoardStage
  title: string
}
type MatrixProductRow = {
  key: string
  itemName: string
  orders: ProductionOrderSummary[]
}
type ActionMode = "start" | "transfer" | "receive" | "scrap"
type DetailDrawerTab = "info" | "materials" | "manage" | "files" | "history" | "chat"
type MaterialRequirementRow = AvailabilityRequirement & {
  line_id: number
  line_no: number
}

const router = useRouter()
const auth = useAuthStore()
const toasts = useToastStore()
const activeTab = ref("board")
const showOnlyMine = ref(false)
const orders = ref<ProductionOrderSummary[]>([])
const employees = ref<Employee[]>([])
const microelectronicsTags = ref<MicroelectronicsTag[]>([])
const defectRows = ref<MicroelectronicsDefectReportRow[]>([])
const hasLoadedDefects = ref(false)
const isLoading = ref(false)
const isDefectsLoading = ref(false)
const isActionSaving = ref(false)
const isDeleteSaving = ref(false)
const isDetailDrawerOpen = ref(false)
const isOrderDetailLoading = ref(false)
const isHistoryLoading = ref(false)
const isMaterialsLoading = ref(false)
const isFileSaving = ref(false)
const errorMessage = ref("")
const defectsErrorMessage = ref("")
const isDeleteDialogOpen = ref(false)
const detailDrawerTab = ref<DetailDrawerTab>("info")
const selectedOrder = ref<ProductionOrderSummary | null>(null)
const selectedOrderDetail = ref<ProductionOrder | null>(null)
const pendingDeleteOrder = ref<ProductionOrderSummary | null>(null)
const wipHistory = ref<MicroelectronicsWipMovement[]>([])
const inventoryMovements = ref<InventoryMovement[]>([])
const materialReport = ref<AvailabilityReport | null>(null)
const orderFiles = ref<FileAttachment[]>([])
const orderFilesInput = ref<File[]>([])
const deletingFileIds = ref<number[]>([])
const matrixExpandedProductKeys = ref<Set<string>>(new Set())
const actionMode = ref<ActionMode>("start")
const actionSourceStage = ref<MicroelectronicsActiveStage>("smt")
const actionTargetStage = ref<MicroelectronicsActiveStage | MicroelectronicsStartStage>("smt")
const quantity = ref("1.000")
const comment = ref("")
const scrapReason = ref("")
const selectedAssignees = ref<number[]>([])

const stageColumns: StageColumn[] = [
  { key: "plan", title: "План" },
  { key: "smt", title: "SMT" },
  { key: "manual_assembly", title: "Ручная сборка" },
  { key: "flashing", title: "Прошивка" },
  { key: "qc", title: "ОТК" },
  { key: "ready_for_stock", title: "Готово на склад" },
  { key: "rework", title: "Доработка" },
]
const boardColumns: BoardColumn[] = [
  ...stageColumns,
  { key: "stock", title: "Оприходовано" },
]
const matrixColumns: StageColumn[] = [
  ...stageColumns,
  { key: "scrap", title: "Брак" },
]
const matrixColumnShortTitles: Record<MicroelectronicsStage, string> = {
  plan: "План",
  smt: "SMT",
  manual_assembly: "Ручн.",
  flashing: "Прош.",
  qc: "ОТК",
  ready_for_stock: "Готово",
  rework: "Дораб.",
  scrap: "Брак",
}
const startStageOptions = stageColumns
  .filter((column): column is StageColumn & { key: MicroelectronicsStartStage } =>
    ["smt", "manual_assembly", "flashing", "qc"].includes(column.key),
  )
  .map(toStageOption)
const activeStageOptions = stageColumns
  .filter((column): column is StageColumn & { key: MicroelectronicsActiveStage } => column.key !== "plan")
  .map(toStageOption)
const pageSize = 100

const microelectronicsActionScope = computed(() => moduleActionScope(auth.moduleAccess, "microelectronics"))
const canUseMicroelectronicsActions = computed(() => canActInModule(auth.moduleAccess, "microelectronics"))
const visibleOrders = computed(() =>
  showOnlyMine.value ? orders.value.filter(isOrderRelatedToCurrentUser) : orders.value,
)
const totalOrders = computed(() => visibleOrders.value.length)
const selectedOrderForDisplay = computed(() => selectedOrderDetail.value ?? selectedOrder.value)
const selectedOrderLine = computed(() => selectedOrderDetail.value?.lines[0] ?? null)
const materialRequirementRows = computed<MaterialRequirementRow[]>(() => {
  const report = materialReport.value
  if (!report) return []
  const detailLines = selectedOrderDetail.value?.lines ?? []
  return report.lines.flatMap((line) => {
    const orderLine = detailLines.find((row) => row.id === line.line_id)
    return line.required
      .filter((requirement) => requirement.item_type === "material")
      .map((requirement) => ({
        ...requirement,
        line_id: line.line_id,
        line_no: orderLine?.line_no ?? line.line_id,
      }))
  })
})
const materialRequirementsSummary = computed(() => {
  const rows = materialRequirementRows.value
  const reservedRows = rows.filter((row) => Number(row.reserved_for_order_quantity) > 0).length
  const shortageRows = rows.filter((row) => Number(row.remaining_shortage_quantity) > 0).length
  return {
    totalRows: rows.length,
    reservedRows,
    shortageRows,
  }
})
const canManageSelectedOrder = computed(() =>
  selectedOrderForDisplay.value ? canManageMicroelectronicsOrder(selectedOrderForDisplay.value) : false,
)
const canSubmitSelectedAction = computed(() =>
  selectedOrder.value ? canUseMicroelectronicsAction(selectedOrder.value, actionMode.value, actionSourceStage.value) : false,
)
const boardHasBatches = computed(() =>
  boardColumns.some((column) => stageBoardRows(column.key).length > 0),
)
const matrixProductRows = computed<MatrixProductRow[]>(() => {
  const rows = new Map<string, MatrixProductRow>()
  for (const order of visibleOrders.value) {
    const itemName = batchNomenclatureName(order)
    const key = itemName || `order-${order.id}`
    const row = rows.get(key)
    if (row) {
      row.orders.push(order)
    } else {
      rows.set(key, { key, itemName: itemName || "-", orders: [order] })
    }
  }
  return [...rows.values()]
})
const defectsButtonLabel = computed(() =>
  defectRows.value.length ? `Дефекты и доработка (${defectRows.value.length})` : "Дефекты и доработка",
)
const employeeOptions = computed(() =>
  employees.value
    .filter((employee) => employee.roles.includes("employee"))
    .map((employee) => ({
      title: userDisplayName(employee),
      value: employee.id,
      subtitle: employee.username,
    })),
)
const actionTitle = computed(() => {
  const titles: Record<ActionMode, string> = {
    start: "Запустить партию",
    transfer: "Перевести НЗП",
    receive: "Принять готовое",
    scrap: "Списать в брак",
  }
  return titles[actionMode.value]
})
const requiresTransferComment = computed(() =>
  actionMode.value === "transfer" && actionTargetStage.value === "rework",
)
const commentRules = computed(() =>
  requiresTransferComment.value ? [(value: string) => Boolean(value?.trim()) || "Укажите причину перевода в доработку"] : [],
)
const shouldReloadDefectsAfterMutation = computed(() =>
  hasLoadedDefects.value
  && (actionMode.value === "scrap" || (actionMode.value === "transfer" && actionTargetStage.value === "rework")),
)
const selectedOrderTags = computed(() => {
  const order = selectedOrderForDisplay.value
  if (!order) return []
  return order.microelectronics_tags
    .map((tagId) => microelectronicsTags.value.find((tag) => tag.id === tagId))
    .filter(Boolean) as MicroelectronicsTag[]
})
const canSubmitAction = computed(() => {
  if (!selectedOrder.value) return false
  const hasAssignees = selectedAssignees.value.length > 0
  if (actionMode.value === "start") return Boolean(actionTargetStage.value && hasAssignees)
  if (actionMode.value === "scrap") return Boolean(actionSourceStage.value && quantity.value && scrapReason.value.trim())
  if (actionMode.value === "receive") return Boolean(quantity.value)
  return Boolean(
    actionSourceStage.value
    && actionTargetStage.value
    && quantity.value
    && actionSourceStage.value !== actionTargetStage.value
    && selectedAssignees.value.length > 0
    && (!requiresTransferComment.value || comment.value.trim()),
  )
})

function toStageOption(column: StageColumn) {
  return {
    title: column.title,
    value: column.key,
  }
}

function stageTitle(stage: MicroelectronicsStage | "stock") {
  return matrixColumns.find((column) => column.key === stage)?.title ?? stage
}

function matrixColumnShortTitle(column: StageColumn) {
  return matrixColumnShortTitles[column.key]
}

function matrixColumnFullTitle(column: StageColumn) {
  return column.title
}

function numericQuantity(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") return 0
  const numberValue = Number(value)
  return Number.isFinite(numberValue) ? numberValue : 0
}

function explicitStageQuantity(order: ProductionOrderSummary, stage: MicroelectronicsStage) {
  return numericQuantity(order.wip_balances?.[stage])
}

function hasExplicitStageBalance(order: ProductionOrderSummary, stage: MicroelectronicsStage) {
  return Object.prototype.hasOwnProperty.call(order.wip_balances ?? {}, stage)
}

function stageQuantity(order: ProductionOrderSummary, stage: MicroelectronicsStage) {
  const explicitQuantity = explicitStageQuantity(order, stage)
  if (hasExplicitStageBalance(order, stage)) return explicitQuantity
  if (stage !== "plan") return explicitQuantity
  const planned = numericQuantity(order.planned_quantity_total)
  const accounted = matrixColumns
    .filter((column) => column.key !== "plan")
    .reduce((total, column) => total + explicitStageQuantity(order, column.key), 0)
  return Math.max(planned - accounted, 0)
}

function boardStageQuantity(order: ProductionOrderSummary, stage: BoardStage) {
  if (stage === "stock") return numericQuantity(order.produced_quantity_total)
  return stageQuantity(order, stage)
}

function matrixProductStageQuantity(row: MatrixProductRow, stage: MicroelectronicsStage) {
  return row.orders.reduce((total, order) => total + stageQuantity(order, stage), 0)
}

function matrixProductProducedQuantity(row: MatrixProductRow) {
  return row.orders.reduce((total, order) => total + numericQuantity(order.produced_quantity_total), 0)
}

function toggleMatrixProductRow(key: string) {
  const expandedKeys = new Set(matrixExpandedProductKeys.value)
  if (expandedKeys.has(key)) {
    expandedKeys.delete(key)
  } else {
    expandedKeys.add(key)
  }
  matrixExpandedProductKeys.value = expandedKeys
}

function stageAssigneeLabels(order: ProductionOrderSummary, stage: BoardStage) {
  if (stage === "stock") return ["Оприходовано на склад"]
  const seen = new Set<number>()
  const labels = (order.wip_assignments?.[stage] ?? [])
    .flatMap((assignment) => assignment.assignees)
    .filter((assignee) => {
      if (seen.has(assignee.id)) return false
      seen.add(assignee.id)
      return true
    })
    .map((assignee) => assignee.full_name || assignee.username)
  return labels.length ? labels : ["Не назначен"]
}

function batchNomenclatureName(order: ProductionOrderSummary) {
  return order.primary_item_name || order.number
}

function batchQuantityLabel(quantity: number, order: ProductionOrderSummary) {
  const unitSymbol = order.primary_unit_symbol?.trim()
  return unitSymbol ? `${formatQuantity(quantity)} ${unitSymbol}` : formatQuantity(quantity)
}

function microelectronicsTagRows(row: { order: ProductionOrderSummary }) {
  return row.order.microelectronics_tags
    .map((tagId) => microelectronicsTags.value.find((tag) => tag.id === tagId))
    .filter(Boolean) as MicroelectronicsTag[]
}

function isOrderRelatedToCurrentUser(order: ProductionOrderSummary) {
  const currentUserId = auth.currentUser?.id
  if (!currentUserId) return false
  const assignments = Object.values(order.wip_assignments ?? {}).flat()
  if (!assignments.length) return false
  return assignments.some((assignment) =>
    assignment.assignees.some((assignee) => assignee.id === currentUserId),
  )
}

function materialReserveBadge(order: ProductionOrderSummary | ProductionOrder) {
  if (order.has_open_material_reservations) {
    return {
      text: `Материалы в резерве: ${order.open_material_reservations_count}`,
      color: "success",
      icon: "mdi-lock-check-outline",
    }
  }
  const planned = numericQuantity(order.planned_quantity_total)
  const inPlan = stageQuantity(order, "plan")
  const hasStarted = planned > 0 && inPlan < planned
  if (hasStarted) {
    return {
      text: "Резерв не найден",
      color: "warning",
      icon: "mdi-alert-outline",
    }
  }
  return {
    text: "Резерв после запуска",
    color: "default",
    icon: "mdi-lock-clock-outline",
  }
}

function isUserAssignedToStage(order: ProductionOrderSummary, stage: BoardStage | MicroelectronicsStage) {
  const currentUserId = auth.currentUser?.id
  if (!currentUserId || stage === "stock" || stage === "plan") return false
  return (order.wip_assignments?.[stage] ?? []).some((assignment) =>
    assignment.assignees.some((assignee) => assignee.id === currentUserId),
  )
}

function canManageMicroelectronicsOrder(order: ProductionOrderSummary) {
  if (microelectronicsActionScope.value === "all") return true
  if (microelectronicsActionScope.value === "own") return isOrderRelatedToCurrentUser(order)
  return false
}

function canUseMicroelectronicsAction(order: ProductionOrderSummary, mode: ActionMode, stage: BoardStage | MicroelectronicsStage) {
  if (mode === "start") {
    return microelectronicsActionScope.value === "all" && stageQuantity(order, "plan") > 0
  }
  if (mode === "receive") {
    return microelectronicsActionScope.value === "all" && stageQuantity(order, "ready_for_stock") > 0
  }
  if (stage === "stock" || stage === "plan") return false
  if (stageQuantity(order, stage) <= 0) return false
  if (mode === "scrap") {
    return microelectronicsActionScope.value === "all"
  }
  if (microelectronicsActionScope.value === "all") return true
  if (microelectronicsActionScope.value !== "own") return false
  return isUserAssignedToStage(order, stage)
}

function stageBoardRows(stage: BoardStage) {
  return visibleOrders.value
    .map((order) => ({
      order,
      quantity: boardStageQuantity(order, stage),
    }))
    .filter((row) => row.quantity > 0)
}

function defaultSourceStage(order: ProductionOrderSummary): MicroelectronicsActiveStage {
  return (activeStageOptions.find((option) =>
    stageQuantity(order, option.value as MicroelectronicsStage) > 0,
  )?.value ?? "smt") as MicroelectronicsActiveStage
}

function defaultTargetStage(stage: MicroelectronicsActiveStage): MicroelectronicsActiveStage {
  const flow: Record<MicroelectronicsActiveStage, MicroelectronicsActiveStage> = {
    smt: "manual_assembly",
    manual_assembly: "flashing",
    flashing: "qc",
    qc: "ready_for_stock",
    ready_for_stock: "rework",
    rework: "qc",
  }
  return flow[stage]
}

function defaultActionMode(order: ProductionOrderSummary): ActionMode {
  const sourceStage = defaultSourceStage(order)
  if (canUseMicroelectronicsAction(order, "transfer", sourceStage)) return "transfer"
  if (canUseMicroelectronicsAction(order, "receive", "ready_for_stock")) return "receive"
  if (canUseMicroelectronicsAction(order, "start", "plan")) return "start"
  if (canUseMicroelectronicsAction(order, "scrap", sourceStage)) return "scrap"
  return "transfer"
}

function errorDetail(error: unknown, fallback: string) {
  const data = (error as { response?: { data?: Record<string, unknown> } })?.response?.data
  if (!data) return fallback
  if (typeof data.detail === "string") return data.detail
  for (const value of Object.values(data)) {
    if (typeof value === "string") return value
    if (Array.isArray(value) && value.length > 0) return String(value[0])
  }
  return fallback
}

async function loadOrders() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const response = await listProductionOrdersPage({
      pageSize,
      productionArea: "microelectronics",
      ordering: "-created_at",
    })
    orders.value = response.results
  } catch {
    errorMessage.value = "Не удалось загрузить партии микроэлектроники."
  } finally {
    isLoading.value = false
  }
}

async function loadEmployees() {
  employees.value = await listEmployees({ moduleAction: "microelectronics" })
}

async function loadMicroelectronicsTags() {
  microelectronicsTags.value = await listMicroelectronicsTags()
}

async function loadDefects() {
  isDefectsLoading.value = true
  defectsErrorMessage.value = ""
  try {
    defectRows.value = await listMicroelectronicsDefects()
    hasLoadedDefects.value = true
  } catch {
    defectsErrorMessage.value = "Не удалось загрузить дефекты и доработки."
  } finally {
    isDefectsLoading.value = false
  }
}

async function loadSelectedOrderDetail(orderId: number) {
  isOrderDetailLoading.value = true
  try {
    const detail = await getProductionOrder(orderId)
    selectedOrder.value = detail
    selectedOrderDetail.value = detail
  } catch {
    toasts.error("Не удалось загрузить детали партии.")
  } finally {
    isOrderDetailLoading.value = false
  }
}

async function loadSelectedOrderFiles(orderId: number) {
  try {
    orderFiles.value = await listProductionOrderFiles(orderId)
  } catch {
    toasts.error("Не удалось загрузить файлы партии.")
  }
}

async function loadSelectedOrderHistory(orderId: number) {
  isHistoryLoading.value = true
  try {
    const [wipRows, movementRows] = await Promise.all([
      listMicroelectronicsWipHistory(orderId),
      listProductionOrderMovements(orderId),
    ])
    wipHistory.value = wipRows
    inventoryMovements.value = movementRows
  } catch {
    toasts.error("Не удалось загрузить историю партии.")
  } finally {
    isHistoryLoading.value = false
  }
}

async function loadSelectedOrderMaterials(orderId: number) {
  isMaterialsLoading.value = true
  try {
    materialReport.value = await getProductionOrderMaterialRequirements(orderId)
  } catch {
    toasts.error("Не удалось загрузить материалы партии.")
  } finally {
    isMaterialsLoading.value = false
  }
}

function openOrder(order: ProductionOrderSummary) {
  selectedOrder.value = order
  selectedOrderDetail.value = null
  wipHistory.value = []
  inventoryMovements.value = []
  materialReport.value = null
  orderFiles.value = []
  orderFilesInput.value = []
  actionMode.value = defaultActionMode(order)
  actionSourceStage.value = defaultSourceStage(order)
  actionTargetStage.value = actionMode.value === "start" ? "smt" : defaultTargetStage(actionSourceStage.value)
  quantity.value = formatQuantity(stageQuantity(order, actionSourceStage.value), "1.000").replace(/\s/g, "").replace(",", ".")
  if (quantity.value === "-" || quantity.value === "0") quantity.value = "1.000"
  comment.value = ""
  scrapReason.value = ""
  selectedAssignees.value = []
  detailDrawerTab.value = "info"
  isDetailDrawerOpen.value = true
  void loadSelectedOrderDetail(order.id)
  void loadSelectedOrderFiles(order.id)
}

function openMaterialsDrawer(order: ProductionOrderSummary) {
  openOrder(order)
  detailDrawerTab.value = "materials"
}

function closeDetailDrawer() {
  isDetailDrawerOpen.value = false
}

function openEditOrder() {
  if (microelectronicsActionScope.value !== "all") return
  const order = selectedOrderForDisplay.value
  if (!order) return
  router.push({ name: "dispatcher-production-edit", params: { id: order.id } })
}

function selectActionMode(mode: ActionMode | null) {
  const order = selectedOrderForDisplay.value
  if (!order || !mode) return
  if (!canUseMicroelectronicsAction(order, mode, actionSourceStage.value)) return
  openActionDrawer(order, mode)
}

function openActionDrawer(order: ProductionOrderSummary, mode: ActionMode, stage?: MicroelectronicsStage) {
  const firstStage = mode === "receive" ? "ready_for_stock" : stage && stage !== "plan" && stage !== "scrap"
    ? stage
    : defaultSourceStage(order)
  if (!canUseMicroelectronicsAction(order, mode, firstStage)) return
  selectedOrder.value = order
  if (selectedOrderDetail.value?.id !== order.id) {
    selectedOrderDetail.value = null
    void loadSelectedOrderDetail(order.id)
    void loadSelectedOrderFiles(order.id)
  }
  actionMode.value = mode
  actionSourceStage.value = firstStage as MicroelectronicsActiveStage
  actionTargetStage.value = mode === "start" ? "smt" : defaultTargetStage(actionSourceStage.value)
  quantity.value = formatQuantity(stageQuantity(order, actionSourceStage.value), "1.000").replace(/\s/g, "").replace(",", ".")
  if (quantity.value === "-" || quantity.value === "0") quantity.value = "1.000"
  comment.value = ""
  scrapReason.value = ""
  selectedAssignees.value = []
  detailDrawerTab.value = "manage"
  isDetailDrawerOpen.value = true
}

function requestDeleteOrder(order: ProductionOrderSummary) {
  if (microelectronicsActionScope.value !== "all") return
  pendingDeleteOrder.value = order
  isDeleteDialogOpen.value = true
}

async function confirmDeleteOrder() {
  if (!pendingDeleteOrder.value || microelectronicsActionScope.value !== "all") return
  isDeleteSaving.value = true
  errorMessage.value = ""
  try {
    await deleteProductionOrder(pendingDeleteOrder.value.id)
    toasts.success(`Партия ${pendingDeleteOrder.value.number} удалена.`)
    if (selectedOrder.value?.id === pendingDeleteOrder.value.id) {
      selectedOrder.value = null
      selectedOrderDetail.value = null
      isDetailDrawerOpen.value = false
    }
    pendingDeleteOrder.value = null
    isDeleteDialogOpen.value = false
    await loadOrders()
    if (hasLoadedDefects.value) await loadDefects()
  } catch {
    errorMessage.value = "Не удалось удалить партию микроэлектроники."
    toasts.error(errorMessage.value)
  } finally {
    isDeleteSaving.value = false
  }
}

async function submitAction() {
  if (!selectedOrder.value || !canSubmitAction.value || !canSubmitSelectedAction.value) return
  isActionSaving.value = true
  const shouldRefreshDefects = shouldReloadDefectsAfterMutation.value
  try {
    const orderId = selectedOrder.value.id
    let updatedOrder: ProductionOrder
    if (actionMode.value === "start") {
      updatedOrder = await startMicroelectronicsBatch(orderId, {
        target_stage: actionTargetStage.value as MicroelectronicsStartStage,
        comment: comment.value || undefined,
        assignees: selectedAssignees.value,
      })
    } else if (actionMode.value === "transfer") {
      updatedOrder = await transferMicroelectronicsWip(orderId, {
        source_stage: actionSourceStage.value,
        target_stage: actionTargetStage.value as MicroelectronicsActiveStage,
        quantity: quantity.value,
        comment: comment.value || undefined,
        assignees: selectedAssignees.value,
      })
    } else if (actionMode.value === "receive") {
      updatedOrder = await receiveMicroelectronicsReadyQuantity(orderId, {
        quantity: quantity.value,
        comment: comment.value || undefined,
      })
    } else {
      updatedOrder = await scrapMicroelectronicsQuantity(orderId, {
        source_stage: actionSourceStage.value,
        quantity: quantity.value,
        reason: scrapReason.value,
      })
    }
    selectedOrder.value = updatedOrder
    selectedOrderDetail.value = updatedOrder
    detailDrawerTab.value = "info"
    toasts.success("Операция по партии выполнена.")
    await loadOrders()
    if (materialReport.value) await loadSelectedOrderMaterials(orderId)
    if (wipHistory.value.length) await loadSelectedOrderHistory(orderId)
    if (shouldRefreshDefects) await loadDefects()
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось выполнить операцию по партии.")
  } finally {
    isActionSaving.value = false
  }
}

async function submitOrderFiles() {
  const order = selectedOrderForDisplay.value
  if (!order || !orderFilesInput.value.length || !canManageMicroelectronicsOrder(order)) return
  isFileSaving.value = true
  try {
    orderFiles.value = await uploadProductionOrderFiles(order.id, orderFilesInput.value)
    orderFilesInput.value = []
    toasts.success("Файлы партии загружены.")
  } catch {
    toasts.error("Не удалось загрузить файлы партии.")
  } finally {
    isFileSaving.value = false
  }
}

async function deleteOrderFile(file: FileAttachment) {
  const order = selectedOrderForDisplay.value
  if (!order || !canManageMicroelectronicsOrder(order)) return
  deletingFileIds.value = [...deletingFileIds.value, file.id]
  try {
    await deleteProductionOrderFile(order.id, file.id)
    orderFiles.value = orderFiles.value.filter((row) => row.id !== file.id)
  } catch {
    toasts.error("Не удалось удалить файл партии.")
  } finally {
    deletingFileIds.value = deletingFileIds.value.filter((id) => id !== file.id)
  }
}

watch(detailDrawerTab, (tab) => {
  const orderId = selectedOrderForDisplay.value?.id
  if (!orderId) return
  if (tab === "materials" && !materialReport.value) void loadSelectedOrderMaterials(orderId)
  if (tab === "history" && !wipHistory.value.length) void loadSelectedOrderHistory(orderId)
  if (tab === "files" && !orderFiles.value.length) void loadSelectedOrderFiles(orderId)
})

onMounted(() => {
  loadOrders()
  void loadEmployees()
  void loadMicroelectronicsTags()
})
</script>

<template>
  <section class="page-wrap microelectronics-view">
    <page-header title="Микроэлектроника">
      <template #actions>
        <v-btn
          variant="tonal"
          prepend-icon="mdi-alert-circle-outline"
          :loading="isDefectsLoading"
          @click="loadDefects"
        >
          {{ defectsButtonLabel }}
        </v-btn>
        <v-btn variant="tonal" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadOrders">
          Обновить
        </v-btn>
        <v-checkbox v-model="showOnlyMine" density="compact" hide-details label="Только мои" />
        <v-btn
          v-if="microelectronicsActionScope === 'all'"
          color="primary"
          prepend-icon="mdi-plus"
          @click="router.push({ name: 'dispatcher-production-new', query: { area: 'microelectronics' } })"
        >
          Новая партия
        </v-btn>
      </template>
    </page-header>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-3">
      {{ errorMessage }}
    </v-alert>
    <v-alert v-if="defectsErrorMessage" type="error" variant="tonal" density="compact" class="mb-3">
      {{ defectsErrorMessage }}
    </v-alert>

    <data-table-shell
      title="Партии"
      :count-text="`${totalOrders} партий`"
      :loading="isLoading && !visibleOrders.length"
      :empty="!boardHasBatches && activeTab === 'board'"
      empty-title="Партий в работе пока нет"
      empty-text="Создайте заказ на склад для микроэлектроники или обновите список."
    >
      <template #tabs>
        <v-tabs v-model="activeTab" density="comfortable" class="microelectronics-tabs">
          <v-tab value="board">Доска этапов</v-tab>
          <v-tab value="matrix">Матрица партий</v-tab>
        </v-tabs>
      </template>

      <div v-if="activeTab === 'board'" class="stage-board">
        <section v-for="column in boardColumns" :key="column.key" class="stage-column">
          <header class="stage-column__header board-column-header--operational">
            <span>{{ column.title }}</span>
            <strong>{{ stageBoardRows(column.key).length }}</strong>
          </header>
          <div class="stage-column__body">
            <article
              v-for="row in stageBoardRows(column.key)"
              :key="`${column.key}-${row.order.id}`"
              class="batch-tile"
            >
              <button type="button" class="batch-tile__main" @click="openOrder(row.order)">
                <span>{{ batchNomenclatureName(row.order) }}</span>
                <strong>{{ batchQuantityLabel(row.quantity, row.order) }}</strong>
                <small>{{ row.order.pcb_revision || row.order.firmware_version || row.order.customer_name || "-" }}</small>
              </button>
              <div v-if="microelectronicsTagRows(row).length" class="batch-tile__tags">
                <v-chip
                  v-for="tag in microelectronicsTagRows(row)"
                  :key="tag.id"
                  size="x-small"
                  variant="tonal"
                  :color="tag.color || 'primary'"
                >
                  {{ tag.name }}
                </v-chip>
              </div>
              <div class="batch-tile__actions">
                <v-tooltip :text="materialReserveBadge(row.order).text">
                  <template #activator="{ props }">
                    <v-btn
                      v-bind="props"
                      class="batch-tile__reserve"
                      :color="materialReserveBadge(row.order).color"
                      :icon="materialReserveBadge(row.order).icon"
                      size="x-small"
                      variant="text"
                      @click="openMaterialsDrawer(row.order)"
                    />
                  </template>
                </v-tooltip>
                <v-tooltip v-if="column.key === 'stock'" text="Открыть карточку партии">
                  <template #activator="{ props }">
                    <v-btn
                      v-bind="props"
                      icon="mdi-eye-outline"
                      size="x-small"
                      variant="text"
                      @click="openOrder(row.order)"
                    />
                  </template>
                </v-tooltip>
                <v-tooltip v-else text="Запустить партию">
                  <template #activator="{ props }">
                    <v-btn
                      v-if="canUseMicroelectronicsAction(row.order, 'start', column.key)"
                      v-bind="props"
                      icon="mdi-play"
                      size="x-small"
                      variant="text"
                      :disabled="column.key !== 'plan' || !canUseMicroelectronicsAction(row.order, 'start', column.key)"
                      @click="openActionDrawer(row.order, 'start', column.key)"
                    />
                  </template>
                </v-tooltip>
                <v-tooltip v-if="column.key !== 'stock'" text="Перевести НЗП">
                  <template #activator="{ props }">
                    <v-btn
                      v-if="canUseMicroelectronicsAction(row.order, 'transfer', column.key)"
                      v-bind="props"
                      icon="mdi-swap-horizontal"
                      size="x-small"
                      variant="text"
                      :disabled="column.key === 'plan' || !canUseMicroelectronicsAction(row.order, 'transfer', column.key)"
                      @click="openActionDrawer(row.order, 'transfer', column.key)"
                    />
                  </template>
                </v-tooltip>
                <v-tooltip v-if="column.key !== 'stock'" text="Принять готовое">
                  <template #activator="{ props }">
                    <v-btn
                      v-if="canUseMicroelectronicsAction(row.order, 'receive', column.key)"
                      v-bind="props"
                      icon="mdi-package-variant-closed-check"
                      size="x-small"
                      variant="text"
                      :disabled="column.key !== 'ready_for_stock' || !canUseMicroelectronicsAction(row.order, 'receive', column.key)"
                      @click="openActionDrawer(row.order, 'receive', column.key)"
                    />
                  </template>
                </v-tooltip>
                <v-tooltip v-if="column.key !== 'stock'" text="Списать в брак">
                  <template #activator="{ props }">
                    <v-btn
                      v-if="canUseMicroelectronicsAction(row.order, 'scrap', column.key)"
                      v-bind="props"
                      icon="mdi-delete-alert-outline"
                      size="x-small"
                      variant="text"
                      :disabled="column.key === 'plan' || !canUseMicroelectronicsAction(row.order, 'scrap', column.key)"
                      @click="openActionDrawer(row.order, 'scrap', column.key)"
                    />
                  </template>
                </v-tooltip>
              </div>
              <div class="batch-tile__assignees">{{ stageAssigneeLabels(row.order, column.key).join(", ") }}</div>
            </article>
            <span v-if="stageBoardRows(column.key).length === 0" class="stage-column__empty">Нет партий</span>
          </div>
        </section>
      </div>

      <div v-if="activeTab === 'matrix'" class="batch-matrix">
        <v-table density="compact" class="matrix-table">
          <colgroup>
            <col class="matrix-col--item">
            <col class="matrix-col--batches">
            <col v-for="column in matrixColumns" :key="`col-${column.key}`" class="matrix-col--quantity">
            <col class="matrix-col--quantity">
          </colgroup>
          <thead>
            <tr>
              <th>Изделие</th>
              <th>Партии</th>
              <th v-for="column in matrixColumns" :key="column.key" class="text-right">
                <v-tooltip :text="matrixColumnFullTitle(column)" location="top">
                  <template #activator="{ props }">
                    <span v-bind="props" class="matrix-column-label">{{ matrixColumnShortTitle(column) }}</span>
                  </template>
                </v-tooltip>
              </th>
              <th class="text-right">
                <v-tooltip text="Оприходовано" location="top">
                  <template #activator="{ props }">
                    <span v-bind="props" class="matrix-column-label">Оприх.</span>
                  </template>
                </v-tooltip>
              </th>
            </tr>
          </thead>
          <tbody>
            <template v-for="productRow in matrixProductRows" :key="productRow.key">
              <tr class="matrix-product-row">
                <td class="matrix-product-cell">
                  <v-btn
                    :icon="matrixExpandedProductKeys.has(productRow.key) ? 'mdi-chevron-down' : 'mdi-chevron-right'"
                    size="x-small"
                    variant="text"
                    :aria-label="matrixExpandedProductKeys.has(productRow.key) ? 'Свернуть партии' : 'Развернуть партии'"
                    @click="toggleMatrixProductRow(productRow.key)"
                  />
                  <strong class="matrix-product-title">{{ productRow.itemName }}</strong>
                </td>
                <td>{{ productRow.orders.length }} парт.</td>
                <td v-for="column in matrixColumns" :key="`${productRow.key}-${column.key}`" class="text-right">
                  {{ formatQuantity(matrixProductStageQuantity(productRow, column.key)) }}
                </td>
                <td class="text-right">{{ formatQuantity(matrixProductProducedQuantity(productRow)) }}</td>
              </tr>
              <template v-if="matrixExpandedProductKeys.has(productRow.key)">
                <tr v-for="order in productRow.orders" :key="`${productRow.key}-${order.id}`" class="matrix-party-row">
                  <td></td>
                  <td>
                    <span class="batch-link">
                      {{ order.number }}
                    </span>
                  </td>
                  <td v-for="column in matrixColumns" :key="`${order.id}-${column.key}`" class="text-right">
                    {{ formatQuantity(stageQuantity(order, column.key)) }}
                  </td>
                  <td class="text-right">{{ formatQuantity(order.produced_quantity_total) }}</td>
                </tr>
              </template>
            </template>
          </tbody>
        </v-table>
        <empty-state v-if="!isLoading && visibleOrders.length === 0" title="Партий пока нет" />
      </div>
    </data-table-shell>

    <div v-if="defectRows.length" class="defects-panel">
      <div class="defects-panel__title">
        <h2>Дефекты и доработка</h2>
        <v-btn variant="text" prepend-icon="mdi-refresh" :loading="isDefectsLoading" @click="loadDefects">
          Обновить
        </v-btn>
      </div>
      <v-table density="compact">
        <thead>
          <tr>
            <th>Партия</th>
            <th>Изделие</th>
            <th class="text-right">Доработка</th>
            <th class="text-right">Брак</th>
            <th>Последний дефект</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in defectRows" :key="`${row.order_id}-${row.order_line_id}`">
            <td>{{ row.order_number }}</td>
            <td>{{ row.item_name }}</td>
            <td class="text-right">{{ formatQuantity(row.rework_quantity) }}</td>
            <td class="text-right">{{ formatQuantity(row.scrap_quantity) }}</td>
            <td>{{ row.latest_defect_reason || "-" }}</td>
          </tr>
        </tbody>
      </v-table>
    </div>

    <DetailDrawer
      v-if="selectedOrderForDisplay"
      v-model="isDetailDrawerOpen"
      eyebrow="Партия микроэлектроники"
      :title="selectedOrderLine?.item_name || selectedOrderForDisplay.customer_name || 'Партия микроэлектроники'"
      :subtitle="selectedOrderForDisplay.number"
      width="760"
      :loading="isOrderDetailLoading"
      @close="closeDetailDrawer"
    >
      <template #meta>
        <v-chip size="small" color="primary" variant="tonal">
          {{ formatQuantity(stageQuantity(selectedOrderForDisplay, "plan")) }} в плане
        </v-chip>
        <v-chip
          size="small"
          variant="tonal"
          :color="materialReserveBadge(selectedOrderForDisplay).color"
          :prepend-icon="materialReserveBadge(selectedOrderForDisplay).icon"
        >
          {{ materialReserveBadge(selectedOrderForDisplay).text }}
        </v-chip>
        <v-chip
          v-for="tag in selectedOrderTags"
          :key="tag.id"
          size="small"
          variant="tonal"
          :color="tag.color || 'primary'"
        >
          {{ tag.name }}
        </v-chip>
        <span>{{ selectedOrderForDisplay.customer_name || "-" }}</span>
      </template>
      <template #actions>
        <v-btn v-if="microelectronicsActionScope === 'all'" prepend-icon="mdi-pencil" variant="tonal" @click="openEditOrder">Редактировать</v-btn>
      </template>
      <template #tabs>
        <v-tabs v-model="detailDrawerTab" density="comfortable">
          <v-tab value="info">Информация</v-tab>
          <v-tab value="materials">Материалы</v-tab>
          <v-tab value="manage">Управление</v-tab>
          <v-tab value="files">Файлы</v-tab>
          <v-tab value="history">История</v-tab>
          <v-tab value="chat">Чат</v-tab>
        </v-tabs>
      </template>

      <v-window v-model="detailDrawerTab">
          <v-window-item value="info">
            <div class="drawer-info-grid">
              <div>
                <span>Изделие</span>
                <strong>{{ selectedOrderLine?.item_name || "-" }}</strong>
              </div>
              <div>
                <span>Артикул</span>
                <strong>{{ selectedOrderLine?.item_sku || "-" }}</strong>
              </div>
              <div>
                <span>План</span>
                <strong>{{ formatQuantity(selectedOrderForDisplay.planned_quantity_total) }}</strong>
              </div>
              <div>
                <span>Принято</span>
                <strong>{{ formatQuantity(selectedOrderForDisplay.produced_quantity_total) }}</strong>
              </div>
              <div>
                <span>Ревизия PCB</span>
                <strong>{{ selectedOrderForDisplay.pcb_revision || "-" }}</strong>
              </div>
              <div>
                <span>Версия прошивки</span>
                <strong>{{ selectedOrderForDisplay.firmware_version || "-" }}</strong>
              </div>
            </div>

            <div class="drawer-info-grid stage-balance-grid">
              <div v-for="column in matrixColumns" :key="column.key">
                <span>{{ column.title }}</span>
                <strong>{{ formatQuantity(stageQuantity(selectedOrderForDisplay, column.key)) }}</strong>
              </div>
            </div>

            <div class="drawer-info-field drawer-info-field--wide">
              <span>Заметки</span>
              <p>{{ selectedOrderForDisplay.notes || "-" }}</p>
            </div>
            <div class="drawer-info-field drawer-info-field--wide">
              <span>Дефекты</span>
              <p>{{ selectedOrderForDisplay.defect_notes || "-" }}</p>
            </div>

            <div v-if="microelectronicsActionScope === 'all'" class="drawer-danger-zone">
              <div>
                <span>Удаление</span>
                <p>Удаляет партию вместе со строками и историей НЗП.</p>
              </div>
              <v-btn
                color="error"
                prepend-icon="mdi-delete-outline"
                variant="tonal"
                @click="requestDeleteOrder(selectedOrderForDisplay)"
              >
                Удалить партию
              </v-btn>
            </div>
          </v-window-item>

          <v-window-item value="materials">
            <div class="materials-panel">
              <v-progress-linear v-if="isMaterialsLoading" indeterminate color="primary" />
              <div v-else-if="materialRequirementRows.length">
                <div class="drawer-info-grid materials-summary-grid">
                  <div>
                    <span>Материалов</span>
                    <strong>{{ materialRequirementsSummary.totalRows }}</strong>
                  </div>
                  <div>
                    <span>С резервом</span>
                    <strong>{{ materialRequirementsSummary.reservedRows }}</strong>
                  </div>
                  <div>
                    <span>К обеспечению</span>
                    <strong>{{ materialRequirementsSummary.shortageRows }}</strong>
                  </div>
                </div>
                <v-table class="materials-table" density="compact">
                  <thead>
                    <tr>
                      <th>Материал</th>
                      <th>Склад</th>
                      <th class="text-right">Нужно</th>
                      <th class="text-right">В резерве</th>
                      <th class="text-right">Дефицит</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="row in materialRequirementRows" :key="`${row.line_id}-${row.item_id}-${row.supply_warehouse_id}`">
                      <td>
                        <strong>{{ row.item_name }}</strong>
                        <span>{{ row.item_sku }}</span>
                      </td>
                      <td>{{ row.supply_warehouse_code }}</td>
                      <td class="text-right">{{ formatQuantity(row.needed_quantity) }}</td>
                      <td class="text-right text-primary">{{ formatQuantity(row.reserved_for_order_quantity) }}</td>
                      <td
                        class="text-right"
                        :class="{ 'text-error': Number(row.remaining_shortage_quantity) > 0 }"
                      >
                        {{ formatQuantity(row.remaining_shortage_quantity) }}
                      </td>
                    </tr>
                  </tbody>
                </v-table>
              </div>
              <v-alert v-else type="info" variant="tonal">Материалов по спецификации нет.</v-alert>
            </div>
          </v-window-item>

          <v-window-item value="manage">
            <div class="manage-panel">
              <h3>{{ actionTitle }}</h3>
              <div class="action-mode-grid">
                <v-btn-toggle :model-value="actionMode" divided mandatory @update:model-value="selectActionMode">
                  <v-btn value="start" prepend-icon="mdi-play" :disabled="!canUseMicroelectronicsAction(selectedOrderForDisplay, 'start', 'plan')">Запуск</v-btn>
                  <v-btn value="transfer" prepend-icon="mdi-swap-horizontal" :disabled="!canUseMicroelectronicsAction(selectedOrderForDisplay, 'transfer', actionSourceStage)">Перевод</v-btn>
                  <v-btn value="receive" prepend-icon="mdi-package-variant-closed-check" :disabled="!canUseMicroelectronicsAction(selectedOrderForDisplay, 'receive', 'ready_for_stock')">Приемка</v-btn>
                  <v-btn value="scrap" prepend-icon="mdi-delete-alert-outline" :disabled="!canUseMicroelectronicsAction(selectedOrderForDisplay, 'scrap', actionSourceStage)">Брак</v-btn>
                </v-btn-toggle>
              </div>

              <v-select
                v-if="actionMode === 'start'"
                v-model="actionTargetStage"
                :items="startStageOptions"
                label="Целевой этап"
                hide-details
              />
              <template v-else>
                <v-select
                  v-if="actionMode !== 'receive'"
                  v-model="actionSourceStage"
                  :items="activeStageOptions"
                  label="Исходный этап"
                  hide-details
                />
                <v-select
                  v-if="actionMode === 'transfer'"
                  v-model="actionTargetStage"
                  :items="activeStageOptions"
                  label="Целевой этап"
                  hide-details
                />
                <v-text-field
                  v-model="quantity"
                  label="Количество"
                  type="number"
                  min="0.001"
                  step="0.001"
                  hide-details
                  @focus="selectInputText"
                />
              </template>
              <v-textarea
                v-if="actionMode !== 'scrap'"
                v-model="comment"
                :label="requiresTransferComment ? 'Комментарий (обязателен для доработки)' : 'Комментарий'"
                :rules="commentRules"
                rows="2"
                auto-grow
                hide-details="auto"
              />
              <v-select
                v-if="actionMode === 'start' || actionMode === 'transfer'"
                v-model="selectedAssignees"
                :items="employeeOptions"
                label="Ответственные"
                multiple
                chips
                closable-chips
                hide-details="auto"
              />
              <v-textarea
                v-else
                v-model="scrapReason"
                label="Причина брака"
                rows="2"
                auto-grow
                hide-details
              />

              <div class="drawer-balance">
                <span>Текущий этап: {{ stageTitle(actionSourceStage) }}</span>
                <strong>{{ formatQuantity(stageQuantity(selectedOrderForDisplay, actionSourceStage)) }}</strong>
              </div>

              <v-btn
                color="primary"
                block
                :loading="isActionSaving"
                :disabled="!canSubmitAction || !canSubmitSelectedAction"
                @click="submitAction"
              >
                Провести
              </v-btn>
            </div>
          </v-window-item>

          <v-window-item value="files">
            <div class="files-panel">
              <FileAttachmentList
                :can-delete="canManageSelectedOrder"
                :deleting-ids="deletingFileIds"
                :files="orderFiles"
                empty-text="Прикрепленных файлов по партии пока нет."
                @delete="deleteOrderFile"
              />
              <v-file-input
                v-model="orderFilesInput"
                density="compact"
                multiple
                prepend-icon="mdi-paperclip"
                label="Файлы партии"
                :disabled="!canManageSelectedOrder"
                hide-details
              />
              <v-btn
                variant="tonal"
                prepend-icon="mdi-upload-outline"
                :loading="isFileSaving"
                :disabled="!orderFilesInput.length || !canManageSelectedOrder"
                @click="submitOrderFiles"
              >
                Загрузить
              </v-btn>
            </div>
          </v-window-item>

          <v-window-item value="history">
            <div class="history-panel">
              <v-progress-linear v-if="isHistoryLoading" indeterminate color="primary" />
              <ProductionOrderHistoryList
                v-else-if="wipHistory.length || inventoryMovements.length"
                :inventory-movements="inventoryMovements"
                :wip-movements="wipHistory"
              />
              <v-alert v-else type="info" variant="tonal">История партии пока пуста.</v-alert>
            </div>
          </v-window-item>

          <v-window-item value="chat">
            <ObjectDiscussion
              v-if="detailDrawerTab === 'chat'"
              target-type="production_order"
              :target-id="selectedOrderForDisplay.id"
              title="Обсуждение партии"
            />
          </v-window-item>
      </v-window>
    </DetailDrawer>

    <v-dialog v-model="isDeleteDialogOpen" max-width="460">
      <v-card>
        <v-card-title>Удалить партию?</v-card-title>
        <v-card-text v-if="pendingDeleteOrder">
          Партия {{ pendingDeleteOrder.number }} будет удалена вместе со строками и историей НЗП.
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="isDeleteDialogOpen = false">Отмена</v-btn>
          <v-btn color="error" :loading="isDeleteSaving" @click="confirmDeleteOrder">Удалить</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.microelectronics-tabs {
  border-top: 1px solid var(--erp-border-subtle);
  padding: 0 16px;
}

.stage-board {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(8, minmax(150px, 1fr));
  min-height: 420px;
  overflow-x: auto;
  padding: 12px;
}

.stage-column {
  background: var(--erp-surface-muted);
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  display: grid;
  grid-template-rows: auto 1fr;
  min-width: 150px;
}

.stage-column header {
  align-items: center;
  border-bottom: 1px solid var(--erp-border-muted);
  display: flex;
  justify-content: space-between;
  min-height: 42px;
  padding: 9px 10px;
}

.stage-column header span {
  color: var(--erp-text-soft);
  font-size: 13px;
  font-weight: 700;
}

.stage-column header strong {
  color: var(--erp-link);
  font-size: 13px;
}

.stage-column__body {
  display: grid;
  align-content: start;
  gap: 8px;
  min-height: 300px;
  padding: 8px;
}

.stage-column__empty {
  color: var(--erp-text-subtle);
  font-size: 12px;
  padding: 6px 2px;
}

.batch-tile {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-control);
  border-radius: 6px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-height: 94px;
  padding: 8px;
}

.batch-tile__main {
  color: inherit;
  display: grid;
  gap: 2px;
  min-width: 0;
  text-align: left;
}

.batch-tile__main span {
  color: var(--erp-text-strong);
  font-size: 13px;
  font-weight: 400;
  overflow-wrap: anywhere;
}

.batch-tile__main strong {
  color: var(--erp-text-strong);
  font-size: 18px;
  font-weight: 400;
  line-height: 1.1;
}

.batch-tile__main small {
  color: var(--erp-text-muted);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-tile__actions {
  align-items: center;
  display: flex;
  gap: 2px;
  justify-content: flex-end;
  min-height: 28px;
}

.batch-tile__assignees {
  color: var(--erp-text-muted);
  font-size: 12px;
  line-height: 1.25;
  margin-top: auto;
  min-height: 15px;
  overflow-wrap: anywhere;
}

.batch-tile__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  min-height: 22px;
}

.batch-tile__reserve {
  flex: 0 0 auto;
}

.batch-matrix {
  overflow-x: auto;
}

.matrix-table {
  min-width: 1180px;
  table-layout: fixed;
}

.matrix-col--item {
  width: 280px;
}

.matrix-col--batches {
  width: 88px;
}

.matrix-col--quantity {
  width: 86px;
}

.matrix-column-label {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: bottom;
  white-space: nowrap;
}

.matrix-product-row {
  background: var(--erp-surface-muted);
}

.matrix-product-cell {
  align-items: center;
  display: flex;
  gap: 4px;
  min-width: 0;
}

.matrix-product-title {
  overflow-wrap: anywhere;
}

.matrix-party-row {
  color: var(--erp-text-medium);
}

.matrix-party-row td:first-child {
  border-right: 0;
}

.batch-link {
  color: var(--erp-link);
  font-weight: 700;
}

.defects-panel {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  margin-top: 12px;
}

.defects-panel__title {
  align-items: center;
  border-bottom: 1px solid var(--erp-border);
  display: flex;
  justify-content: space-between;
  padding: 10px 14px;
}

.defects-panel__title h2 {
  color: var(--erp-text-strong);
  font-size: 16px;
  margin: 0;
}

.microelectronics-drawer {
  display: grid;
  grid-template-rows: auto auto auto 1fr;
  min-height: 100%;
}

.microelectronics-drawer__header {
  align-items: flex-start;
  border-bottom: 1px solid var(--erp-border);
  display: flex;
  gap: 16px;
  justify-content: space-between;
  padding: 18px 20px 14px;
}

.drawer-header-actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
}

.microelectronics-drawer__eyebrow {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.microelectronics-drawer__header h2 {
  color: var(--erp-text-strong);
  font-size: 22px;
  line-height: 1.2;
  margin: 4px 0 8px;
  overflow-wrap: anywhere;
}

.microelectronics-drawer__meta {
  align-items: center;
  color: var(--erp-text-muted);
  display: flex;
  flex-wrap: wrap;
  font-size: 13px;
  gap: 6px;
}

.microelectronics-drawer__content {
  min-height: 0;
  overflow-y: auto;
  padding: 16px 20px 22px;
}

.stage-balance-grid {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-top: 12px;
}

.manage-panel,
.materials-panel,
.files-panel,
.history-panel {
  display: grid;
  gap: 14px;
}

.materials-summary-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin-bottom: 12px;
}

.materials-table td:first-child {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.materials-table td:first-child strong,
.materials-table td:first-child span {
  overflow-wrap: anywhere;
}

.materials-table td:first-child span {
  color: var(--erp-text-muted);
  font-size: 12px;
}

.manage-panel h3 {
  color: var(--erp-text-strong);
  font-size: 16px;
  margin: 0;
}

.action-mode-grid {
  overflow-x: auto;
}

.drawer-content {
  display: grid;
  gap: 16px;
  padding: 18px;
}

.drawer-header {
  align-items: flex-start;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.drawer-header span {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.drawer-header h2 {
  color: var(--erp-text-strong);
  font-size: 20px;
  line-height: 1.2;
  margin: 4px 0 2px;
}

.drawer-header p {
  color: var(--erp-text-medium);
  margin: 0;
}

.drawer-balance {
  align-items: center;
  background: var(--erp-surface-subtle);
  border: 1px solid var(--erp-border-muted);
  border-radius: 6px;
  display: flex;
  justify-content: space-between;
  min-height: 44px;
  padding: 10px 12px;
}

.drawer-balance span {
  color: var(--erp-text-muted);
  font-size: 13px;
}

.drawer-balance strong {
  color: var(--erp-text-strong);
  font-size: 16px;
}

@media (max-width: 1180px) {
  .stage-board {
    grid-template-columns: repeat(8, minmax(140px, 1fr));
  }
}

@media (max-width: 760px) {
  .microelectronics-detail-drawer {
    width: 100vw !important;
  }

  .microelectronics-drawer__header,
  .drawer-danger-zone {
    align-items: stretch;
    flex-direction: column;
  }

  .drawer-header-actions {
    justify-content: flex-start;
  }

  .stage-balance-grid {
    grid-template-columns: 1fr;
  }

  .materials-summary-grid {
    grid-template-columns: 1fr;
  }
}
</style>
