<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import {
  analyzeProductionOrder,
  cancelProductionOrderLineReserve,
  createSubProduction,
  generateProductionOrderLineTasks,
  generateProductionTasks,
  getProductionOrder,
  listMicroelectronicsWipHistory,
  listSubProductions,
  markProductionOrderLineReady,
  type AvailabilityReport,
  type MicroelectronicsWipMovement,
  type AvailabilityRequirement,
  type ProductionOrder,
  type ProductionOrderLine,
  type ProductionOrderSummary,
  type StockTransitionOperation,
  previewProductionOrderLineCancelReserve,
  previewProductionOrderLineReady,
  previewProductionOrderLineReserve,
  previewProductionOrderLineReverseReady,
  reserveProductionOrderLine,
  reverseProductionOrderLineReady,
  shipProductionOrderLine,
} from "@/api/production"
import { listEmployees, type Employee } from "@/api/accounts"
import {
  createBalanceAdjustment,
  createStockReceipt,
  listProductionOrderMovements,
  type InventoryMovement,
} from "@/api/inventory"
import { getObjectRoom, listRoomsPage } from "@/api/messaging"
import {
  createSoftwareDevelopmentTask,
  deleteSoftwareDevelopmentTaskFile,
  listProductionTasks,
  listSoftwareDevelopmentTaskFiles,
  listSoftwareDevelopmentTasks,
  updateProductionTask,
  updateSoftwareDevelopmentTask,
  uploadSoftwareDevelopmentTaskFiles,
  type ProductionTask,
  type SoftwareDevelopmentTask,
  type SoftwareDevelopmentTaskPayload,
} from "@/api/tasks"
import type { FileAttachment } from "@/api/purchasing"
import EmptyState from "@/components/EmptyState.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import HistoryDrawer from "@/components/HistoryDrawer.vue"
import ObjectDiscussion from "@/components/ObjectDiscussion.vue"
import ProductionOrderHistoryList from "@/components/ProductionOrderHistoryList.vue"
import StatusChip from "@/components/StatusChip.vue"
import { canActInModule } from "@/router/access"
import { useAuthStore } from "@/stores/auth"
import { useToastStore } from "@/stores/toasts"
import { selectInputText } from "@/utils/formInputs"
import { formatMoney, formatQuantity, formatSignedQuantity } from "@/utils/formatters"
import { userDisplayName, userDisplayNameFromFields } from "@/utils/users"
import {
  canCreateProduction as canCreateProductionForRequirement,
  canReceiveStock,
  quantityAfterRequirement,
  shouldCreateSpecification,
  suggestedProductionQuantityLabel,
} from "./productionDeficitActions"
import {
  displayAvailabilityStatus,
  productionAvailabilityColor,
  productionAvailabilityLabel,
} from "./productionAvailability"
import { groupAnalysisRequirementRows, type AnalysisRequirementRow } from "./productionAnalysisRows"
import {
  getReadinessCounter,
  getReadinessPresentation,
} from "./productionReadiness"
import { productionDueState } from "./productionDue"
import {
  buildSubProductionPayload,
  suggestedSubProductionQuantity,
  type SubProductionRequirementRow,
} from "./subProductionDialogState"

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const toasts = useToastStore()
const orderId = computed(() => Number(route.params.id))

type TaskGroup = "development" | "assembly" | "packaging"

const order = ref<ProductionOrder | null>(null)
const tasks = ref<ProductionTask[]>([])
const softwareTasks = ref<SoftwareDevelopmentTask[]>([])
const activeTaskGroup = ref<TaskGroup>("assembly")
const employees = ref<Employee[]>([])
const subProductions = ref<ProductionOrderSummary[]>([])
const analysis = ref<AvailabilityReport | null>(null)
const isLoading = ref(false)
const errorMessage = ref("")
const successMessage = ref("")
const isStockDialogOpen = ref(false)
const isStockSaving = ref(false)
const isProductionDialogOpen = ref(false)
const isProductionSaving = ref(false)
const isReservePreviewDialogOpen = ref(false)
const isReservePreviewLoading = ref(false)
const isReserveSaving = ref(false)
const isCancelReserveDialogOpen = ref(false)
const isCancelReservePreviewLoading = ref(false)
const isCancelReserveSaving = ref(false)
const isReadyDialogOpen = ref(false)
const isReadyPreviewLoading = ref(false)
const isReadySaving = ref(false)
const isReverseReadyDialogOpen = ref(false)
const isReverseReadyPreviewLoading = ref(false)
const isReverseReadySaving = ref(false)
const isShipmentDialogOpen = ref(false)
const isShipmentSaving = ref(false)
const isHistoryDrawerOpen = ref(false)
const isOrderDiscussionOpen = ref(false)
const isTaskDiscussionOpen = ref(false)
const isSoftwareTaskDrawerOpen = ref(false)
const isSoftwareTaskSaving = ref(false)
const isHistoryLoading = ref(false)
const isSubProductionsDialogOpen = ref(false)
const productionOrderUnreadCount = ref(0)
const taskDiscussionUnreadCounts = ref<Record<number, number>>({})
const orderMovements = ref<InventoryMovement[]>([])
const microelectronicsWipHistory = ref<MicroelectronicsWipMovement[]>([])
const selectedStockRequirement = ref<AnalysisRequirementRow | null>(null)
const selectedProductionRequirement = ref<SubProductionRequirementRow | null>(null)
const selectedTaskForDiscussion = ref<ProductionTask | null>(null)
const selectedSoftwareTask = ref<SoftwareDevelopmentTask | null>(null)
const selectedReserveLine = ref<ProductionOrderLine | null>(null)
const selectedReadyLine = ref<ProductionOrderLine | null>(null)
const selectedShipmentLine = ref<ProductionOrderLine | null>(null)
const stockActionMode = ref<"receipt" | "adjust">("receipt")
const stockQuantity = ref("")
const stockComment = ref("")
const productionQuantity = ref("")
const productionNotes = ref("")
const readyQuantity = ref("")
const readyPlacesCount = ref("")
const reservePreviewOperations = ref<StockTransitionOperation[]>([])
const cancelReservePreviewOperations = ref<StockTransitionOperation[]>([])
const readyPreviewOperations = ref<StockTransitionOperation[]>([])
const reverseReadyPreviewOperations = ref<StockTransitionOperation[]>([])
const shipmentQuantity = ref("")
const shipmentNotes = ref("")
const softwareTaskFiles = ref<FileAttachment[]>([])
const softwareTaskUploadFiles = ref<File[]>([])
const softwareTaskDeletingFileIds = ref<number[]>([])
const softwareTaskForm = ref<SoftwareDevelopmentTaskPayload>(emptySoftwareTaskForm())
const employeeOptions = computed(() =>
  employees.value.map((employee) => ({
    title: userDisplayName(employee),
    value: employee.id,
    subtitle: employee.username,
  })),
)
const softwareTaskLineOptions = computed(() => [
  { title: "Заказ целиком", value: null },
  ...(order.value?.lines ?? []).map((line) => ({
    title: `Строка ${line.line_no} · ${line.item_name}`,
    value: line.id,
  })),
])
let productionOrderUnreadTimer: number | null = null
let taskDiscussionUnreadTimer: number | null = null

const analysisRows = computed(() => groupAnalysisRequirementRows(analysis.value, order.value?.lines ?? []))
const finishedGoodsRows = computed(() =>
  (analysis.value?.lines ?? []).map((line) => {
    const orderLine = order.value?.lines.find((row) => row.id === line.line_id)
    return {
      line_id: line.line_id,
      line_no: orderLine?.line_no ?? line.line_id,
      item_name: orderLine ? orderLine.item_name : "-",
      planned_quantity: line.planned_quantity,
      on_hand_quantity: line.finished_good_on_hand_quantity,
      reserved_quantity: line.finished_good_reserved_quantity,
      available_quantity: line.finished_good_available_quantity,
      shortage_quantity: line.finished_good_shortage_quantity,
    }
  }),
)
const hasFinishedGoodsShortage = computed(() =>
  finishedGoodsRows.value.some((row) => Number(row.shortage_quantity) > 0),
)
const showAssemblyComponents = computed(() => Boolean(analysis.value) && hasFinishedGoodsShortage.value)
const showAssemblyActionColumn = computed(() => analysisRows.value.some((row) => hasAssemblyAction(row)))
const isToStockOrder = computed(() => order.value?.production_type === "to_stock")
const orderActionModule = computed(() => (order.value?.production_area === "microelectronics" ? "microelectronics" : "production"))
const canUseProductionActions = computed(() => canActInModule(auth.moduleAccess, orderActionModule.value))
const canCreateTasks = computed(() => canUseProductionActions.value && (order.value?.lines ?? []).some((line) => canCreateLineTasks(line)))
const taskKpis = computed(() => [
  {
    value: "development" as const,
    title: "Разработка",
    count: softwareTasks.value.length,
    done: countDoneTasks(softwareTasks.value),
    icon: "mdi-code-tags",
    tone: "info",
  },
  {
    value: "assembly" as const,
    title: "Сборка",
    count: tasks.value.length,
    done: countDoneTasks(tasks.value),
    icon: "mdi-clipboard-list-outline",
    tone: "brand",
  },
  {
    value: "packaging" as const,
    title: "Упаковка",
    count: 0,
    done: 0,
    icon: "mdi-package-variant-closed",
    tone: "warning",
  },
])
const activeTaskActionLabel = computed(() => {
  if (activeTaskGroup.value === "development") return "Создать разработку"
  if (activeTaskGroup.value === "assembly") return "Создать сборку"
  return "Упаковка позже"
})
const isActiveTaskActionDisabled = computed(() => {
  if (activeTaskGroup.value === "development") return !canUseProductionActions.value
  if (activeTaskGroup.value === "assembly") return !canUseProductionActions.value || !canCreateTasks.value
  return true
})
const readinessPresentation = computed(() =>
  getReadinessPresentation(order.value?.lines_readiness_status ?? "empty"),
)
const readinessCounter = computed(() =>
  getReadinessCounter({
    done: order.value?.lines_done_count ?? 0,
    total: order.value?.lines_total_count ?? 0,
  }),
)
const isMicroelectronicsOrder = computed(() => order.value?.production_area === "microelectronics")
const backRoute = computed(() => (isMicroelectronicsOrder.value ? "/dispatcher/microelectronics" : "/dispatcher/production"))
const microelectronicsSummaryRows = computed(() => {
  const currentOrder = order.value
  if (!currentOrder) return []
  return [
    [
      { title: "Плановое количество", value: formatQuantity(currentOrder.planned_quantity_total) },
      { title: "Ревизия платы", value: currentOrder.pcb_revision || "-" },
      { title: "Версия прошивки", value: currentOrder.firmware_version || "-" },
      { title: "Принято", value: formatQuantity(currentOrder.produced_quantity_total) },
      { title: "Итоговый брак", value: formatQuantity(currentOrder.wip_balances?.scrap) },
    ],
    [
      { title: "SMT", value: formatQuantity(currentOrder.wip_balances?.smt) },
      { title: "Ручная сборка", value: formatQuantity(currentOrder.wip_balances?.manual_assembly) },
      { title: "Прошивка", value: formatQuantity(currentOrder.wip_balances?.flashing) },
      { title: "ОТК", value: formatQuantity(currentOrder.wip_balances?.qc) },
      { title: "Доработка", value: formatQuantity(currentOrder.wip_balances?.rework) },
    ],
    [
      { title: "Заметки", value: currentOrder.defect_notes || currentOrder.notes || "-" },
    ],
  ]
})
const microelectronicsLineHeaders = [
  { key: "product", title: "Продукт" },
  { key: "quantity", title: "Количество" },
]
const productionOrderUnreadBadge = computed(() =>
  productionOrderUnreadCount.value > 99 ? "99+" : String(productionOrderUnreadCount.value),
)
const selectedTaskDiscussionSubtitle = computed(() => {
  if (!selectedTaskForDiscussion.value) return ""
  const task = selectedTaskForDiscussion.value
  const assignee = task.assignee || task.assignee_username
    ? ` · ${userDisplayNameFromFields(task.assignee_full_name, task.assignee_username)}`
    : ""
  return `Строка ${task.order_line_no} · ${task.operation_name}${assignee}`
})
const detailDueClass = computed(() => {
  const state = order.value ? productionDueState(order.value) : "none"
  return state === "none" ? "" : `production-detail--${state}`
})
const readyOperationCompletesOrder = computed(() => {
  if (!order.value || !selectedReadyLine.value) return false
  const selectedLine = selectedReadyLine.value
  const releaseQuantity = Number(readyQuantity.value)
  if (!Number.isFinite(releaseQuantity) || releaseQuantity <= 0) return false
  return order.value.lines.every((line) => {
    const producedQuantity = Number(line.produced_quantity)
    const plannedQuantity = Number(line.planned_quantity)
    const nextProducedQuantity = line.id === selectedLine.id
      ? producedQuantity + releaseQuantity
      : producedQuantity
    return plannedQuantity > 0 && nextProducedQuantity >= plannedQuantity
  })
})
const readyPlacesCountRequired = computed(() =>
  readyOperationCompletesOrder.value && order.value?.production_type === "to_order",
)
const workflowSteps = computed(() => {
  const rows = analysisRows.value
  const hasRequirements = rows.length > 0
  const hasOpenComponentShortage = showAssemblyComponents.value
    && rows.some((row) => Number(row.remaining_shortage_quantity ?? row.shortage_quantity) > 0)
  const hasOrderReserve = rows.some((row) => Number(row.reserved_for_order_quantity ?? "0") > 0)
  const finalDone = isToStockOrder.value
    ? order.value?.status === "ready"
    : order.value?.status === "shipped"
  const hasTasks = tasks.value.length > 0
  const allTasksDone = hasTasks && tasks.value.every((task) => task.status === "done")
  const anyTaskActive = tasks.value.some((task) => !["done", "cancelled"].includes(task.status))
  const finishedGoodsCovered = Boolean(analysis.value) && !hasFinishedGoodsShortage.value
  const reserveDone = finalDone || finishedGoodsCovered || (hasRequirements && !hasOpenComponentShortage && hasOrderReserve) || order.value?.status === "in_work"

  return [
    {
      title: "Анализ",
      state: analysis.value ? "done" : "active",
      note: analysis.value ? "потребность рассчитана" : "нужно обновить",
    },
    {
      title: "Резерв",
      state: reserveDone ? (hasOpenComponentShortage ? "warning" : "done") : "pending",
      note: reserveDone ? (hasOpenComponentShortage ? "есть остаток к обеспечению" : "заказ закреплен") : "еще не выполнен",
    },
    {
      title: "Производство",
      state: finalDone || allTasksDone ? "done" : anyTaskActive ? "active" : "pending",
      note: finalDone || allTasksDone ? "работы закрыты" : anyTaskActive ? "в работе" : "задания не созданы",
    },
    {
      title: isToStockOrder.value ? "Готово" : "Отгружено",
      state: finalDone ? "done" : "pending",
      note: finalDone ? "финальный статус" : "ожидает выпуска",
    },
  ]
})

function formatDate(value: string | null) {
  if (!value) return "-"
  return new Date(value).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  })
}

function formatDateOnly(value: string | null) {
  if (!value) return "-"
  return new Date(value).toLocaleDateString("ru-RU")
}

function emptySoftwareTaskForm(): SoftwareDevelopmentTaskPayload {
  return {
    order: orderId.value || 0,
    order_line: null,
    assignee: employees.value[0]?.id ?? 0,
    status: "new",
    due_date: null,
    power_supply: "",
    battery_voltage: "",
    battery_capacity: "",
    controller: "",
    channel_1: "",
    channel_1_pwm: "",
    channel_2: "",
    channel_2_pwm: "",
    expansion_module: "",
    extra_channel_1: "",
    extra_channel_1_pwm: "",
    extra_channel_2: "",
    extra_channel_2_pwm: "",
    extra_channel_3: "",
    extra_channel_3_pwm: "",
    has_rm: false,
    has_telemetry: false,
    request_comment: "",
    software_version: "",
    result_link: "",
    result_comment: "",
  }
}

function softwareTaskPayloadFromTask(task: SoftwareDevelopmentTask): SoftwareDevelopmentTaskPayload {
  return {
    order: task.order,
    order_line: task.order_line,
    assignee: task.assignee,
    status: task.status,
    due_date: task.due_date,
    power_supply: task.power_supply,
    battery_voltage: task.battery_voltage,
    battery_capacity: task.battery_capacity,
    controller: task.controller,
    channel_1: task.channel_1,
    channel_1_pwm: task.channel_1_pwm,
    channel_2: task.channel_2,
    channel_2_pwm: task.channel_2_pwm,
    expansion_module: task.expansion_module,
    extra_channel_1: task.extra_channel_1,
    extra_channel_1_pwm: task.extra_channel_1_pwm,
    extra_channel_2: task.extra_channel_2,
    extra_channel_2_pwm: task.extra_channel_2_pwm,
    extra_channel_3: task.extra_channel_3,
    extra_channel_3_pwm: task.extra_channel_3_pwm,
    has_rm: task.has_rm,
    has_telemetry: task.has_telemetry,
    request_comment: task.request_comment,
    software_version: task.software_version,
    result_link: task.result_link,
    result_comment: task.result_comment,
  }
}

function formatProfitability(value: string | number | null | undefined) {
  return value === null || value === undefined || value === "" ? "-" : `${formatQuantity(value)} %`
}

function editOrder() {
  if (!canUseProductionActions.value) return
  router.push(`/dispatcher/production/${orderId.value}/edit`)
}

function printOrder() {
  router.push({ name: "dispatcher-production-print", params: { id: orderId.value } })
}

function openSubProductionsDialog() {
  isSubProductionsDialogOpen.value = true
}

async function openOrder(id: number) {
  isSubProductionsDialogOpen.value = false
  analysis.value = null
  await router.push({ name: "dispatcher-production-detail", params: { id } })
  await loadDetail()
}

function subProductionsForRequirement(row: AnalysisRequirementRow) {
  const lineIds = new Set(row.line_ids)
  return subProductions.value.filter(
    (subProduction) =>
      lineIds.has(subProduction.source_order_line ?? 0)
      && subProduction.source_component === row.item_id,
  )
}

function hasSubProductionForRequirement(row: AnalysisRequirementRow) {
  return subProductionsForRequirement(row).length > 0
}

function canCreateSubProduction(row: AnalysisRequirementRow) {
  return canUseProductionActions.value && canCreateProduction(row) && !hasSubProductionForRequirement(row)
}

function hasAssemblyAction(row: AnalysisRequirementRow) {
  return canUseProductionActions.value && (canReceiveStock(row) || canCreateSubProduction(row) || shouldCreateSpecification(row))
}

function availabilityLabel(orderRow: ProductionOrderSummary) {
  return productionAvailabilityLabel(displayAvailabilityStatus(orderRow))
}

function availabilityColor(orderRow: ProductionOrderSummary) {
  return productionAvailabilityColor(displayAvailabilityStatus(orderRow))
}

function tasksLabel(value: string) {
  const labels: Record<string, string> = {
    none: "Нет",
    created: "Созданы",
    in_progress: "В работе",
    done: "Готово",
    mixed: "Смешано",
  }
  return labels[value] ?? value
}

function isMaterialRequirement(row: AvailabilityRequirement) {
  return row.item_type === "material"
}

function canCreateProduction(row: AvailabilityRequirement) {
  return row.item_type !== "material" && canCreateProductionForRequirement(row)
}

function isTransferOperation(operation: string) {
  return operation === "transfer_out" || operation === "transfer_in"
}

function getOperationLabel(operation: string) {
  if (isTransferOperation(operation)) {
    return operation === "transfer_out" ? "Перемещение со склада" : "Перемещение на ГП"
  }
  const labels: Record<string, string> = {
    production_issue: "Списание",
    production_receipt: "Приход",
    reserve_finished_good: "Резерв ГП",
    reserve_material: "Резерв материала",
    shipment: "Отгрузка",
    cancel_reserve: "Отмена резерва",
    reverse_production_issue: "Возврат материала",
    reverse_production_receipt: "Отмена выпуска",
    reverse_transfer_from_gp: "Возврат с ГП",
    reverse_transfer_to_source: "Возврат на склад",
    reverse_shipment: "Отмена отгрузки",
  }
  return labels[operation] ?? operation
}

function formatOperationQuantity(direction: string, quantity: string) {
  return formatSignedQuantity(direction, quantity)
}

function errorDetail(error: unknown, fallback: string) {
  const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return detail || fallback
}

function quantityDifference(left: string, right: string) {
  return Math.max(Number(left) - Number(right), 0).toFixed(3)
}

function remainingProductionQuantity(line: ProductionOrderLine) {
  return quantityDifference(line.planned_quantity, line.produced_quantity)
}

function remainingShipmentQuantity(line: ProductionOrderLine) {
  return quantityDifference(line.produced_quantity, line.shipped_quantity)
}

function taskDoneQuantityText(task: ProductionTask) {
  return formatQuantity(task.actual_quantity)
}

function countDoneTasks(rows: { status: string }[]) {
  return rows.filter((row) => row.status === "done").length
}

function softwareTaskLineText(task: SoftwareDevelopmentTask) {
  return task.order_line_no ? String(task.order_line_no) : "-"
}

function softwareTaskAssigneeText(task: SoftwareDevelopmentTask) {
  return userDisplayNameFromFields(task.assignee_full_name, task.assignee_username)
}

function isQuantityComplete(done: string, planned: string) {
  return Number(planned) > 0 && Number(done) >= Number(planned)
}

function isQuantityPartial(done: string, planned: string) {
  return Number(done) > 0 && Number(done) < Number(planned)
}

function canShipLine(line: ProductionOrderLine) {
  return canUseProductionActions.value
    && order.value?.production_type === "to_order"
    && ["partially_ready", "done", "partially_shipped"].includes(line.status)
    && Number(remainingShipmentQuantity(line)) > 0
}

function canReadyLine(line: ProductionOrderLine) {
  return canUseProductionActions.value
    && !isMicroelectronicsOrder.value
    && line.status !== "shipped"
    && Number(remainingProductionQuantity(line)) > 0
}

function canReverseReadyLine(line: ProductionOrderLine) {
  return canUseProductionActions.value
    && !isMicroelectronicsOrder.value
    && Number(line.produced_quantity) > 0
    && Number(line.shipped_quantity) <= 0
    && Number(remainingProductionQuantity(line)) <= 0
}

function lineHasOpenReservations(line: ProductionOrderLine) {
  return line.has_open_reservations
}

function activeLineTasks(line: ProductionOrderLine) {
  return tasks.value.filter((task) => task.order_line_no === line.line_no && task.status !== "cancelled")
}

function lineHasTasks(line: ProductionOrderLine) {
  return activeLineTasks(line).length > 0
}

function canCreateLineTasks(line: ProductionOrderLine) {
  const isReadyOrShipped = line.status === "partially_ready"
    || line.status === "done"
    || line.status === "partially_shipped"
    || line.status === "shipped"
  return canUseProductionActions.value && !isReadyOrShipped
}

function lineTaskStageState(line: ProductionOrderLine) {
  const lineTasks = activeLineTasks(line)
  if (!lineTasks.length) return "pending"
  if (lineTasks.some((task) => task.status === "paused")) return "error"
  if (lineTasks.every((task) => task.status === "done")) return "done"
  if (lineTasks.some((task) => task.status === "in_progress")) return "active"
  return "warning"
}

function lineWorkflowSteps(line: ProductionOrderLine) {
  const reserveDone = lineHasOpenReservations(line)
  const reserveStageState = reserveDone ? "done" : "pending"
  const taskStageState = lineTaskStageState(line)
  const productionStageState = isQuantityComplete(line.produced_quantity, line.planned_quantity)
    ? "done"
    : isQuantityPartial(line.produced_quantity, line.planned_quantity)
      ? "warning"
      : "pending"
  const shipmentStageState = isQuantityComplete(line.shipped_quantity, line.planned_quantity)
    ? "done"
    : isQuantityPartial(line.shipped_quantity, line.planned_quantity)
      ? "warning"
      : "pending"

  return [
    {
      key: "reserve",
      title: "Резерв",
      icon: "mdi-lock-outline",
      state: reserveStageState,
    },
    {
      key: "tasks",
      title: "Задания",
      icon: "mdi-clipboard-check-outline",
      state: taskStageState,
    },
    {
      key: "ready",
      title: "Готово",
      icon: "mdi-check-circle-outline",
      state: productionStageState,
    },
    {
      key: "ship",
      title: isToStockOrder.value ? "Выпуск" : "Отгрузка",
      icon: "mdi-truck-delivery-outline",
      state: shipmentStageState,
    },
  ]
}

function redirectMicroelectronicsOrder(orderRow: ProductionOrder) {
  if (orderRow.production_area === "microelectronics") {
    router.replace({ name: "dispatcher-microelectronics" })
    return true
  }
  return false
}

async function loadDetail() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const [orderRow, taskRows, softwareTaskRows, subProductionRows] = await Promise.all([
      getProductionOrder(orderId.value),
      listProductionTasks(orderId.value),
      listSoftwareDevelopmentTasks(orderId.value),
      listSubProductions(orderId.value),
    ])
    if (redirectMicroelectronicsOrder(orderRow)) return
    order.value = orderRow
    tasks.value = taskRows
    softwareTasks.value = softwareTaskRows
    subProductions.value = subProductionRows
    await loadProductionOrderUnreadCount()
    await loadTaskDiscussionUnreadCounts()
  } catch {
    errorMessage.value = "Не удалось загрузить карточку заказа."
    productionOrderUnreadCount.value = 0
    taskDiscussionUnreadCounts.value = {}
    softwareTasks.value = []
  } finally {
    isLoading.value = false
  }
}

async function loadProductionOrderUnreadCount() {
  if (!order.value || isOrderDiscussionOpen.value) return
  try {
    const room = await getObjectRoom("production_order", order.value.id)
    productionOrderUnreadCount.value = room.unread_count
  } catch {
    productionOrderUnreadCount.value = 0
  }
}

function openOrderDiscussion() {
  isOrderDiscussionOpen.value = true
  productionOrderUnreadCount.value = 0
}

function taskDiscussionUnreadCount(task: ProductionTask) {
  return taskDiscussionUnreadCounts.value[task.id] ?? 0
}

function taskDiscussionUnreadBadge(task: ProductionTask) {
  const count = taskDiscussionUnreadCount(task)
  return count > 99 ? "99+" : String(count)
}

async function loadTaskDiscussionUnreadCounts() {
  if (isTaskDiscussionOpen.value) return
  try {
    const page = await listRoomsPage({ pageSize: 200, ordering: "-updated_at" })
    const counts: Record<number, number> = {}
    page.results.forEach((room) => {
      if (room.target?.type === "production_task") counts[room.target.id] = room.unread_count
    })
    taskDiscussionUnreadCounts.value = counts
  } catch {
    taskDiscussionUnreadCounts.value = {}
  }
}

function openTaskDiscussion(task: ProductionTask) {
  selectedTaskForDiscussion.value = task
  isTaskDiscussionOpen.value = true
  taskDiscussionUnreadCounts.value = {
    ...taskDiscussionUnreadCounts.value,
    [task.id]: 0,
  }
}

function startProductionOrderUnreadPolling() {
  stopProductionOrderUnreadPolling()
  productionOrderUnreadTimer = window.setInterval(() => {
    void loadProductionOrderUnreadCount()
  }, 5000)
}

function stopProductionOrderUnreadPolling() {
  if (productionOrderUnreadTimer !== null) {
    window.clearInterval(productionOrderUnreadTimer)
    productionOrderUnreadTimer = null
  }
}

function startTaskDiscussionUnreadPolling() {
  stopTaskDiscussionUnreadPolling()
  taskDiscussionUnreadTimer = window.setInterval(() => {
    void loadTaskDiscussionUnreadCounts()
  }, 5000)
}

function stopTaskDiscussionUnreadPolling() {
  if (taskDiscussionUnreadTimer !== null) {
    window.clearInterval(taskDiscussionUnreadTimer)
    taskDiscussionUnreadTimer = null
  }
}

async function loadEmployees() {
  employees.value = await listEmployees()
}

function replaceOrderLine(updatedLine: ProductionOrderLine) {
  if (!order.value) return
  order.value = {
    ...order.value,
    lines: order.value.lines.map((line) => (line.id === updatedLine.id ? updatedLine : line)),
  }
}

async function refreshOrder() {
  order.value = await getProductionOrder(orderId.value)
}

async function runAnalysis() {
  if (!order.value || !canUseProductionActions.value) return
  try {
    analysis.value = await analyzeProductionOrder(order.value.id)
    successMessage.value = "Анализ обеспеченности обновлен."
  } catch {
    errorMessage.value = "Не удалось выполнить анализ обеспеченности."
  }
}

async function openHistoryDrawer() {
  if (!order.value) return
  isHistoryDrawerOpen.value = true
  isHistoryLoading.value = true
  try {
    const [movements, wipHistory] = await Promise.all([
      listProductionOrderMovements(order.value.id),
      isMicroelectronicsOrder.value ? listMicroelectronicsWipHistory(order.value.id) : Promise.resolve([]),
    ])
    orderMovements.value = movements
    microelectronicsWipHistory.value = wipHistory
  } catch {
    errorMessage.value = "Не удалось загрузить историю движений заказа."
  } finally {
    isHistoryLoading.value = false
  }
}

function openStockAction(row: AnalysisRequirementRow, mode: "receipt" | "adjust") {
  if (!canUseProductionActions.value) return
  selectedStockRequirement.value = row
  stockActionMode.value = mode
  stockQuantity.value = mode === "adjust" ? row.needed_quantity : row.remaining_shortage_quantity
  stockComment.value = `Обеспечение заказа ${order.value?.number ?? ""}, строка ${row.line_no}`.trim()
  isStockDialogOpen.value = true
}

async function submitStockAction() {
  if (!selectedStockRequirement.value || !canUseProductionActions.value) return
  isStockSaving.value = true
  try {
    if (stockActionMode.value === "receipt") {
      await createStockReceipt({
        warehouse: selectedStockRequirement.value.supply_warehouse_id,
        item: selectedStockRequirement.value.item_id,
        quantity: stockQuantity.value,
        comment: stockComment.value,
      })
      successMessage.value = "Приход создан."
    } else if (selectedStockRequirement.value.supply_balance_id) {
      await createBalanceAdjustment(selectedStockRequirement.value.supply_balance_id, {
        actual_quantity: stockQuantity.value,
        comment: stockComment.value,
      })
      successMessage.value = "Корректировка проведена."
    }
    isStockDialogOpen.value = false
    if (order.value) analysis.value = await analyzeProductionOrder(order.value.id)
  } catch {
    errorMessage.value = "Не удалось выполнить складское действие."
  } finally {
    isStockSaving.value = false
  }
}

function openSubProduction(row: SubProductionRequirementRow) {
  if (!canUseProductionActions.value) return
  selectedProductionRequirement.value = row
  productionQuantity.value = suggestedSubProductionQuantity(row)
  productionNotes.value = `Для обеспечения заказа ${order.value?.number ?? ""}, строка ${row.line_no}, компонент ${row.item_name}`.trim()
  isProductionDialogOpen.value = true
}

async function submitSubProduction() {
  if (!order.value || !selectedProductionRequirement.value || !canUseProductionActions.value) return
  const payload = buildSubProductionPayload(
    selectedProductionRequirement.value,
    productionQuantity.value,
    productionNotes.value,
  )
  if (!payload) return

  isProductionSaving.value = true
  try {
    const created = await createSubProduction(order.value.id, payload)
    successMessage.value = `Создан производственный заказ ${created.number}.`
    isProductionDialogOpen.value = false
    analysis.value = null
    await router.push({ name: "dispatcher-production-detail", params: { id: created.id } })
    await loadDetail()
  } catch {
    errorMessage.value = "Не удалось создать под-производство."
  } finally {
    isProductionSaving.value = false
  }
}

function createSpecificationFor(row: AvailabilityRequirement) {
  if (!canUseProductionActions.value) return
  router.push({
    path: "/dispatcher/specifications",
    query: {
      mode: "create",
      product: String(row.item_id),
      productName: row.item_name,
      productSku: row.item_sku,
      productType: row.item_type,
      returnTo: route.fullPath,
    },
  })
}

async function createTasks() {
  if (!order.value || !canUseProductionActions.value) return
  try {
    const result = await generateProductionTasks(order.value.id)
    tasks.value = await listProductionTasks(order.value.id)
    await refreshOrder()
    successMessage.value = `Создано заданий: ${result.created}.`
  } catch {
    errorMessage.value = "Не удалось создать задания. Проверьте маршрутные операции в спецификациях."
  }
}

function runActiveTaskAction() {
  if (activeTaskGroup.value === "development") {
    openCreateSoftwareTask()
    return
  }
  if (activeTaskGroup.value === "assembly") {
    void createTasks()
  }
}

async function openReservePreview(line: ProductionOrderLine) {
  if (!canUseProductionActions.value) return
  selectedReserveLine.value = line
  reservePreviewOperations.value = []
  isReservePreviewDialogOpen.value = true
  isReservePreviewLoading.value = true
  try {
    const preview = await previewProductionOrderLineReserve(line.id)
    reservePreviewOperations.value = preview.operations
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось рассчитать резерв строки.")
    isReservePreviewDialogOpen.value = false
  } finally {
    isReservePreviewLoading.value = false
  }
}

async function submitReserveLine() {
  if (!selectedReserveLine.value || !canUseProductionActions.value) return
  isReserveSaving.value = true
  try {
    const line = selectedReserveLine.value
    const updatedLine = await reserveProductionOrderLine(line.id)
    replaceOrderLine(updatedLine)
    successMessage.value = `Строка ${line.line_no}: резерв создан.`
    isReservePreviewDialogOpen.value = false
    await loadDetail()
    if (order.value) analysis.value = await analyzeProductionOrder(order.value.id)
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось зарезервировать строку.")
  } finally {
    isReserveSaving.value = false
  }
}

async function openCancelReserveDialog(line: ProductionOrderLine) {
  if (!canUseProductionActions.value) return
  selectedReserveLine.value = line
  cancelReservePreviewOperations.value = []
  isCancelReserveDialogOpen.value = true
  isCancelReservePreviewLoading.value = true
  try {
    const preview = await previewProductionOrderLineCancelReserve(line.id)
    cancelReservePreviewOperations.value = preview.operations
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось рассчитать отмену резерва строки.")
    isCancelReserveDialogOpen.value = false
  } finally {
    isCancelReservePreviewLoading.value = false
  }
}

async function submitCancelReserveLine() {
  if (!selectedReserveLine.value || !canUseProductionActions.value) return
  isCancelReserveSaving.value = true
  try {
    const line = selectedReserveLine.value
    const updatedLine = await cancelProductionOrderLineReserve(line.id)
    replaceOrderLine(updatedLine)
    successMessage.value = `Строка ${line.line_no}: резерв отменен.`
    isCancelReserveDialogOpen.value = false
    await loadDetail()
    if (order.value) analysis.value = await analyzeProductionOrder(order.value.id)
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось отменить резерв строки.")
  } finally {
    isCancelReserveSaving.value = false
  }
}

async function refreshReadyPreview() {
  if (!selectedReadyLine.value || !canUseProductionActions.value) return
  isReadyPreviewLoading.value = true
  try {
    const preview = await previewProductionOrderLineReady(selectedReadyLine.value.id, {
      quantity: readyQuantity.value,
    })
    readyPreviewOperations.value = preview.operations
  } catch (error) {
    readyPreviewOperations.value = []
    errorMessage.value = errorDetail(error, "Не удалось рассчитать выпуск строки.")
  } finally {
    isReadyPreviewLoading.value = false
  }
}

async function openReadyDialog(line: ProductionOrderLine) {
  if (!canUseProductionActions.value) return
  selectedReadyLine.value = line
  readyQuantity.value = remainingProductionQuantity(line)
  readyPlacesCount.value = ""
  readyPreviewOperations.value = []
  isReadyDialogOpen.value = true
  await refreshReadyPreview()
}

async function submitReadyLine() {
  if (!selectedReadyLine.value || !canUseProductionActions.value) return
  isReadySaving.value = true
  try {
    const line = selectedReadyLine.value
    await refreshReadyPreview()
    const updatedLine = await markProductionOrderLineReady(line.id, {
      quantity: readyQuantity.value,
      places_count: readyPlacesCountRequired.value ? Number(readyPlacesCount.value) : null,
    })
    replaceOrderLine(updatedLine)
    successMessage.value = `Строка ${line.line_no}: готовность проведена.`
    isReadyDialogOpen.value = false
    await loadDetail()
    if (order.value) analysis.value = await analyzeProductionOrder(order.value.id)
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось провести готовность строки.")
  } finally {
    isReadySaving.value = false
  }
}

async function openReverseReadyDialog(line: ProductionOrderLine) {
  if (!canUseProductionActions.value) return
  selectedReadyLine.value = line
  reverseReadyPreviewOperations.value = []
  isReverseReadyDialogOpen.value = true
  isReverseReadyPreviewLoading.value = true
  try {
    const preview = await previewProductionOrderLineReverseReady(line.id)
    reverseReadyPreviewOperations.value = preview.operations
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось рассчитать отмену выпуска строки.")
    isReverseReadyDialogOpen.value = false
  } finally {
    isReverseReadyPreviewLoading.value = false
  }
}

async function submitReverseReadyLine() {
  if (!selectedReadyLine.value || !canUseProductionActions.value) return
  isReverseReadySaving.value = true
  try {
    const line = selectedReadyLine.value
    const updatedLine = await reverseProductionOrderLineReady(line.id)
    replaceOrderLine(updatedLine)
    successMessage.value = `Строка ${line.line_no}: выпуск отменен.`
    isReverseReadyDialogOpen.value = false
    await loadDetail()
    if (order.value) analysis.value = await analyzeProductionOrder(order.value.id)
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось отменить выпуск строки.")
  } finally {
    isReverseReadySaving.value = false
  }
}

async function createLineTasks(line: ProductionOrderLine) {
  if (!canUseProductionActions.value) return
  try {
    const result = await generateProductionOrderLineTasks(line.id)
    await loadDetail()
    await refreshOrder()
    successMessage.value = `Строка ${line.line_no}: создано заданий ${result.created}.`
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось создать задания по строке.")
  }
}

function openShipmentDialog(line: ProductionOrderLine) {
  if (!canUseProductionActions.value) return
  selectedShipmentLine.value = line
  shipmentQuantity.value = remainingShipmentQuantity(line)
  shipmentNotes.value = `Отгрузка заказа ${order.value?.number ?? ""}, строка ${line.line_no}`.trim()
  isShipmentDialogOpen.value = true
}

async function submitShipment() {
  if (!selectedShipmentLine.value || !canUseProductionActions.value) return
  isShipmentSaving.value = true
  try {
    const line = selectedShipmentLine.value
    await shipProductionOrderLine(line.id, {
      quantity: shipmentQuantity.value,
      notes: shipmentNotes.value,
    })
    successMessage.value = `Строка ${line.line_no}: отгрузка проведена.`
    isShipmentDialogOpen.value = false
    await loadDetail()
    if (order.value) analysis.value = await analyzeProductionOrder(order.value.id)
  } catch (error) {
    errorMessage.value = errorDetail(error, "Не удалось провести отгрузку строки.")
  } finally {
    isShipmentSaving.value = false
  }
}

async function assignTaskEmployee(task: ProductionTask, assignee: number | null) {
  if (!canUseProductionActions.value) return
  try {
    const updated = await updateProductionTask(task.id, { assignee })
    const index = tasks.value.findIndex((row) => row.id === task.id)
    if (index !== -1) tasks.value[index] = updated
    await refreshOrder()
    successMessage.value = "Ответственный обновлен."
  } catch {
    errorMessage.value = "Не удалось назначить ответственного."
  }
}

function replaceTask(updated: ProductionTask) {
  const index = tasks.value.findIndex((row) => row.id === updated.id)
  if (index !== -1) tasks.value[index] = updated
}

async function cancelTask(task: ProductionTask) {
  if (!canUseProductionActions.value || ["done", "cancelled"].includes(task.status)) return
  try {
    const updated = await updateProductionTask(task.id, { status: "cancelled" })
    replaceTask(updated)
    await refreshOrder()
    successMessage.value = "Задание отменено."
  } catch {
    errorMessage.value = "Не удалось отменить задание."
  }
}

async function restoreTask(task: ProductionTask) {
  if (!canUseProductionActions.value || task.status !== "cancelled") return
  try {
    const updated = await updateProductionTask(task.id, { status: "new" })
    replaceTask(updated)
    await refreshOrder()
    successMessage.value = "Задание возвращено в работу."
  } catch {
    errorMessage.value = "Не удалось вернуть задание."
  }
}

function openCreateSoftwareTask() {
  if (!order.value || !canUseProductionActions.value) return
  selectedSoftwareTask.value = null
  softwareTaskForm.value = emptySoftwareTaskForm()
  softwareTaskFiles.value = []
  softwareTaskUploadFiles.value = []
  isSoftwareTaskDrawerOpen.value = true
}

async function openEditSoftwareTask(task: SoftwareDevelopmentTask) {
  selectedSoftwareTask.value = task
  softwareTaskForm.value = softwareTaskPayloadFromTask(task)
  softwareTaskUploadFiles.value = []
  isSoftwareTaskDrawerOpen.value = true
  await loadSoftwareTaskFiles(task.id)
}

async function loadSoftwareTaskFiles(taskId: number) {
  try {
    softwareTaskFiles.value = await listSoftwareDevelopmentTaskFiles(taskId)
  } catch {
    softwareTaskFiles.value = []
  }
}

async function submitSoftwareTask() {
  if (!order.value || !canUseProductionActions.value || !softwareTaskForm.value.assignee) return
  isSoftwareTaskSaving.value = true
  try {
    const payload = {
      ...softwareTaskForm.value,
      order: order.value.id,
      order_line: softwareTaskForm.value.order_line || null,
    }
    const saved = selectedSoftwareTask.value
      ? await updateSoftwareDevelopmentTask(selectedSoftwareTask.value.id, payload)
      : await createSoftwareDevelopmentTask(payload)
    if (softwareTaskUploadFiles.value.length) {
      await uploadSoftwareDevelopmentTaskFiles(saved.id, softwareTaskUploadFiles.value)
    }
    softwareTasks.value = await listSoftwareDevelopmentTasks(order.value.id)
    isSoftwareTaskDrawerOpen.value = false
    successMessage.value = selectedSoftwareTask.value ? "Задание на разработку обновлено." : "Задание на разработку создано."
  } catch {
    errorMessage.value = "Не удалось сохранить задание на разработку."
  } finally {
    isSoftwareTaskSaving.value = false
  }
}

async function deleteSoftwareTaskFile(file: FileAttachment) {
  if (!selectedSoftwareTask.value || !canUseProductionActions.value) return
  softwareTaskDeletingFileIds.value.push(file.id)
  try {
    await deleteSoftwareDevelopmentTaskFile(selectedSoftwareTask.value.id, file.id)
    await loadSoftwareTaskFiles(selectedSoftwareTask.value.id)
  } catch {
    errorMessage.value = "Не удалось удалить файл задания на разработку."
  } finally {
    softwareTaskDeletingFileIds.value = softwareTaskDeletingFileIds.value.filter((id) => id !== file.id)
  }
}

onMounted(() => {
  loadDetail()
  loadEmployees()
  startProductionOrderUnreadPolling()
  startTaskDiscussionUnreadPolling()
})

watch(successMessage, (message) => {
  if (message) toasts.success(message)
})

watch(isOrderDiscussionOpen, (isOpen, wasOpen) => {
  if (!isOpen && wasOpen) void loadProductionOrderUnreadCount()
})

watch(isTaskDiscussionOpen, (isOpen, wasOpen) => {
  if (!isOpen && wasOpen) {
    selectedTaskForDiscussion.value = null
    void loadTaskDiscussionUnreadCounts()
  }
})

onBeforeUnmount(() => {
  stopProductionOrderUnreadPolling()
  stopTaskDiscussionUnreadPolling()
})
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row" :class="detailDueClass">
      <div>
        <v-btn variant="text" prepend-icon="mdi-arrow-left" class="mb-1" @click="router.push(backRoute)">
          К списку
        </v-btn>
        <div class="order-title-row">
          <h1 class="page-title">{{ order?.number || "Производственный заказ" }}</h1>
          <status-chip v-if="order" :value="order.status" />
        </div>
      </div>
      <div class="detail-actions">
        <v-btn variant="tonal" prepend-icon="mdi-printer-outline" @click="printOrder">Печать</v-btn>
        <v-btn variant="tonal" prepend-icon="mdi-pencil" :disabled="!canUseProductionActions" @click="editOrder">Редактировать</v-btn>
        <v-btn
          v-if="subProductions.length"
          variant="tonal"
          prepend-icon="mdi-family-tree"
          @click="openSubProductionsDialog"
        >
          Подпроизводства
          <v-badge :content="subProductions.length" color="primary" inline />
        </v-btn>
        <v-badge
          :model-value="productionOrderUnreadCount > 0"
          :content="productionOrderUnreadBadge"
          color="primary"
          location="top end"
        >
          <v-btn variant="tonal" prepend-icon="mdi-message-text-outline" @click="openOrderDiscussion">Чат</v-btn>
        </v-badge>
        <v-btn variant="tonal" prepend-icon="mdi-history" @click="openHistoryDrawer">История</v-btn>
      </div>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-3" closable @click:close="errorMessage = ''">
      {{ errorMessage }}
    </v-alert>
    <v-alert v-if="successMessage" type="success" variant="tonal" density="compact" class="mb-3" closable @click:close="successMessage = ''">
      {{ successMessage }}
    </v-alert>

    <section class="production-detail-section production-detail-section--order">
      <div class="workflow-strip">
      <div
        v-for="step in workflowSteps"
        :key="step.title"
        class="workflow-step"
        :class="`workflow-step--${step.state}`"
      >
        <span class="workflow-marker" />
        <div>
          <strong>{{ step.title }}</strong>
          <span>{{ step.note }}</span>
        </div>
      </div>
    </div>

    <v-card class="dense-table order-summary-bar">
      <v-card-text class="order-summary-row">
        <div class="order-summary-item">
          <span>Заказ клиента</span>
          <strong>{{ order?.customer_order_number || "-" }}</strong>
        </div>
        <div class="order-summary-item order-summary-item--wide">
          <span>Клиент</span>
          <strong>{{ order?.customer_name || "-" }}</strong>
        </div>
        <div class="order-summary-item">
          <span>Компания</span>
          <strong>{{ order?.company || "-" }}</strong>
        </div>
        <div class="order-summary-item">
          <span>Доставка</span>
          <strong>{{ order?.delivery || "-" }}</strong>
        </div>
        <div class="order-summary-item">
          <span>Ответственный</span>
          <strong>{{ order?.responsible || "-" }}</strong>
        </div>
        <div class="order-summary-item">
          <span>Упаковка</span>
          <strong>{{ order?.packaging || "-" }}</strong>
        </div>
        <div v-if="order?.source_order" class="order-summary-item order-summary-item--wide">
          <span>Источник</span>
          <strong>{{ order.source_order_number }} · {{ order.source_component_name }}</strong>
        </div>
        <div v-if="order?.source_order" class="order-summary-item">
          <span>Дефицит источника</span>
          <strong>{{ order.source_shortage_quantity }}</strong>
        </div>
        <div class="order-summary-item">
          <span>Готовность строк</span>
          <strong class="readiness-summary">
            <span class="readiness-dot" :class="readinessPresentation.dotClass" />
            {{ readinessCounter }}
          </strong>
        </div>
        <div v-if="!isToStockOrder" class="order-summary-item">
          <span>Мест</span>
          <strong>{{ order?.places_count ?? "-" }}</strong>
        </div>
        <div class="order-summary-item">
          <span>План старт</span>
          <strong>{{ formatDate(order?.planned_start_at ?? null) }}</strong>
        </div>
        <div class="order-summary-item">
          <span>План финиш</span>
          <strong>{{ formatDate(order?.planned_finish_at ?? null) }}</strong>
        </div>
        <div class="order-summary-item order-summary-item--notes">
          <span>Заметки</span>
          <strong>{{ order?.notes || "-" }}</strong>
        </div>
      </v-card-text>
    </v-card>

    <v-card v-if="isMicroelectronicsOrder" class="dense-table microelectronics-summary-card">
      <v-card-text>
        <div
          v-for="(summaryRow, rowIndex) in microelectronicsSummaryRows"
          :key="rowIndex"
          class="microelectronics-summary-row"
          :class="{ 'microelectronics-summary-row--notes': rowIndex === 2 }"
        >
          <div
            v-for="item in summaryRow"
            :key="item.title"
            class="microelectronics-summary-item"
          >
            <span>{{ item.title }}</span>
            <strong>{{ item.value }}</strong>
          </div>
        </div>
      </v-card-text>
    </v-card>

    <v-card class="dense-table production-lines-card">
      <v-card-title>Строки продукции</v-card-title>
      <v-table v-if="isMicroelectronicsOrder" density="compact">
        <thead>
          <tr>
            <th v-for="header in microelectronicsLineHeaders" :key="header.key" :class="{ 'text-right': header.key === 'quantity' }">
              {{ header.title }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="line in order?.lines" :key="line.id">
            <td>{{ line.item_name }}</td>
            <td class="text-right">{{ formatQuantity(line.planned_quantity) }}</td>
          </tr>
        </tbody>
      </v-table>
      <v-table v-else density="compact">
        <thead>
          <tr>
            <th>№</th>
            <th>Продукт</th>
            <th>Спецификация</th>
            <th>Склад</th>
            <th class="text-right">План</th>
            <th class="text-right">Себестоимость</th>
            <th class="text-right">Цена</th>
            <th class="text-right">Рентабельность</th>
            <th class="text-right">Выпуск</th>
            <th class="text-right">Отгружено</th>
            <th>Статус</th>
            <th>Этап</th>
            <th class="table-actions text-right" aria-label="Действия"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="line in order?.lines" :key="line.id">
            <td>{{ line.line_no }}</td>
            <td>{{ line.item_name }}</td>
            <td>{{ line.specification_version }}</td>
            <td>{{ line.warehouse_code }}</td>
            <td class="text-right">{{ formatQuantity(line.planned_quantity) }}</td>
            <td class="text-right">{{ formatMoney(line.unit_cost) }}</td>
            <td class="text-right">{{ formatMoney(line.sale_price) }}</td>
            <td class="text-right">{{ formatProfitability(line.profitability_percent) }}</td>
            <td class="text-right">{{ formatQuantity(line.produced_quantity) }}</td>
            <td class="text-right">{{ formatQuantity(line.shipped_quantity) }}</td>
            <td>
              <status-chip :value="line.status" />
            </td>
            <td>
              <div class="line-stage-strip">
                <v-tooltip
                  v-for="stage in lineWorkflowSteps(line)"
                  :key="stage.key"
                  :text="stage.title"
                >
                  <template #activator="{ props }">
                    <span
                      v-bind="props"
                      class="line-stage"
                      :class="`line-stage--${stage.state}`"
                    >
                      <v-icon :icon="stage.icon" size="16" />
                    </span>
                  </template>
                </v-tooltip>
              </div>
            </td>
            <td class="table-actions text-right">
              <v-tooltip text="Резерв">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    :icon="lineHasOpenReservations(line) ? 'mdi-lock-off-outline' : 'mdi-lock-outline'"
                    size="x-small"
                    variant="text"
                    :disabled="!canUseProductionActions"
                    @click="lineHasOpenReservations(line) ? openCancelReserveDialog(line) : openReservePreview(line)"
                  />
                </template>
              </v-tooltip>
              <v-tooltip text="Задания">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    icon="mdi-clipboard-plus-outline"
                    size="x-small"
                    variant="text"
                    :disabled="!canUseProductionActions || !canCreateLineTasks(line)"
                    @click="createLineTasks(line)"
                  />
                </template>
              </v-tooltip>
              <v-tooltip text="Готово">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    :icon="canReverseReadyLine(line) ? 'mdi-close-circle-outline' : 'mdi-check-circle-outline'"
                    size="x-small"
                    variant="text"
                    :disabled="!canReadyLine(line) && !canReverseReadyLine(line)"
                    @click="canReverseReadyLine(line) ? openReverseReadyDialog(line) : openReadyDialog(line)"
                  />
                </template>
              </v-tooltip>
              <v-tooltip text="Отгрузить">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    icon="mdi-truck-delivery-outline"
                    size="x-small"
                    variant="text"
                    :disabled="!canShipLine(line)"
                    @click="openShipmentDialog(line)"
                  />
                </template>
              </v-tooltip>
            </td>
          </tr>
        </tbody>
      </v-table>
      <empty-state v-if="!isLoading && (order?.lines.length ?? 0) === 0" title="Строк заказа пока нет" />
    </v-card>
    </section>

    <v-row class="production-detail-split-row">
      <v-col cols="12" lg="6">
        <section class="production-detail-section production-detail-section--availability">
          <v-card class="dense-table">
          <v-card-title class="card-title-row">
            <span>Обеспеченность</span>
            <v-btn variant="tonal" prepend-icon="mdi-clipboard-search-outline" :disabled="!canUseProductionActions" @click="runAnalysis">Анализ</v-btn>
          </v-card-title>
          <v-card-subtitle>Готовая продукция</v-card-subtitle>
          <v-table density="compact">
            <thead>
              <tr>
                <th title="Строки заказа">Стр.</th>
                <th>Продукция</th>
                <th class="text-right" title="Плановое количество">План</th>
                <th class="text-right" title="Физически на складе готовой продукции">ГП</th>
                <th class="text-right" title="Зарезервировано">Рез.</th>
                <th class="text-right" title="Свободный остаток готовой продукции">Своб.</th>
                <th class="text-right" title="Дефицит">Деф.</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in finishedGoodsRows" :key="`fg-${row.line_id}`">
                <td>{{ row.line_no }}</td>
                <td>{{ row.item_name }}</td>
                <td class="text-right">{{ formatQuantity(row.planned_quantity) }}</td>
                <td class="text-right">{{ formatQuantity(row.on_hand_quantity) }}</td>
                <td class="text-right">{{ formatQuantity(row.reserved_quantity) }}</td>
                <td class="text-right">{{ formatQuantity(row.available_quantity) }}</td>
                <td class="text-right" :class="{ 'text-error': Number(row.shortage_quantity) > 0 }">
                  {{ formatQuantity(row.shortage_quantity) }}
                </td>
              </tr>
            </tbody>
          </v-table>
          <v-card-subtitle v-if="showAssemblyComponents" class="mt-3">Компоненты для сборки</v-card-subtitle>
          <v-table v-if="showAssemblyComponents" density="compact">
            <thead>
              <tr>
                <th title="Строки заказа">Стр.</th>
                <th>Компонент</th>
                <th title="Склад обеспечения">Скл.</th>
                <th class="text-right" title="Потребность">Потр.</th>
                <th class="text-right" title="Физически на складе">Факт</th>
                <th class="text-right" title="Резерв заказа">Рез.</th>
                <th class="text-right" title="Остаток после потребности">Итог</th>
                <th v-if="showAssemblyActionColumn" class="table-actions text-right" aria-label="Действия"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in analysisRows" :key="`${row.line_ids.join('/')}-${row.item_id}-${row.supply_warehouse_id}-${row.active_specification_id ?? 'none'}`">
                <td>{{ row.line_no }}</td>
                <td>{{ row.item_name }}</td>
                <td>{{ row.supply_warehouse_code }}</td>
                <td class="text-right">{{ formatQuantity(row.needed_quantity) }}</td>
                <td class="text-right">{{ formatQuantity(row.on_hand_quantity) }}</td>
                <td class="text-right text-primary">{{ formatQuantity(row.reserved_for_order_quantity) }}</td>
                <td class="text-right" :class="{ 'text-error': Number(quantityAfterRequirement(row)) < 0 }">
                  {{ formatQuantity(quantityAfterRequirement(row)) }}
                </td>
                <td v-if="showAssemblyActionColumn" class="table-actions text-right">
                  <div v-if="hasAssemblyAction(row)" class="sub-production-actions">
                    <template v-if="canReceiveStock(row)">
                      <v-btn icon="mdi-plus" size="small" variant="text" :disabled="!canUseProductionActions" @click="openStockAction(row, 'receipt')" />
                    </template>
                    <v-btn
                      v-else-if="canCreateSubProduction(row)"
                      icon="mdi-factory"
                      size="small"
                      variant="text"
                      :disabled="!canUseProductionActions"
                      @click="openSubProduction(row)"
                    />
                    <v-btn
                      v-else-if="shouldCreateSpecification(row)"
                      size="small"
                      variant="tonal"
                      prepend-icon="mdi-file-tree-outline"
                      :disabled="!canUseProductionActions"
                      @click="createSpecificationFor(row)"
                    >
                      Спецификация
                    </v-btn>
                  </div>
                </td>
              </tr>
            </tbody>
          </v-table>
          <empty-state v-if="!analysis" title="Анализ еще не выполнен" text="Нажмите «Анализ», чтобы увидеть потребность и дефицит компонентов." />
          </v-card>
        </section>
      </v-col>

      <v-col cols="12" lg="6">
        <section class="production-detail-section production-detail-section--tasks">
          <v-card class="dense-table">
          <v-card-title class="card-title-row">
            <span>Задания</span>
            <div class="task-title-actions">
              <v-btn
                color="primary"
                :prepend-icon="activeTaskGroup === 'development' ? 'mdi-code-tags' : activeTaskGroup === 'assembly' ? 'mdi-clipboard-plus-outline' : 'mdi-package-variant-closed'"
                :disabled="isActiveTaskActionDisabled"
                @click="runActiveTaskAction"
              >
                {{ activeTaskActionLabel }}
              </v-btn>
            </div>
          </v-card-title>
          <div class="task-kpi-grid">
            <button
              v-for="kpi in taskKpis"
              :key="kpi.value"
              class="task-kpi metric-card metric-card--operational"
              :class="[`metric-card--${kpi.tone}`, { 'task-kpi--active': activeTaskGroup === kpi.value }]"
              type="button"
              @click="activeTaskGroup = kpi.value"
            >
              <div class="metric-card__top">
                <span class="metric-card__icon task-kpi__icon">
                  <v-icon :icon="kpi.icon" size="20" />
                </span>
                <strong class="task-kpi__value">{{ kpi.done }} / {{ kpi.count }}</strong>
              </div>
              <span class="metric-card__label">{{ kpi.title }}</span>
            </button>
          </div>
          <div class="task-table-stack">
            <section v-if="activeTaskGroup === 'assembly'" class="task-table-section">
              <h3>Сборка</h3>
              <v-table density="compact">
                <thead>
                  <tr>
                    <th>Строка</th>
                    <th>Операция</th>
                    <th class="task-assignee-col">Исполнитель</th>
                    <th class="task-status-col">Статус</th>
                    <th class="task-quantity-col text-right">План</th>
                    <th class="task-quantity-col text-right">Сделано</th>
                    <th class="task-actions-col"></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="task in tasks" :key="task.id">
                    <td>{{ task.order_line_no }}</td>
                    <td>{{ task.operation_name }}</td>
                    <td class="task-assignee-col">
                      <v-autocomplete
                        :model-value="task.assignee"
                        :items="employeeOptions"
                        density="compact"
                        hide-details
                        clearable
                        :disabled="!canUseProductionActions || ['done', 'cancelled'].includes(task.status)"
                        @update:model-value="assignTaskEmployee(task, $event === null ? null : Number($event))"
                      />
                    </td>
                    <td class="task-status-col"><status-chip :value="task.status" /></td>
                    <td class="task-quantity-col text-right">{{ formatQuantity(task.planned_quantity) }}</td>
                    <td class="task-quantity-col text-right">{{ taskDoneQuantityText(task) }}</td>
                    <td class="task-actions-col">
                      <v-tooltip text="Чат">
                        <template #activator="{ props }">
                          <v-badge
                            :model-value="taskDiscussionUnreadCount(task) > 0"
                            :content="taskDiscussionUnreadBadge(task)"
                            color="error"
                            offset-x="4"
                            offset-y="4"
                          >
                            <v-btn
                              v-bind="props"
                              icon="mdi-comment-text-outline"
                              size="small"
                              variant="text"
                              @click="openTaskDiscussion(task)"
                            />
                          </v-badge>
                        </template>
                      </v-tooltip>
                      <v-tooltip
                        v-if="task.status === 'cancelled'"
                        text="Вернуть задание"
                      >
                        <template #activator="{ props }">
                          <v-btn
                            v-bind="props"
                            icon="mdi-restore"
                            size="small"
                            color="primary"
                            variant="text"
                            :disabled="!canUseProductionActions"
                            @click="restoreTask(task)"
                          />
                        </template>
                      </v-tooltip>
                      <v-tooltip
                        v-else
                        :text="task.status === 'done' ? 'Нельзя отменить завершенное задание' : 'Отменить задание'"
                      >
                        <template #activator="{ props }">
                          <v-btn
                            v-bind="props"
                            icon="mdi-delete"
                            size="small"
                            color="error"
                            variant="text"
                            :disabled="!canUseProductionActions || task.status === 'done'"
                            @click="cancelTask(task)"
                          />
                        </template>
                      </v-tooltip>
                    </td>
                  </tr>
                </tbody>
              </v-table>
              <empty-state v-if="!isLoading && tasks.length === 0" title="Задач сборки пока нет" />
            </section>

            <section v-if="activeTaskGroup === 'development'" class="task-table-section">
              <h3>Разработка</h3>
              <v-table density="compact">
                <thead>
                  <tr>
                    <th>Строка</th>
                    <th>Задание</th>
                    <th class="task-assignee-col">Исполнитель</th>
                    <th class="task-status-col">Статус</th>
                    <th class="software-task-date-col text-right">Срок</th>
                    <th class="task-actions-col"></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="task in softwareTasks" :key="task.id">
                    <td>{{ softwareTaskLineText(task) }}</td>
                    <td>
                      <span>Разработка</span>
                    </td>
                    <td class="task-assignee-col">{{ softwareTaskAssigneeText(task) }}</td>
                    <td class="task-status-col"><status-chip :value="task.status" /></td>
                    <td class="software-task-date-col text-right">{{ formatDateOnly(task.due_date) }}</td>
                    <td class="task-actions-col">
                      <v-tooltip text="Открыть задание на разработку">
                        <template #activator="{ props }">
                          <v-btn
                            v-bind="props"
                            icon="mdi-pencil-outline"
                            size="small"
                            variant="text"
                            @click="openEditSoftwareTask(task)"
                          />
                        </template>
                      </v-tooltip>
                    </td>
                  </tr>
                </tbody>
              </v-table>
              <empty-state v-if="!isLoading && softwareTasks.length === 0" title="Задач разработки пока нет" />
            </section>

            <section v-if="activeTaskGroup === 'packaging'" class="task-table-section task-table-section--placeholder">
              <h3>Упаковка</h3>
              <div class="task-placeholder">
                <v-icon icon="mdi-package-variant-closed" size="28" />
                <div>
                  <strong>Задачи упаковки появятся позже</strong>
                  <span>Сейчас это место под будущую логику без назначений, статусов и API.</span>
                </div>
              </div>
            </section>
          </div>
          </v-card>
        </section>
      </v-col>
    </v-row>

    <v-navigation-drawer v-model="isSoftwareTaskDrawerOpen" location="right" temporary width="620">
      <div class="software-task-drawer">
        <div class="software-task-drawer__header">
          <div>
            <span class="software-task-drawer__eyebrow">Задание</span>
            <h2>{{ selectedSoftwareTask ? "Задание на разработку" : "Новое задание на разработку" }}</h2>
            <p>{{ order?.number }}</p>
          </div>
          <v-btn icon="mdi-close" variant="text" aria-label="Закрыть" @click="isSoftwareTaskDrawerOpen = false" />
        </div>

        <div class="software-task-form">
          <v-select
            v-model="softwareTaskForm.order_line"
            :items="softwareTaskLineOptions"
            label="Строка заказа"
            density="compact"
          />
          <v-autocomplete
            v-model="softwareTaskForm.assignee"
            :items="employeeOptions"
            label="Исполнитель"
            density="compact"
          />
          <v-text-field v-model="softwareTaskForm.due_date" label="Дата сдачи" type="date" density="compact" />
          <v-select
            v-model="softwareTaskForm.status"
            :items="[
              { title: 'Новая', value: 'new' },
              { title: 'В работе', value: 'in_work' },
              { title: 'Выполнена', value: 'done' },
            ]"
            label="Статус"
            density="compact"
          />

          <v-text-field v-model="softwareTaskForm.power_supply" label="Питание" density="compact" />
          <v-text-field v-model="softwareTaskForm.battery_voltage" label="Напряжение АКБ системы" density="compact" />
          <v-text-field v-model="softwareTaskForm.battery_capacity" label="Емкость АКБ" density="compact" />
          <v-text-field v-model="softwareTaskForm.controller" label="Контроллер" density="compact" />
          <v-text-field v-model="softwareTaskForm.channel_1" label="Канал 1" density="compact" />
          <v-text-field v-model="softwareTaskForm.channel_1_pwm" label="1 канал: ШИМ модуляция" density="compact" />
          <v-text-field v-model="softwareTaskForm.channel_2" label="Канал 2" density="compact" />
          <v-text-field v-model="softwareTaskForm.channel_2_pwm" label="2 канал: ШИМ модуляция" density="compact" />
          <v-text-field v-model="softwareTaskForm.expansion_module" label="Модуль расширения" density="compact" />
          <v-text-field v-model="softwareTaskForm.extra_channel_1" label="Канал 1 доп." density="compact" />
          <v-text-field v-model="softwareTaskForm.extra_channel_1_pwm" label="1 канал доп.: ШИМ модуляция" density="compact" />
          <v-text-field v-model="softwareTaskForm.extra_channel_2" label="Канал 2 доп." density="compact" />
          <v-text-field v-model="softwareTaskForm.extra_channel_2_pwm" label="2 канал доп.: ШИМ модуляция" density="compact" />
          <v-text-field v-model="softwareTaskForm.extra_channel_3" label="Канал 3 доп." density="compact" />
          <v-text-field v-model="softwareTaskForm.extra_channel_3_pwm" label="3 канал доп.: ШИМ модуляция" density="compact" />
          <div class="software-task-flags">
            <v-checkbox v-model="softwareTaskForm.has_rm" label="РМ" density="compact" hide-details />
            <v-checkbox v-model="softwareTaskForm.has_telemetry" label="Телеметрия" density="compact" hide-details />
          </div>
          <v-textarea v-model="softwareTaskForm.request_comment" label="Комментарий постановщика" density="compact" rows="2" class="software-task-form__wide" />

          <v-text-field v-model="softwareTaskForm.software_version" label="Версия ПО" density="compact" />
          <v-text-field v-model="softwareTaskForm.result_link" label="Ссылка на результат" density="compact" />
          <v-textarea v-model="softwareTaskForm.result_comment" label="Комментарий разработчика" density="compact" rows="2" class="software-task-form__wide" />

          <div class="software-task-form__wide">
            <FileAttachmentList
              :files="softwareTaskFiles"
              empty-text="Файлы задания на разработку не прикреплены."
              :deleting-ids="softwareTaskDeletingFileIds"
              :can-delete="Boolean(selectedSoftwareTask)"
              @delete="deleteSoftwareTaskFile"
            />
            <v-file-input
              v-model="softwareTaskUploadFiles"
              class="mt-2"
              density="compact"
              multiple
              prepend-icon="mdi-paperclip"
              label="Добавить файлы"
            />
          </div>
        </div>

        <div class="software-task-drawer__actions">
          <v-spacer />
          <v-btn variant="text" :disabled="isSoftwareTaskSaving" @click="isSoftwareTaskDrawerOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!softwareTaskForm.assignee" :loading="isSoftwareTaskSaving" @click="submitSoftwareTask">Сохранить</v-btn>
        </div>
      </div>
    </v-navigation-drawer>

    <v-navigation-drawer v-model="isOrderDiscussionOpen" location="right" temporary width="560">
      <div v-if="order" class="order-chat-drawer">
        <div class="order-chat-drawer__header">
          <div>
            <span class="order-chat-drawer__eyebrow">Производственный заказ</span>
            <h2>Чат</h2>
            <p>{{ order.number }}</p>
          </div>
          <v-btn
            icon="mdi-close"
            variant="text"
            aria-label="Закрыть"
            @click="isOrderDiscussionOpen = false"
          />
        </div>
        <ObjectDiscussion
          v-if="isOrderDiscussionOpen"
          target-type="production_order"
          :target-id="order.id"
          title="Обсуждение заказа"
        />
      </div>
    </v-navigation-drawer>

    <v-navigation-drawer v-model="isTaskDiscussionOpen" location="right" temporary width="560">
      <div v-if="selectedTaskForDiscussion" class="order-chat-drawer">
        <div class="order-chat-drawer__header">
          <div>
            <span class="order-chat-drawer__eyebrow">Задание</span>
            <h2>Чат</h2>
            <p>{{ selectedTaskDiscussionSubtitle }}</p>
          </div>
          <v-btn
            icon="mdi-close"
            variant="text"
            aria-label="Закрыть"
            @click="isTaskDiscussionOpen = false"
          />
        </div>
        <ObjectDiscussion
          v-if="isTaskDiscussionOpen"
          target-type="production_task"
          :target-id="selectedTaskForDiscussion.id"
          title="Обсуждение задания"
        />
      </div>
    </v-navigation-drawer>

    <HistoryDrawer
      v-model="isHistoryDrawerOpen"
      :empty="orderMovements.length === 0 && microelectronicsWipHistory.length === 0"
      empty-title="Движений по заказу пока нет"
      :loading="isHistoryLoading"
      :subtitle="order?.number"
      title="История движений"
      :width="660"
    >
      <ProductionOrderHistoryList
        :inventory-movements="orderMovements"
        :wip-movements="microelectronicsWipHistory"
      />
    </HistoryDrawer>

    <v-dialog v-model="isSubProductionsDialogOpen" max-width="1040">
      <v-card>
        <v-card-title>Подпроизводства</v-card-title>
        <v-card-subtitle>{{ order?.number }}</v-card-subtitle>
        <v-card-text>
          <v-table v-if="subProductions.length" density="compact" class="sub-productions-table">
            <thead>
              <tr>
                <th>Номер</th>
                <th>Компонент</th>
                <th>Строка</th>
                <th>Статус</th>
                <th class="text-right">План</th>
                <th class="text-right">Выпуск</th>
                <th>Обеспеченность</th>
                <th>Задания</th>
                <th class="table-actions text-right" aria-label="Действия"></th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="subProduction in subProductions"
                :key="subProduction.id"
                class="clickable-row"
                @click="openOrder(subProduction.id)"
              >
                <td>{{ subProduction.number }}</td>
                <td>{{ subProduction.source_component_name || "-" }}</td>
                <td>{{ subProduction.source_order_line_no || "-" }}</td>
                <td><status-chip :value="subProduction.status" /></td>
                <td class="text-right">{{ formatQuantity(subProduction.planned_quantity_total) }}</td>
                <td class="text-right">{{ formatQuantity(subProduction.produced_quantity_total) }}</td>
                <td>
                  <v-chip :color="availabilityColor(subProduction)" size="small" variant="tonal">
                    {{ availabilityLabel(subProduction) }}
                  </v-chip>
                </td>
                <td>
                  <v-chip size="small" variant="tonal">{{ tasksLabel(subProduction.tasks_status) }}</v-chip>
                </td>
                <td class="table-actions text-right" @click.stop>
                  <v-btn icon="mdi-open-in-new" size="small" variant="text" @click="openOrder(subProduction.id)" />
                </td>
              </tr>
            </tbody>
          </v-table>
          <empty-state v-else title="Подпроизводств пока нет" />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="isSubProductionsDialogOpen = false">Закрыть</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isReservePreviewDialogOpen" max-width="760">
      <v-card>
        <v-card-title>Подтвердить резерв строки</v-card-title>
        <v-card-text v-if="selectedReserveLine">
          <div class="dialog-summary">
            Строка {{ selectedReserveLine.line_no }} · {{ selectedReserveLine.item_name }}
          </div>
          <v-progress-linear v-if="isReservePreviewLoading" indeterminate class="mb-3" />
          <v-table v-else-if="reservePreviewOperations.length" density="compact">
            <thead>
              <tr>
                <th>Операция</th>
                <th>Номенклатура</th>
                <th>Склад</th>
                <th class="text-right">Было</th>
                <th class="text-right">Операция</th>
                <th class="text-right">Станет</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(operation, index) in reservePreviewOperations" :key="index">
                <td>{{ getOperationLabel(operation.operation) }}</td>
                <td>{{ operation.item_name }}</td>
                <td>{{ operation.warehouse_code }}</td>
                <td class="text-right">{{ formatQuantity(operation.quantity_before) }}</td>
                <td
                  class="text-right"
                  :class="{
                    'text-success': operation.direction === 'in',
                    'text-error': operation.direction === 'out',
                  }"
                >
                  {{ formatOperationQuantity(operation.direction, operation.quantity) }}
                </td>
                <td class="text-right">{{ formatQuantity(operation.quantity_after) }}</td>
              </tr>
            </tbody>
          </v-table>
          <v-alert v-else type="info" variant="tonal" density="compact">
            Новых складских операций для резерва не ожидается.
          </v-alert>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="isReserveSaving" @click="isReservePreviewDialogOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canUseProductionActions" :loading="isReserveSaving" @click="submitReserveLine">Подтвердить</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isCancelReserveDialogOpen" max-width="760">
      <v-card>
        <v-card-title>Вы хотите отменить резерв?</v-card-title>
        <v-card-text v-if="selectedReserveLine">
          <div class="dialog-summary">
            Строка {{ selectedReserveLine.line_no }} · {{ selectedReserveLine.item_name }}
          </div>
          <v-progress-linear v-if="isCancelReservePreviewLoading" indeterminate class="mb-3" />
          <v-table v-else-if="cancelReservePreviewOperations.length" density="compact">
            <thead>
              <tr>
                <th>Операция</th>
                <th>Номенклатура</th>
                <th>Склад</th>
                <th class="text-right">Было</th>
                <th class="text-right">Операция</th>
                <th class="text-right">Станет</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(operation, index) in cancelReservePreviewOperations" :key="index">
                <td>{{ getOperationLabel(operation.operation) }}</td>
                <td>{{ operation.item_name }}</td>
                <td>{{ operation.warehouse_code }}</td>
                <td class="text-right">{{ formatQuantity(operation.quantity_before) }}</td>
                <td
                  class="text-right"
                  :class="{
                    'text-success': operation.direction === 'in',
                    'text-error': operation.direction === 'out',
                  }"
                >
                  {{ formatOperationQuantity(operation.direction, operation.quantity) }}
                </td>
                <td class="text-right">{{ formatQuantity(operation.quantity_after) }}</td>
              </tr>
            </tbody>
          </v-table>
          <v-alert v-else type="info" variant="tonal" density="compact">
            Открытых складских операций резерва нет.
          </v-alert>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="isCancelReserveSaving" @click="isCancelReserveDialogOpen = false">Нет</v-btn>
          <v-btn color="primary" :disabled="!canUseProductionActions" :loading="isCancelReserveSaving" @click="submitCancelReserveLine">Да</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isReadyDialogOpen" max-width="760">
      <v-card>
        <v-card-title>Выпустить строку</v-card-title>
        <v-card-text v-if="selectedReadyLine">
          <div class="dialog-summary">
            Строка {{ selectedReadyLine.line_no }} · {{ selectedReadyLine.item_name }}
          </div>
          <div class="dialog-hint">
            Заказано: {{ formatQuantity(selectedReadyLine.planned_quantity) }} · Выпущено: {{ formatQuantity(selectedReadyLine.produced_quantity) }}
          </div>
          <v-text-field
            v-model="readyQuantity"
            label="Количество к выпуску"
            type="number"
            min="0.001"
            step="0.001"
            autofocus
            @focus="selectInputText"
          />
          <v-text-field
            v-if="readyPlacesCountRequired"
            v-model="readyPlacesCount"
            label="Количество мест"
            type="number"
            min="1"
            step="1"
            @focus="selectInputText"
          />
          <v-btn
            class="mb-3"
            size="small"
            variant="tonal"
            :disabled="!canUseProductionActions"
            :loading="isReadyPreviewLoading"
            @click="refreshReadyPreview"
          >
            Обновить расчет
          </v-btn>
          <v-progress-linear v-if="isReadyPreviewLoading" indeterminate class="mb-3" />
          <v-table v-else-if="readyPreviewOperations.length" density="compact">
            <thead>
              <tr>
                <th>Операция</th>
                <th>Номенклатура</th>
                <th>Склад</th>
                <th class="text-right">Было</th>
                <th class="text-right">Операция</th>
                <th class="text-right">Станет</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(operation, index) in readyPreviewOperations" :key="index">
                <td>{{ getOperationLabel(operation.operation) }}</td>
                <td>{{ operation.item_name }}</td>
                <td>{{ operation.warehouse_code }}</td>
                <td class="text-right">{{ formatQuantity(operation.quantity_before) }}</td>
                <td
                  class="text-right"
                  :class="{
                    'text-success': operation.direction === 'in',
                    'text-error': operation.direction === 'out',
                  }"
                >
                  {{ formatOperationQuantity(operation.direction, operation.quantity) }}
                </td>
                <td class="text-right">{{ formatQuantity(operation.quantity_after) }}</td>
              </tr>
            </tbody>
          </v-table>
          <v-alert v-else type="info" variant="tonal" density="compact">
            Складских списаний или приходов для выпуска не ожидается.
          </v-alert>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="isReadySaving" @click="isReadyDialogOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canUseProductionActions || isReadySaving || (readyPlacesCountRequired && !readyPlacesCount)" :loading="isReadySaving" @click="submitReadyLine">Выпустить</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isReverseReadyDialogOpen" max-width="760">
      <v-card>
        <v-card-title>Вы хотите отменить выпуск?</v-card-title>
        <v-card-text v-if="selectedReadyLine">
          <div class="dialog-summary">
            Строка {{ selectedReadyLine.line_no }} · {{ selectedReadyLine.item_name }}
          </div>
          <v-progress-linear v-if="isReverseReadyPreviewLoading" indeterminate class="mb-3" />
          <v-table v-else-if="reverseReadyPreviewOperations.length" density="compact">
            <thead>
              <tr>
                <th>Операция</th>
                <th>Номенклатура</th>
                <th>Склад</th>
                <th class="text-right">Было</th>
                <th class="text-right">Операция</th>
                <th class="text-right">Станет</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(operation, index) in reverseReadyPreviewOperations" :key="index">
                <td>{{ getOperationLabel(operation.operation) }}</td>
                <td>{{ operation.item_name }}</td>
                <td>{{ operation.warehouse_code }}</td>
                <td class="text-right">{{ formatQuantity(operation.quantity_before) }}</td>
                <td
                  class="text-right"
                  :class="{
                    'text-success': operation.direction === 'in',
                    'text-error': operation.direction === 'out',
                  }"
                >
                  {{ formatOperationQuantity(operation.direction, operation.quantity) }}
                </td>
                <td class="text-right">{{ formatQuantity(operation.quantity_after) }}</td>
              </tr>
            </tbody>
          </v-table>
          <v-alert v-else type="info" variant="tonal" density="compact">
            Складских операций для отмены выпуска не ожидается.
          </v-alert>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="isReverseReadySaving" @click="isReverseReadyDialogOpen = false">Нет</v-btn>
          <v-btn color="primary" :disabled="!canUseProductionActions" :loading="isReverseReadySaving" @click="submitReverseReadyLine">Да</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isShipmentDialogOpen" max-width="520">
      <v-card>
        <v-card-title>Отгрузить строку</v-card-title>
        <v-card-text v-if="selectedShipmentLine">
          <div class="dialog-summary">
            Строка {{ selectedShipmentLine.line_no }} · {{ selectedShipmentLine.item_name }}
          </div>
          <div class="dialog-hint">
            Заказано: {{ formatQuantity(selectedShipmentLine.planned_quantity) }} · Отгружено: {{ formatQuantity(selectedShipmentLine.shipped_quantity) }}
          </div>
          <v-text-field
            v-model="shipmentQuantity"
            label="Количество к отгрузке"
            type="number"
            min="0.001"
            step="0.001"
            autofocus
            @focus="selectInputText"
          />
          <v-text-field v-model="shipmentNotes" label="Комментарий" />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="isShipmentSaving" @click="isShipmentDialogOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canUseProductionActions" :loading="isShipmentSaving" @click="submitShipment">Отгрузить</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isStockDialogOpen" max-width="520">
      <v-card>
        <v-card-title>{{ stockActionMode === "receipt" ? "Приход компонента" : "Корректировка остатка" }}</v-card-title>
        <v-card-text v-if="selectedStockRequirement">
          <div class="dialog-summary">
            {{ selectedStockRequirement.item_name }} · {{ selectedStockRequirement.supply_warehouse_code }}
          </div>
          <v-text-field
            v-model="stockQuantity"
            :label="stockActionMode === 'receipt' ? 'Количество к приходу' : 'Фактический остаток'"
            type="number"
            min="0"
            step="0.001"
            @focus="selectInputText"
          />
          <v-text-field v-model="stockComment" label="Комментарий" />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="isStockSaving" @click="isStockDialogOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canUseProductionActions" :loading="isStockSaving" @click="submitStockAction">Провести</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isProductionDialogOpen" max-width="560">
      <v-card>
        <v-card-title>Создать под-производство</v-card-title>
        <v-card-text v-if="selectedProductionRequirement">
          <div class="dialog-summary">
            {{ selectedProductionRequirement.item_name }} · выпуск на {{ selectedProductionRequirement.supply_warehouse_code }}
          </div>
          <div class="dialog-hint">
            Дефицит: {{ formatQuantity(selectedProductionRequirement.production_shortage_quantity || selectedProductionRequirement.remaining_shortage_quantity) }} ·
            Рекомендовано: {{ suggestedProductionQuantityLabel(selectedProductionRequirement.suggested_production_quantity) }}
          </div>
          <v-text-field
            v-model="productionQuantity"
            label="Количество"
            type="number"
            min="0.001"
            step="0.001"
            @focus="selectInputText"
          />
          <v-textarea v-model="productionNotes" label="Заметка" rows="2" auto-grow />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="isProductionSaving" @click="isProductionDialogOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canUseProductionActions" :loading="isProductionSaving" @click="submitSubProduction">Создать</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
}

.order-title-row {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.order-title-row .page-title {
  margin: 0;
}

.production-detail--due-today,
.production-detail--overdue {
  border-radius: 8px;
  padding: 10px 12px;
}

.production-detail--due-today {
  background: var(--erp-warning-soft);
  border: 1px solid var(--erp-warning-border);
}

.production-detail--overdue {
  background: var(--erp-danger-subtle);
  border: 1px solid var(--erp-danger-border);
}

.card-title-row {
  align-items: center;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

:deep(.v-navigation-drawer--right) {
  background: var(--erp-surface-muted);
  border-left: 1px solid var(--erp-border-control);
  box-shadow: var(--erp-shadow-panel-side);
}

.order-chat-drawer {
  display: grid;
  gap: 18px;
  padding: 20px;
}

.order-chat-drawer__header {
  align-items: flex-start;
  display: flex;
  gap: 16px;
  justify-content: space-between;
}

.order-chat-drawer__eyebrow {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.order-chat-drawer__header h2 {
  color: var(--erp-text-strong);
  font-size: 22px;
  line-height: 1.2;
  margin: 4px 0 2px;
}

.order-chat-drawer__header p {
  color: var(--erp-text-medium);
  margin: 0;
}

.sub-production-actions {
  align-items: center;
  display: inline-flex;
  flex-wrap: nowrap;
  gap: 6px;
  justify-content: flex-end;
}

.sub-productions-table,
.clickable-row {
  cursor: pointer;
}

.order-summary-bar,
.microelectronics-summary-card,
.production-lines-card {
  margin-bottom: 12px;
}

.production-detail-section {
  background: var(--erp-surface-muted);
  border: 1px solid var(--erp-border-control);
  border-radius: 8px;
  display: grid;
  gap: 12px;
  margin-bottom: 16px;
  padding: 12px;
}

.production-detail-section--availability,
.production-detail-section--tasks {
  height: 100%;
}

.production-detail-section > .order-summary-bar,
.production-detail-section > .microelectronics-summary-card,
.production-detail-section > .production-lines-card,
.production-detail-section > .dense-table {
  margin-bottom: 0;
}

.production-detail-split-row {
  margin-top: -4px;
}

.order-summary-row {
  align-items: center;
  display: grid;
  gap: 10px 14px;
  grid-template-columns: repeat(auto-fit, minmax(128px, 1fr));
  padding: 12px 16px !important;
}

.order-summary-item {
  min-width: 0;
}

.order-summary-item--wide {
  min-width: 160px;
}

.order-summary-item--notes {
  min-width: 140px;
}

.order-summary-item span {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
}

.order-summary-item strong {
  color: var(--erp-text-strong);
  display: block;
  font-size: 14px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.readiness-summary {
  align-items: center;
  display: inline-flex !important;
  gap: 7px;
}

.microelectronics-summary-row {
  display: grid;
  gap: 10px 14px;
  grid-template-columns: repeat(6, minmax(110px, 1fr));
  padding: 12px 16px !important;
}

.microelectronics-summary-row--notes {
  grid-template-columns: 1fr;
}

.microelectronics-summary-item {
  min-width: 0;
}

.microelectronics-summary-item--wide {
  grid-column: span 2;
}

.microelectronics-summary-item span {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
}

.microelectronics-summary-item strong {
  color: var(--erp-text-strong);
  display: block;
  font-size: 14px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.dialog-summary {
  color: var(--erp-text-soft);
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 12px;
}

.dialog-hint {
  color: var(--erp-text-muted);
  font-size: 13px;
  margin-bottom: 12px;
}

.task-actions-col {
  text-align: center;
  white-space: nowrap;
  width: 72px;
}

.task-assignee-col {
  min-width: 190px;
  width: 36%;
}

.task-status-col {
  white-space: nowrap;
  width: 82px;
}

.task-quantity-col {
  white-space: nowrap;
  width: 56px;
}

.software-task-date-col {
  white-space: nowrap;
  width: 96px;
}

.task-kpi-grid {
  display: grid;
  gap: 8px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  padding: 0 16px 10px;
}

.task-kpi {
  border-radius: 8px;
  cursor: pointer;
  display: grid;
  gap: 8px;
  min-height: 76px;
  min-width: 0;
  padding: 10px;
  text-align: left;
}

.task-kpi .metric-card__top {
  margin-bottom: 0;
}

.task-kpi--active {
  background: var(--erp-muted-soft) !important;
  border-color: var(--erp-border-strong) !important;
}

.task-kpi__icon {
  align-items: center;
  display: inline-flex;
  height: 32px;
  justify-content: center;
  width: 32px;
}

.task-kpi__value {
  color: var(--erp-text-strong);
  font-size: 22px;
  font-weight: 650;
  line-height: 1;
  white-space: nowrap;
}

.task-table-stack {
  display: grid;
  gap: 18px;
  padding: 0 16px 16px;
}

.task-table-section h3 {
  color: var(--erp-text-soft);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.3;
  margin: 0 0 8px;
}

.task-placeholder {
  align-items: center;
  background: var(--erp-surface-subtle);
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  color: var(--erp-text-muted);
  display: flex;
  gap: 10px;
  min-height: 82px;
  padding: 12px;
}

.task-placeholder strong {
  color: var(--erp-text-soft);
  display: block;
  font-size: 14px;
  line-height: 1.3;
}

.task-placeholder span {
  display: block;
  font-size: 12px;
  line-height: 1.35;
}

.task-title-actions,
.software-task-flags,
.software-task-drawer__actions {
  align-items: center;
  display: flex;
  gap: 8px;
}

.task-title-actions {
  flex-wrap: wrap;
  justify-content: flex-end;
}

.software-task-drawer {
  display: grid;
  gap: 16px;
  padding: 20px;
}

.software-task-drawer__header {
  align-items: flex-start;
  display: flex;
  gap: 16px;
  justify-content: space-between;
}

.software-task-drawer__eyebrow {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.software-task-drawer__header h2 {
  color: var(--erp-text-strong);
  font-size: 22px;
  line-height: 1.2;
  margin: 4px 0 2px;
}

.software-task-drawer__header p {
  color: var(--erp-text-medium);
  margin: 0;
}

.software-task-form {
  display: grid;
  gap: 10px 12px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.software-task-form__wide,
.software-task-flags {
  grid-column: 1 / -1;
}

.software-task-drawer__actions {
  justify-content: flex-end;
}

.line-stage-strip {
  align-items: center;
  display: inline-flex;
  gap: 4px;
  min-width: 108px;
  white-space: nowrap;
}

.line-stage {
  align-items: center;
  background: var(--erp-surface-subtle);
  border: 1px solid var(--erp-border-muted);
  border-radius: 999px;
  color: var(--erp-text-subtle);
  display: inline-flex;
  height: 24px;
  justify-content: center;
  width: 24px;
}

.line-stage--active {
  background: var(--erp-info-subtle);
  border-color: var(--erp-info-border-strong);
  color: var(--erp-link);
}

.line-stage--done {
  background: var(--erp-success-subtle);
  border-color: var(--erp-success-border-strong);
  color: var(--erp-success-text);
}

.line-stage--warning {
  background: var(--erp-warning-subtle);
  border-color: var(--erp-warning-border);
  color: var(--erp-warning-text);
}

.line-stage--error {
  background: var(--erp-danger-subtle);
  border-color: var(--erp-danger-border);
  color: var(--erp-danger-text);
}

.line-stage--pending {
  background: var(--erp-surface-subtle);
  border-color: var(--erp-border-muted);
  color: var(--erp-text-subtle);
}

.workflow-strip {
  display: grid;
  gap: 8px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-bottom: 12px;
}

.workflow-step {
  align-items: center;
  background: var(--erp-surface-subtle);
  border: 1px solid var(--erp-border-muted);
  border-radius: 6px;
  display: flex;
  gap: 10px;
  min-height: 58px;
  padding: 10px 12px;
}

.workflow-step strong {
  color: var(--erp-text-strong);
  display: block;
  font-size: 13px;
  font-weight: 700;
}

.workflow-step span {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  line-height: 1.3;
}

.workflow-marker {
  border-radius: 999px;
  flex: 0 0 10px;
  height: 10px;
  width: 10px;
}

.workflow-step--pending .workflow-marker {
  background: var(--erp-text-subtle);
}

.workflow-step--active {
  background: var(--erp-info-subtle);
  border-color: var(--erp-info-border-muted);
}

.workflow-step--active .workflow-marker {
  background: var(--erp-info-accent);
}

.workflow-step--warning {
  background: var(--erp-warning-subtle);
  border-color: var(--erp-warning-border);
}

.workflow-step--warning .workflow-marker {
  background: var(--erp-warning-strong);
}

.workflow-step--done {
  background: var(--erp-success-subtle);
  border-color: var(--erp-success-border-strong);
}

.workflow-step--done .workflow-marker {
  background: var(--erp-success-accent);
}

.readiness-dot {
  border-radius: 999px;
  display: inline-block;
  height: 9px;
  width: 9px;
}

.readiness-dot--muted {
  background: var(--erp-text-subtle);
}

.readiness-dot--active {
  background: var(--erp-info-accent);
}

.readiness-dot--mixed {
  background: var(--erp-warning-accent);
}

.readiness-dot--done {
  background: var(--erp-success-accent);
}

@media (max-width: 960px) {
  .workflow-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .order-summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .microelectronics-summary-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .task-kpi-grid {
    grid-template-columns: 1fr;
  }

  .software-task-form {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 600px) {
  .workflow-strip {
    grid-template-columns: 1fr;
  }

  .order-summary-row {
    grid-template-columns: 1fr;
  }

  .microelectronics-summary-row {
    grid-template-columns: 1fr;
  }

  .microelectronics-summary-item--wide {
    grid-column: auto;
  }
}
</style>
