<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { listUsers, type Employee } from "@/api/accounts"
import { listAllItems, type Item } from "@/api/catalog"
import { listRoomsPage } from "@/api/messaging"
import {
  createRepairTask,
  createRepairRequest,
  deleteRepairRequest,
  deleteRepairRequestFile,
  generateRepairDiagnosticsAct,
  listRepairRequestEvents,
  listRepairRequestFiles,
  listRepairRequestsPage,
  markRepairRequestAwaitingCustomerApproval,
  recordRepairUnitSalesDecision,
  sendRepairRequestToSales,
  shipRepairRequest,
  updateRepairRequest,
  updateRepairUnitDiagnostics,
  updateRepairTaskStatus,
  type RepairCustomerDecision,
  type RepairLineStatus,
  type RepairRequest,
  type RepairRequestEvent,
  type RepairRequestLine,
  type RepairRequestLinePayload,
  type RepairRequestStatus,
  type RepairTask,
  type RepairTaskStatus,
  type RepairUnit,
  type RepairUnitStatus,
  type RepairWarrantyStatus,
  uploadRepairRequestFiles,
} from "@/api/repairs"
import type { FileAttachment } from "@/api/purchasing"
import BusinessEventHistoryList from "@/components/BusinessEventHistoryList.vue"
import DetailDrawer from "@/components/DetailDrawer.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import ObjectDiscussion from "@/components/ObjectDiscussion.vue"
import { hasRole } from "@/router/roles"
import { useAuthStore } from "@/stores/auth"
import { selectInputText } from "@/utils/formInputs"
import { historyActorName, type BusinessHistoryEvent } from "@/utils/history"
import { userDisplayName, userDisplayNameFromFields } from "@/utils/users"

const auth = useAuthStore()
type RepairUnitDiagnosticsField = "defect_description" | "failure_reason" | "repair_recommendation" | "warranty_status"
const diagnosticsFieldLabels: Record<RepairUnitDiagnosticsField, string> = {
  defect_description: "описание дефектов",
  failure_reason: "причина неисправности",
  repair_recommendation: "рекомендации к ремонту",
  warranty_status: "случай",
}
const requests = ref<RepairRequest[]>([])
const selectedRequest = ref<RepairRequest | null>(null)
const requestEvents = ref<RepairRequestEvent[]>([])
const repairFiles = ref<FileAttachment[]>([])
const requestFiles = ref<File[]>([])
const deletingFileIds = ref<number[]>([])
const isLoading = ref(false)
const isEventsLoading = ref(false)
const isCreateDialogOpen = ref(false)
const isCreating = ref(false)
const errorMessage = ref("")
const createErrorMessage = ref("")
const repairItems = ref<Item[]>([])
const repairSalesUsers = ref<Employee[]>([])
const repairEmployeeUsers = ref<Employee[]>([])
const search = ref("")
const statusFilter = ref<RepairRequestStatus | "all">("all")
const drawerTab = ref<"info" | "lines" | "manage" | "tasks" | "files" | "history" | "chat">("info")
const page = ref(1)
const pageSize = ref(25)
const totalRequests = ref(0)
const repairDiscussionUnreadCounts = ref<Record<number, number>>({})
const savingUnitIds = ref<number[]>([])
const isSendingToSales = ref(false)
const isSavingDiagnostics = ref(false)
const diagnosticsDirty = ref(false)
const diagnosticsValidationAttempted = ref(false)
const isMarkingCustomerApproval = ref(false)
const isShippingRequest = ref(false)
const isRecordingSalesDecision = ref(false)
const isSavingRepairTasks = ref(false)
const isGeneratingDiagnosticsAct = ref(false)
const repairTaskAssignees = ref<Record<number, number | null>>({})
const editingRequestId = ref<number | null>(null)
let repairDiscussionUnreadTimer: number | null = null

const emptyCreateForm = () => ({
  display_number: "",
  client_name: "",
  client_contact: "",
  sales_assignee: null as number | null,
  notes: "",
})

const emptyCreateLine = (): RepairRequestLinePayload => ({
  item: null,
  quantity: "1",
  received_condition: "",
  customer_issue: "",
})

const createForm = ref(emptyCreateForm())
const createLines = ref<RepairRequestLinePayload[]>([emptyCreateLine()])
const isEditingRequest = computed(() => editingRequestId.value !== null)
const createDialogTitle = computed(() => (isEditingRequest.value ? "Редактировать заявку на ремонт" : "Новая заявка на ремонт"))
const createDialogSubmitText = computed(() => (isEditingRequest.value ? "Сохранить" : "Создать"))
const historyEvents = computed<BusinessHistoryEvent[]>(() =>
  requestEvents.value.map((event) => ({
    id: event.id,
    actorName: historyActorName(event.actor_full_name, event.actor_username),
    createdAt: event.created_at,
    summary: event.summary,
  })),
)

const requestStatusOptions: Array<{ title: string; value: RepairRequestStatus | "all" }> = [
  { title: "Все", value: "all" },
  { title: "Принято", value: "received" },
  { title: "Диагностика", value: "diagnostics" },
  { title: "Ждет согласования", value: "waiting_sales_decision" },
  { title: "На согласовании", value: "awaiting_customer_approval" },
  { title: "Ремонт согласован", value: "repair_approved" },
  { title: "В работе", value: "in_repair" },
  { title: "Готово к выдаче", value: "ready_for_pickup" },
  { title: "Выполнен", value: "completed" },
  { title: "Отгружен", value: "shipped" },
  { title: "Закрыто", value: "closed" },
  { title: "Отменено", value: "cancelled" },
]

const requestStatusLabels: Record<RepairRequestStatus, string> = {
  received: "Принято",
  diagnostics: "Диагностика",
  waiting_sales_decision: "Ждет согласования",
  awaiting_customer_approval: "На согласовании",
  repair_approved: "Ремонт согласован",
  in_repair: "В работе",
  ready_for_pickup: "Готово к выдаче",
  completed: "Выполнен",
  shipped: "Отгружен",
  closed: "Закрыто",
  cancelled: "Отменено",
}

const requestStatusColors: Record<RepairRequestStatus, string> = {
  received: "error",
  diagnostics: "warning",
  waiting_sales_decision: "deep-orange",
  awaiting_customer_approval: "orange",
  repair_approved: "indigo",
  in_repair: "info",
  ready_for_pickup: "success",
  completed: "success",
  shipped: "grey",
  closed: "grey",
  cancelled: "error",
}

const repairWorkflowSteps: Array<{ status: RepairRequestStatus; title: string }> = [
  { status: "received", title: "Принято" },
  { status: "diagnostics", title: "Диагностика" },
  { status: "waiting_sales_decision", title: "Ждет согласования" },
  { status: "awaiting_customer_approval", title: "На согласовании" },
  { status: "repair_approved", title: "Ремонт согласован" },
  { status: "in_repair", title: "В работе" },
  { status: "completed", title: "Выполнен" },
  { status: "shipped", title: "Отгружен" },
]

const lineStatusLabels: Record<RepairLineStatus, string> = {
  received: "Принято",
  diagnostics: "Диагностика",
  warranty_repair: "Гарантийный ремонт",
  waiting_sales_decision: "Ждет согласования",
  approved_repair: "Согласован ремонт",
  repairing: "Ремонт",
  repaired: "Отремонтировано",
  return_unrepaired: "Вернуть без ремонта",
  returned: "Возвращено",
  cancelled: "Отменено",
}

const unitStatusLabels: Record<RepairUnitStatus, string> = {
  received: "Принято",
  diagnostics: "Диагностика",
  waiting_sales_decision: "Ждет согласования",
  approved_repair: "Согласован ремонт",
  repairing: "Ремонт",
  repaired: "Отремонтировано",
  return_unrepaired: "Вернуть без ремонта",
  returned: "Возвращено",
  cancelled: "Отменено",
}

const unitStatusColors: Record<RepairUnitStatus, string> = {
  received: "error",
  diagnostics: "warning",
  waiting_sales_decision: "deep-orange",
  approved_repair: "indigo",
  repairing: "info",
  repaired: "success",
  return_unrepaired: "grey",
  returned: "grey",
  cancelled: "error",
}

const warrantyStatusOptions: Array<{ title: string; value: RepairWarrantyStatus }> = [
  { title: "Не выбрано", value: "unknown" },
  { title: "Гарантийный", value: "warranty" },
  { title: "Не гарантийный", value: "non_warranty" },
]

const warrantyStatusLabels: Record<RepairWarrantyStatus, string> = {
  unknown: "Не выбрано",
  warranty: "Гарантия",
  non_warranty: "Не гарантия",
}

const customerDecisionLabels: Record<RepairCustomerDecision, string> = {
  unknown: "Нет решения",
  repair: "Ремонтировать",
  return_unrepaired: "Вернуть без ремонта",
}

const taskStatusLabels: Record<RepairTaskStatus, string> = {
  new: "Новое",
  assigned: "Назначено",
  in_progress: "В работе",
  paused: "Пауза",
  done: "Готово",
  cancelled: "Отменено",
}

const repairItemTypeLabels: Record<Item["item_type"], string> = {
  material: "Материал",
  semi_finished: "Полуфабрикат",
  product: "Продукт",
}
const pageSizeOptions = [25, 50, 100]
const pageCount = computed(() => Math.max(1, Math.ceil(totalRequests.value / pageSize.value)))
const visibleRange = computed(() => {
  if (totalRequests.value === 0) return "0"
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, totalRequests.value)
  return `${start}-${end}`
})
const isDrawerOpen = computed({
  get: () => Boolean(selectedRequest.value),
  set: (value: boolean) => {
    if (!value) closeDrawer()
  },
})
const selectedLines = computed(() => selectedRequest.value?.lines ?? [])
const selectedUnits = computed(() => selectedLines.value.flatMap((line) => line.units ?? []))
const currentUserRoles = computed(() => auth.currentUser?.roles ?? auth.currentUser?.role)
const isSalesUser = computed(() => hasRole(currentUserRoles.value, "sales") && !hasRole(currentUserRoles.value, "dispatcher"))
const activeWorkflowStatus = computed<RepairRequestStatus>(() => {
  if (!selectedRequest.value) return "received"
  if (selectedRequest.value.status === "ready_for_pickup") return "completed"
  if (selectedRequest.value.status === "closed") return "shipped"
  return selectedRequest.value.status
})
const activeWorkflowIndex = computed(() =>
  repairWorkflowSteps.findIndex((step) => step.status === activeWorkflowStatus.value),
)
const salesUserOptions = computed(() =>
  repairSalesUsers.value.map((employee) => ({
    title: userDisplayName(employee),
    value: employee.id,
  })),
)
const employeeOptions = computed(() =>
  repairEmployeeUsers.value.map((employee) => ({
    title: userDisplayName(employee),
    value: employee.id,
  })),
)
const repairTaskLines = computed(() =>
  selectedLines.value.filter((line) =>
    Boolean(
      line.tasks.length > 0
        || ["warranty_repair", "approved_repair", "repairing", "repaired"].includes(line.status),
    ),
  ),
)
const canShowDiagnosticsActions = computed(() =>
  Boolean(
    selectedRequest.value
      && !isSalesUser.value
      && ["received", "diagnostics"].includes(selectedRequest.value.status),
  ),
)
const canSaveSelectedDiagnostics = computed(() =>
  canShowDiagnosticsActions.value && selectedUnits.value.length > 0 && !isSavingDiagnostics.value,
)
const canSendSelectedRequestToSales = computed(() => {
  if (!canShowDiagnosticsActions.value) return false
  if (!selectedRequest.value || selectedUnits.value.length === 0) return false
  if (isSendingToSales.value || isSavingDiagnostics.value || diagnosticsDirty.value) return false
  return selectedUnits.value.every((unit) => isUnitDiagnosticsComplete(unit))
})
const salesDecisionUnits = computed(() =>
  selectedUnits.value.filter((unit) => unit.status === "waiting_sales_decision"),
)
const canShowSalesDecisionActions = computed(() =>
  Boolean(
    isSalesUser.value
      && selectedRequest.value
      && ["waiting_sales_decision", "awaiting_customer_approval"].includes(selectedRequest.value.status)
      && salesDecisionUnits.value.length > 0,
  ),
)
const canRecordSelectedSalesDecision = computed(() =>
  canShowSalesDecisionActions.value && !isRecordingSalesDecision.value && !isMarkingCustomerApproval.value,
)
const canMarkSelectedCustomerApproval = computed(() =>
  Boolean(
    canShowSalesDecisionActions.value
      && selectedRequest.value?.status === "waiting_sales_decision"
      && !isRecordingSalesDecision.value
      && !isMarkingCustomerApproval.value,
  ),
)
const canShipSelectedRequest = computed(() =>
  Boolean(
    selectedRequest.value
      && !isSalesUser.value
      && ["completed", "ready_for_pickup"].includes(selectedRequest.value.status)
      && !isShippingRequest.value,
  ),
)
const canCreateRequest = computed(() => {
  if (isEditingRequest.value) {
    return Boolean(createForm.value.display_number.trim() && createForm.value.client_name.trim())
  }
  return Boolean(
    createForm.value.display_number.trim()
      && createForm.value.client_name.trim()
      && createLines.value.length > 0
      && createLines.value.every((line) => {
        const quantity = Number(line.quantity)
        return Boolean(line.item && Number.isFinite(quantity) && quantity > 0)
      }),
  )
})
const canSaveRepairTaskAssignments = computed(() =>
  !isSalesUser.value
    && !isSavingRepairTasks.value
    && repairTaskLines.value.some((line) => canAssignRepairTask(line) && Boolean(repairTaskAssignees.value[line.id])),
)
const repairItemOptions = computed(() =>
  repairItems.value.map((item) => ({
    title: `${item.sku} · ${item.name} · ${repairItemTypeLabels[item.item_type]}`,
    value: item.id,
  })),
)

function repairRequestVisibleNumber(request: Pick<RepairRequest, "display_number">) {
  return request.display_number || "-"
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
  })
}

function isWorkflowStepDone(index: number) {
  return activeWorkflowIndex.value >= 0 && index < activeWorkflowIndex.value
}

function isWorkflowStepActive(status: RepairRequestStatus) {
  return activeWorkflowStatus.value === status
}

function lineSummary(request: RepairRequest) {
  const quantity = request.lines.reduce((sum, line) => sum + Number(line.quantity), 0)
  return `${request.lines.length} строк, ${quantity.toLocaleString("ru-RU")} шт.`
}

function equipmentSummary(request: RepairRequest) {
  const firstEquipment = request.lines[0]?.equipment_label || request.lines[0]?.equipment_name || ""
  return request.lines.length > 1 && firstEquipment ? `${firstEquipment}...` : firstEquipment
}

function requestAssigneeLabel(request: RepairRequest) {
  return userDisplayNameFromFields(request.sales_assignee_full_name, request.sales_assignee_username)
}

function repairDiscussionUnreadCount(request: RepairRequest) {
  return repairDiscussionUnreadCounts.value[request.id] ?? 0
}

function repairDiscussionUnreadBadge(request: RepairRequest) {
  const count = repairDiscussionUnreadCount(request)
  return count > 99 ? "99+" : String(count)
}

function syncSelectedRequest() {
  if (!selectedRequest.value) return
  selectedRequest.value = requests.value.find((request) => request.id === selectedRequest.value?.id) ?? null
}

function resetDiagnosticsState() {
  diagnosticsDirty.value = false
  diagnosticsValidationAttempted.value = false
}

async function loadRequests() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const data = await listRepairRequestsPage({
      page: page.value,
      pageSize: pageSize.value,
      search: search.value,
      status: statusFilter.value,
      ordering: "-received_at",
    })
    requests.value = data.results
    totalRequests.value = data.count
    syncSelectedRequest()
    await loadRepairDiscussionUnreadCounts()
  } catch {
    errorMessage.value = "Не удалось загрузить ремонтные заявки."
  } finally {
    isLoading.value = false
  }
}

function reloadFromFirstPage() {
  page.value = 1
  void loadRequests()
}

function setPage(value: number) {
  page.value = value
  void loadRequests()
}

function setPageSize(value: number) {
  pageSize.value = value
  reloadFromFirstPage()
}

async function selectRequest(request: RepairRequest) {
  selectedRequest.value = request
  drawerTab.value = "info"
  requestEvents.value = []
  repairFiles.value = []
  requestFiles.value = []
  deletingFileIds.value = []
  resetDiagnosticsState()
  await Promise.all([loadRequestEvents(request.id), loadRequestFiles(request.id)])
}

function closeDrawer() {
  selectedRequest.value = null
  drawerTab.value = "info"
  requestEvents.value = []
  repairFiles.value = []
  requestFiles.value = []
  deletingFileIds.value = []
  resetDiagnosticsState()
}

function openCreateDialog() {
  editingRequestId.value = null
  createForm.value = emptyCreateForm()
  createLines.value = [emptyCreateLine()]
  createErrorMessage.value = ""
  isCreateDialogOpen.value = true
  void loadRepairItems()
  void loadRepairSalesUsers()
}

function openEditDialog(request: RepairRequest) {
  editingRequestId.value = request.id
  createForm.value = {
    display_number: request.display_number,
    client_name: request.client_name,
    client_contact: request.client_contact,
    sales_assignee: request.sales_assignee,
    notes: request.notes,
  }
  createLines.value = []
  createErrorMessage.value = ""
  isCreateDialogOpen.value = true
  void loadRepairSalesUsers()
}

function closeCreateDialog() {
  if (isCreating.value) return
  isCreateDialogOpen.value = false
  editingRequestId.value = null
}

function addCreateLine() {
  createLines.value.push(emptyCreateLine())
}

function removeCreateLine(index: number) {
  if (createLines.value.length === 1) return
  createLines.value.splice(index, 1)
}

async function loadRepairItems() {
  if (repairItems.value.length > 0) return
  try {
    const [products, materials] = await Promise.all([
      listAllItems({ itemType: "product", ordering: "name" }),
      listAllItems({ itemType: "material", ordering: "name" }),
    ])
    repairItems.value = [...products, ...materials].sort((left, right) =>
      left.name.localeCompare(right.name, "ru"),
    )
  } catch {
    createErrorMessage.value = "Не удалось загрузить список оборудования."
  }
}

async function loadRepairSalesUsers() {
  if (repairSalesUsers.value.length > 0) return
  try {
    repairSalesUsers.value = await listUsers("sales")
  } catch {
    createErrorMessage.value = "Не удалось загрузить список sales."
  }
}

async function loadRepairEmployees() {
  if (repairEmployeeUsers.value.length > 0) return
  try {
    repairEmployeeUsers.value = await listUsers("employee")
  } catch {
    errorMessage.value = "Не удалось загрузить список сотрудников."
  }
}

function openRepairTask(line: RepairRequestLine) {
  return line.tasks.find((task) => !["done", "cancelled"].includes(task.status)) ?? line.tasks[0] ?? null
}

function repairTaskStatusLabel(line: RepairRequestLine) {
  const task = openRepairTask(line)
  return task ? taskStatusLabels[task.status] : ""
}

function repairTaskAssigneeSummary(line: RepairRequestLine) {
  const task = openRepairTask(line)
  return task ? `${userDisplayNameFromFields(task.assignee_full_name, task.assignee_username)} · ${task.planned_quantity} шт.` : ""
}

function isRepairTaskStatus(line: RepairRequestLine, status: RepairTaskStatus) {
  return openRepairTask(line)?.status === status
}

function setLineTaskStatus(line: RepairRequestLine, status: RepairTaskStatus) {
  const task = openRepairTask(line)
  if (task) void setTaskStatus(task, status)
}

function canAssignRepairTask(line: RepairRequestLine) {
  return !openRepairTask(line) && ["warranty_repair", "approved_repair"].includes(line.status)
}

async function saveRepairTaskAssignments() {
  if (!canSaveRepairTaskAssignments.value) return
  isSavingRepairTasks.value = true
  errorMessage.value = ""
  try {
    const linesToAssign = repairTaskLines.value.filter((line) =>
      canAssignRepairTask(line) && Boolean(repairTaskAssignees.value[line.id]),
    )
    for (const line of linesToAssign) {
      await createRepairTask({
        repair_line: line.id,
        assignee: repairTaskAssignees.value[line.id] as number,
      })
    }
    repairTaskAssignees.value = {}
    await loadRequests()
    await loadRequestEvents()
  } catch {
    errorMessage.value = "Не удалось сохранить ремонтные задачи."
    await loadRequests()
    await loadRequestEvents()
  } finally {
    isSavingRepairTasks.value = false
  }
}

async function submitCreateRequest() {
  if (!canCreateRequest.value) return
  isCreating.value = true
  createErrorMessage.value = ""
  try {
    if (isEditingRequest.value && editingRequestId.value !== null) {
      const updated = await updateRepairRequest(editingRequestId.value, {
        display_number: createForm.value.display_number.trim(),
        client_name: createForm.value.client_name.trim(),
        client_contact: createForm.value.client_contact.trim(),
        sales_assignee: createForm.value.sales_assignee,
        notes: createForm.value.notes.trim(),
      })
      await loadRequests()
      selectedRequest.value = requests.value.find((request) => request.id === updated.id) ?? updated
      await Promise.all([loadRequestEvents(updated.id), loadRequestFiles(updated.id)])
      isCreateDialogOpen.value = false
      editingRequestId.value = null
      return
    }

    const created = await createRepairRequest({
      display_number: createForm.value.display_number.trim(),
      client_name: createForm.value.client_name.trim(),
      client_contact: createForm.value.client_contact.trim(),
      sales_assignee: createForm.value.sales_assignee,
      notes: createForm.value.notes.trim(),
      lines: createLines.value.map((line, index) => ({
        line_no: index + 1,
        item: line.item,
        quantity: line.quantity,
        received_condition: line.received_condition?.trim(),
        customer_issue: line.customer_issue?.trim(),
      })),
    })
    search.value = ""
    statusFilter.value = "all"
    page.value = 1
    await loadRequests()
    selectedRequest.value = requests.value.find((request) => request.id === created.id) ?? created
    drawerTab.value = "info"
    await Promise.all([loadRequestEvents(created.id), loadRequestFiles(created.id)])
    isCreateDialogOpen.value = false
    editingRequestId.value = null
  } catch {
    createErrorMessage.value = isEditingRequest.value ? "Не удалось обновить заявку." : "Не удалось создать заявку."
  } finally {
    isCreating.value = false
  }
}

async function removeRequest(request: RepairRequest) {
  errorMessage.value = ""
  try {
    await deleteRepairRequest(request.id)
    if (selectedRequest.value?.id === request.id) closeDrawer()
    await loadRequests()
  } catch {
    errorMessage.value = "Не удалось удалить ремонтную заявку."
  }
}

async function loadRequestEvents(requestId = selectedRequest.value?.id) {
  if (!requestId) return
  isEventsLoading.value = true
  try {
    requestEvents.value = await listRepairRequestEvents(requestId)
  } catch {
    requestEvents.value = []
  } finally {
    isEventsLoading.value = false
  }
}

async function loadRequestFiles(requestId = selectedRequest.value?.id) {
  if (!requestId) return
  try {
    repairFiles.value = await listRepairRequestFiles(requestId)
  } catch {
    repairFiles.value = []
  }
}

async function submitRequestFiles() {
  if (!selectedRequest.value || !requestFiles.value.length) return
  try {
    await uploadRepairRequestFiles(selectedRequest.value.id, requestFiles.value)
    requestFiles.value = []
    await loadRequestFiles(selectedRequest.value.id)
  } catch {
    errorMessage.value = "Не удалось загрузить файлы заявки."
  }
}

async function deleteRequestFile(file: FileAttachment) {
  if (!selectedRequest.value || deletingFileIds.value.includes(file.id)) return
  deletingFileIds.value = [...deletingFileIds.value, file.id]
  try {
    await deleteRepairRequestFile(selectedRequest.value.id, file.id)
    await loadRequestFiles(selectedRequest.value.id)
  } catch {
    errorMessage.value = "Не удалось удалить файл заявки."
  } finally {
    deletingFileIds.value = deletingFileIds.value.filter((id) => id !== file.id)
  }
}

async function generateSelectedDiagnosticsAct() {
  if (!selectedRequest.value || isGeneratingDiagnosticsAct.value) return
  isGeneratingDiagnosticsAct.value = true
  errorMessage.value = ""
  try {
    await generateRepairDiagnosticsAct(selectedRequest.value.id)
    await Promise.all([loadRequestFiles(selectedRequest.value.id), loadRequestEvents(selectedRequest.value.id)])
  } catch {
    errorMessage.value = "Не удалось сформировать акт диагностики."
  } finally {
    isGeneratingDiagnosticsAct.value = false
  }
}

function isUnitDiagnosticsComplete(unit: RepairUnit) {
  return Boolean(
    unit.defect_description.trim()
      && unit.failure_reason.trim()
      && unit.repair_recommendation.trim()
      && unit.warranty_status !== "unknown",
  )
}

function isDiagnosticsFieldFilled(unit: RepairUnit, field: RepairUnitDiagnosticsField) {
  if (field === "warranty_status") return unit.warranty_status !== "unknown"
  return Boolean(unit[field].trim())
}

function isDiagnosticsFieldInvalid(unit: RepairUnit, field: RepairUnitDiagnosticsField) {
  return diagnosticsValidationAttempted.value && !isDiagnosticsFieldFilled(unit, field)
}

function isUnitDiagnosticsInvalid(unit: RepairUnit) {
  return diagnosticsValidationAttempted.value && !isUnitDiagnosticsComplete(unit)
}

function missingDiagnosticsLabels(unit: RepairUnit) {
  return (Object.keys(diagnosticsFieldLabels) as RepairUnitDiagnosticsField[])
    .filter((field) => !isDiagnosticsFieldFilled(unit, field))
    .map((field) => diagnosticsFieldLabels[field])
}

function markDiagnosticsDirty() {
  if (!canShowDiagnosticsActions.value) return
  diagnosticsDirty.value = true
}

function isUnitSaving(unit: RepairUnit) {
  return savingUnitIds.value.includes(unit.id)
}

function setUnitSaving(unit: RepairUnit, value: boolean) {
  savingUnitIds.value = value
    ? [...savingUnitIds.value, unit.id]
    : savingUnitIds.value.filter((id) => id !== unit.id)
}

async function saveSelectedRequestDiagnostics() {
  if (!selectedRequest.value || !canSaveSelectedDiagnostics.value) return
  const units = [...selectedUnits.value]
  const isCompleteAfterSave = units.every((unit) => isUnitDiagnosticsComplete(unit))
  diagnosticsValidationAttempted.value = true
  isSavingDiagnostics.value = true
  units.forEach((unit) => setUnitSaving(unit, true))
  errorMessage.value = ""
  try {
    await Promise.all(
      units.map((unit) =>
        updateRepairUnitDiagnostics(unit.id, {
          defect_description: unit.defect_description,
          failure_reason: unit.failure_reason,
          repair_recommendation: unit.repair_recommendation,
          warranty_status: unit.warranty_status,
        }),
      ),
    )
    await loadRequests()
    await loadRequestEvents()
    diagnosticsDirty.value = false
    diagnosticsValidationAttempted.value = !isCompleteAfterSave
  } catch {
    errorMessage.value = "Не удалось сохранить диагностику изделий."
  } finally {
    units.forEach((unit) => setUnitSaving(unit, false))
    isSavingDiagnostics.value = false
  }
}

async function sendSelectedRequestToSales() {
  if (!selectedRequest.value || !canSendSelectedRequestToSales.value) return
  isSendingToSales.value = true
  errorMessage.value = ""
  try {
    await sendRepairRequestToSales(selectedRequest.value.id)
    await loadRequests()
    await loadRequestEvents()
  } catch {
    errorMessage.value = "Не удалось отправить заявку на согласование sales."
  } finally {
    isSendingToSales.value = false
  }
}

async function recordSelectedSalesDecision(decision: Exclude<RepairCustomerDecision, "unknown">, reason: string) {
  if (!canRecordSelectedSalesDecision.value) return
  const units = [...salesDecisionUnits.value]
  isRecordingSalesDecision.value = true
  units.forEach((unit) => setUnitSaving(unit, true))
  errorMessage.value = ""
  try {
    for (const unit of units) {
      await recordRepairUnitSalesDecision(unit.id, { decision, reason })
    }
  } catch {
    errorMessage.value = "Не удалось записать решение sales по ремонту."
  } finally {
    await loadRequests()
    await loadRequestEvents()
    units.forEach((unit) => setUnitSaving(unit, false))
    isRecordingSalesDecision.value = false
  }
}

async function markSelectedRequestAwaitingCustomerApproval() {
  if (!selectedRequest.value || !canMarkSelectedCustomerApproval.value) return
  isMarkingCustomerApproval.value = true
  errorMessage.value = ""
  try {
    await markRepairRequestAwaitingCustomerApproval(selectedRequest.value.id)
    await loadRequests()
    await loadRequestEvents()
  } catch {
    errorMessage.value = "Не удалось перевести ремонт в статус согласования с клиентом."
  } finally {
    isMarkingCustomerApproval.value = false
  }
}

async function approveSelectedRepairUnits() {
  await recordSelectedSalesDecision("repair", "Ремонт согласован sales")
}

async function cancelSelectedRepairUnits() {
  await recordSelectedSalesDecision("return_unrepaired", "Ремонт не согласован sales")
}

async function shipSelectedRequest() {
  if (!selectedRequest.value || !canShipSelectedRequest.value) return
  isShippingRequest.value = true
  errorMessage.value = ""
  try {
    await shipRepairRequest(selectedRequest.value.id)
    await loadRequests()
    await loadRequestEvents()
  } catch {
    errorMessage.value = "Не удалось отметить ремонтную заявку как отгруженную."
  } finally {
    isShippingRequest.value = false
  }
}

async function setTaskStatus(task: RepairTask, status: RepairTaskStatus) {
  try {
    await updateRepairTaskStatus(task.id, {
      status,
      quantity_done: status === "done" ? task.planned_quantity : undefined,
    })
    await loadRequests()
    await loadRequestEvents()
  } catch {
    errorMessage.value = "Не удалось обновить статус ремонтной задачи."
  }
}

async function loadRepairDiscussionUnreadCounts() {
  try {
    const pageData = await listRoomsPage({ pageSize: 200, ordering: "-updated_at" })
    const counts: Record<number, number> = {}
    pageData.results.forEach((room) => {
      if (room.target?.type === "repair_request") counts[room.target.id] = room.unread_count
    })
    if (selectedRequest.value && drawerTab.value === "chat") counts[selectedRequest.value.id] = 0
    repairDiscussionUnreadCounts.value = counts
  } catch {
    repairDiscussionUnreadCounts.value = {}
  }
}

function startRepairDiscussionUnreadPolling() {
  stopRepairDiscussionUnreadPolling()
  repairDiscussionUnreadTimer = window.setInterval(() => {
    void loadRepairDiscussionUnreadCounts()
  }, 5000)
}

function stopRepairDiscussionUnreadPolling() {
  if (repairDiscussionUnreadTimer !== null) {
    window.clearInterval(repairDiscussionUnreadTimer)
    repairDiscussionUnreadTimer = null
  }
}

watch(drawerTab, (tab) => {
  if (tab === "tasks") void loadRepairEmployees()
  if (drawerTab.value === 'history') void loadRequestEvents()
  if (tab === "chat" && selectedRequest.value) {
    repairDiscussionUnreadCounts.value = {
      ...repairDiscussionUnreadCounts.value,
      [selectedRequest.value.id]: 0,
    }
  }
})

onMounted(async () => {
  await loadRequests()
  startRepairDiscussionUnreadPolling()
})

onBeforeUnmount(() => {
  stopRepairDiscussionUnreadPolling()
})
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Ремонт</h1>
      </div>
      <div class="repair-actions">
        <v-text-field v-model="search" density="compact" hide-details label="Поиск" prepend-inner-icon="mdi-magnify" @update:model-value="reloadFromFirstPage" />
        <v-btn variant="tonal" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadRequests">Обновить</v-btn>
        <v-btn color="primary" prepend-icon="mdi-plus" @click="openCreateDialog">Заявка</v-btn>
      </div>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-3">
      {{ errorMessage }}
    </v-alert>

    <v-card class="dense-table">
      <v-card-title class="repair-card-title">
        <div>
          <span>Заявки</span>
          <span class="list-count">{{ visibleRange }} из {{ totalRequests }}</span>
        </div>
        <div class="repair-filters">
          <v-select v-model="statusFilter" :items="requestStatusOptions" density="compact" hide-details label="Статус" @update:model-value="reloadFromFirstPage" />
        </div>
      </v-card-title>
      <v-table density="compact">
        <thead>
          <tr>
            <th>Заявка</th>
            <th>Клиент</th>
            <th>Получено</th>
            <th>Статус</th>
            <th>Оборудование</th>
            <th>Ответственный</th>
            <th>Ремонтники</th>
            <th class="table-actions" aria-label="Действия"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="request in requests" :key="request.id" class="clickable-row" @click="selectRequest(request)">
            <td>
              <strong>{{ repairRequestVisibleNumber(request) }}</strong>
              <div class="muted-cell">{{ lineSummary(request) }}</div>
            </td>
            <td>
              <strong>{{ request.client_name }}</strong>
              <div class="muted-cell">{{ request.client_contact || "-" }}</div>
            </td>
            <td>{{ formatDate(request.received_at) }}</td>
            <td>
              <v-chip :color="requestStatusColors[request.status]" size="small" variant="tonal">
                {{ requestStatusLabels[request.status] }}
              </v-chip>
            </td>
            <td class="equipment-cell">
              <span class="equipment-cell__summary">{{ equipmentSummary(request) || "-" }}</span>
            </td>
            <td>{{ requestAssigneeLabel(request) }}</td>
            <td>
              {{
                request.lines
                  .flatMap((line) => line.tasks.map((task) => userDisplayNameFromFields(task.assignee_full_name, task.assignee_username, "")))
                  .filter(Boolean)
                .join(", ") || "-"
              }}
            </td>
            <td class="table-actions" @click.stop>
              <v-menu location="bottom end">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    icon="mdi-dots-horizontal"
                    size="small"
                    variant="text"
                    aria-label="Действия ремонтной заявки"
                  />
                </template>
                <v-list density="compact">
                  <v-list-item prepend-icon="mdi-pencil" title="Редактировать" @click="openEditDialog(request)" />
                  <v-list-item base-color="error" prepend-icon="mdi-delete-outline" title="Удалить" @click="removeRequest(request)" />
                </v-list>
              </v-menu>
            </td>
          </tr>
        </tbody>
      </v-table>
      <v-card-actions class="list-pagination">
        <v-select :model-value="pageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setPageSize(Number($event))" />
        <v-spacer />
        <v-pagination :model-value="page" :length="pageCount" :total-visible="5" density="compact" @update:model-value="setPage" />
      </v-card-actions>
    </v-card>

    <v-dialog v-model="isCreateDialogOpen" max-width="720">
      <v-card>
        <v-form @submit.prevent="submitCreateRequest">
          <v-card-title>{{ createDialogTitle }}</v-card-title>
          <v-card-text>
            <v-alert v-if="createErrorMessage" type="error" variant="tonal" density="compact" class="mb-3">
              {{ createErrorMessage }}
            </v-alert>
            <div class="create-grid">
              <v-text-field v-model="createForm.display_number" label="Номер заявки" density="compact" required />
              <v-text-field v-model="createForm.client_name" label="Клиент" density="compact" required />
              <v-text-field v-model="createForm.client_contact" label="Контакт" density="compact" />
              <v-select v-model="createForm.sales_assignee" :items="salesUserOptions" label="Sales" density="compact" clearable />
              <v-textarea v-model="createForm.notes" label="Комментарий к заявке" density="compact" rows="2" class="create-grid__wide" />
            </div>
            <div v-if="!isEditingRequest" class="create-lines">
              <div class="create-lines__header">
                <strong>Оборудование</strong>
                <v-btn size="small" variant="tonal" prepend-icon="mdi-plus" @click="addCreateLine">Строка</v-btn>
              </div>
              <article v-for="(line, index) in createLines" :key="index" class="create-line-row">
                <v-autocomplete
                  v-model="line.item"
                  :items="repairItemOptions"
                  density="compact"
                  hide-details
                  label="Оборудование"
                  required
                />
                <v-text-field
                  v-model="line.quantity"
                  density="compact"
                  hide-details
                  label="Количество"
                  min="0.001"
                  required
                  step="0.001"
                  type="number"
                  @focus="selectInputText"
                />
                <v-btn
                  icon="mdi-delete-outline"
                  variant="text"
                  color="error"
                  :disabled="createLines.length === 1"
                  aria-label="Удалить строку"
                  @click="removeCreateLine(index)"
                />
                <v-textarea v-model="line.customer_issue" label="Неисправность со слов клиента" density="compact" rows="2" />
                <v-textarea v-model="line.received_condition" label="Состояние при приемке" density="compact" rows="2" />
              </article>
            </div>
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <v-btn variant="text" :disabled="isCreating" @click="closeCreateDialog">Отмена</v-btn>
            <v-btn color="primary" type="submit" :loading="isCreating" :disabled="!canCreateRequest">{{ createDialogSubmitText }}</v-btn>
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>

    <DetailDrawer
      v-if="selectedRequest"
      v-model="isDrawerOpen"
      eyebrow="Ремонтная заявка"
      :title="selectedRequest.client_name"
      :subtitle="repairRequestVisibleNumber(selectedRequest)"
      width="720"
      @close="closeDrawer"
    >
      <template #meta>
        <v-chip :color="requestStatusColors[selectedRequest.status]" size="small" variant="tonal">
          {{ requestStatusLabels[selectedRequest.status] }}
        </v-chip>
        <span>{{ formatDate(selectedRequest.received_at) }}</span>
      </template>
      <template #actions>
        <v-btn prepend-icon="mdi-pencil" variant="tonal" @click="openEditDialog(selectedRequest)">Редактировать</v-btn>
      </template>
      <template #tabs>
        <v-tabs v-model="drawerTab" density="comfortable">
          <v-tab value="info">Информация</v-tab>
          <v-tab value="lines">Оборудование</v-tab>
          <v-tab value="manage">Управление</v-tab>
          <v-tab value="tasks">Задачи</v-tab>
          <v-tab value="files">Файлы</v-tab>
          <v-tab value="history">История</v-tab>
          <v-tab value="chat">
            Чат
            <v-badge
              v-if="repairDiscussionUnreadCount(selectedRequest) > 0"
              :content="repairDiscussionUnreadBadge(selectedRequest)"
              color="error"
              inline
            />
          </v-tab>
        </v-tabs>
      </template>

      <v-window v-model="drawerTab">
          <v-window-item value="info">
            <div class="drawer-info-grid">
              <div>
                <span>Клиент</span>
                <strong>{{ selectedRequest.client_name }}</strong>
              </div>
              <div>
                <span>Контакт</span>
                <strong>{{ selectedRequest.client_contact || "-" }}</strong>
              </div>
              <div>
                <span>Принял</span>
                <strong>{{ userDisplayNameFromFields(selectedRequest.accepted_by_full_name, selectedRequest.accepted_by_username) }}</strong>
              </div>
              <div>
                <span>Sales</span>
                <strong>{{ requestAssigneeLabel(selectedRequest) }}</strong>
              </div>
            </div>
            <div class="drawer-info-field drawer-info-field--wide">
              <span>Комментарий</span>
              <p>{{ selectedRequest.notes || "-" }}</p>
            </div>
            <div class="workflow-panel">
              <div
                v-for="(step, index) in repairWorkflowSteps"
                :key="step.status"
                class="workflow-step"
                :class="{
                  'workflow-step--active': isWorkflowStepActive(step.status),
                  'workflow-step--done': isWorkflowStepDone(index),
                }"
              >
                <span>{{ index + 1 }}</span>
                <strong>{{ step.title }}</strong>
              </div>
            </div>
            <div class="drawer-danger-zone">
              <div>
                <span>Удаление</span>
                <p>Удаляет ремонтную заявку вместе со строками, файлами и историей.</p>
              </div>
              <v-btn color="error" prepend-icon="mdi-delete-outline" variant="tonal" @click="removeRequest(selectedRequest)">
                Удалить заявку
              </v-btn>
            </div>
          </v-window-item>

          <v-window-item value="lines">
            <div class="line-list">
              <div v-if="canShowSalesDecisionActions || canShowDiagnosticsActions" class="line-list__toolbar">
                <div v-if="canShowSalesDecisionActions" class="sales-decision-actions">
                  <v-btn
                    color="warning"
                    variant="tonal"
                    prepend-icon="mdi-clock-outline"
                    :loading="isMarkingCustomerApproval"
                    :disabled="!canMarkSelectedCustomerApproval"
                    @click="markSelectedRequestAwaitingCustomerApproval"
                  >
                    На согласовании
                  </v-btn>
                  <v-btn
                    color="success"
                    prepend-icon="mdi-check-circle-outline"
                    :loading="isRecordingSalesDecision"
                    :disabled="!canRecordSelectedSalesDecision"
                    @click="approveSelectedRepairUnits"
                  >
                    Запустить
                  </v-btn>
                  <v-btn
                    color="error"
                    variant="tonal"
                    prepend-icon="mdi-close-circle-outline"
                    :loading="isRecordingSalesDecision"
                    :disabled="!canRecordSelectedSalesDecision"
                    @click="cancelSelectedRepairUnits"
                  >
                    Отменить
                  </v-btn>
                </div>
                <div v-else-if="canShowDiagnosticsActions" class="diagnostics-actions">
                  <v-btn
                    variant="tonal"
                    prepend-icon="mdi-content-save-outline"
                    :loading="isSavingDiagnostics"
                    :disabled="!canSaveSelectedDiagnostics"
                    @click="saveSelectedRequestDiagnostics"
                  >
                    Сохранить диагностику
                  </v-btn>
                  <v-btn
                    color="primary"
                    prepend-icon="mdi-account-tie-outline"
                    :loading="isSendingToSales"
                    :disabled="!canSendSelectedRequestToSales"
                    @click="sendSelectedRequestToSales"
                  >
                    Отправить в sales
                  </v-btn>
                </div>
              </div>
              <article v-for="line in selectedLines" :key="line.id" class="line-group">
                <div>
                  <strong>{{ line.line_no }}. {{ line.equipment_label }}</strong>
                  <p>{{ line.customer_issue || line.received_condition || "-" }}</p>
                </div>
                <div class="line-row__status">
                  <v-chip size="small" variant="tonal">{{ lineStatusLabels[line.status] }}</v-chip>
                  <span>{{ line.quantity }} шт.</span>
                </div>
                <div class="unit-list">
                  <article
                    v-for="unit in line.units"
                    :key="unit.id"
                    class="unit-row"
                    :class="{ 'unit-row--invalid': isUnitDiagnosticsInvalid(unit) }"
                  >
                    <div class="unit-row__header">
                      <div>
                        <strong>{{ unit.number }}</strong>
                        <span>{{ unit.equipment_label }}</span>
                      </div>
                      <div class="unit-row__chips">
                        <v-chip :color="unitStatusColors[unit.status]" size="small" variant="tonal">
                          {{ unitStatusLabels[unit.status] }}
                        </v-chip>
                        <v-chip size="small" variant="tonal">
                          {{ warrantyStatusLabels[unit.warranty_status] }}
                        </v-chip>
                        <v-chip v-if="unit.customer_decision !== 'unknown'" size="small" variant="tonal">
                          {{ customerDecisionLabels[unit.customer_decision] }}
                        </v-chip>
                      </div>
                    </div>
                    <div class="unit-row__grid">
                      <v-textarea
                        v-model="unit.defect_description"
                        label="Описание дефектов"
                        density="compact"
                        rows="2"
                        hide-details
                        :readonly="!canShowDiagnosticsActions"
                        :error="isDiagnosticsFieldInvalid(unit, 'defect_description')"
                        @update:model-value="markDiagnosticsDirty"
                      />
                      <v-textarea
                        v-model="unit.failure_reason"
                        label="Причина неисправности"
                        density="compact"
                        rows="2"
                        hide-details
                        :readonly="!canShowDiagnosticsActions"
                        :error="isDiagnosticsFieldInvalid(unit, 'failure_reason')"
                        @update:model-value="markDiagnosticsDirty"
                      />
                      <v-textarea
                        v-model="unit.repair_recommendation"
                        label="Рекомендации к ремонту"
                        density="compact"
                        rows="2"
                        hide-details
                        :readonly="!canShowDiagnosticsActions"
                        :error="isDiagnosticsFieldInvalid(unit, 'repair_recommendation')"
                        @update:model-value="markDiagnosticsDirty"
                      />
                      <v-select
                        v-model="unit.warranty_status"
                        :items="warrantyStatusOptions"
                        label="Случай"
                        density="compact"
                        hide-details
                        :disabled="!canShowDiagnosticsActions"
                        :error="isDiagnosticsFieldInvalid(unit, 'warranty_status')"
                        @update:model-value="markDiagnosticsDirty"
                      />
                    </div>
                    <div v-if="isUnitDiagnosticsInvalid(unit)" class="unit-row__validation">
                      Заполните: {{ missingDiagnosticsLabels(unit).join(', ') }}
                    </div>
                  </article>
                  <v-alert v-if="line.units.length === 0" type="info" variant="tonal" density="compact">
                    Изделия для этой строки пока не созданы.
                  </v-alert>
                </div>
              </article>
            </div>
          </v-window-item>

          <v-window-item value="manage">
            <div class="manage-panel">
              <h3>Действия по заявке</h3>
              <v-btn
                v-if="canShipSelectedRequest"
                color="primary"
                prepend-icon="mdi-truck-check-outline"
                :loading="isShippingRequest"
                @click="shipSelectedRequest"
              >
                Отгружен
              </v-btn>
              <v-alert v-else type="info" variant="tonal" density="compact">
                Для текущего статуса действий по заявке нет.
              </v-alert>
            </div>
          </v-window-item>

          <v-window-item value="tasks">
            <div class="task-list">
              <div v-if="repairTaskLines.length > 0 && !isSalesUser" class="task-list__toolbar">
                <v-btn
                  color="primary"
                  prepend-icon="mdi-account-check-outline"
                  :loading="isSavingRepairTasks"
                  :disabled="!canSaveRepairTaskAssignments"
                  @click="saveRepairTaskAssignments"
                >
                  Сохранить задачи
                </v-btn>
              </div>
              <article v-for="line in repairTaskLines" :key="line.id" class="task-row">
                <div>
                  <strong>{{ line.line_no }}. {{ line.equipment_label }}</strong>
                  <p>{{ line.quantity }} шт. · {{ lineStatusLabels[line.status] }}</p>
                </div>
                <v-chip v-if="openRepairTask(line)" size="small" variant="tonal">
                  {{ repairTaskStatusLabel(line) }}
                </v-chip>
                <v-chip v-else size="small" color="warning" variant="tonal">
                  Не назначено
                </v-chip>
                <div class="task-row__actions">
                  <template v-if="openRepairTask(line)">
                    <span>{{ repairTaskAssigneeSummary(line) }}</span>
                    <v-btn
                      size="small"
                      variant="tonal"
                      :disabled="isRepairTaskStatus(line, 'in_progress')"
                      @click="setLineTaskStatus(line, 'in_progress')"
                    >
                      В работу
                    </v-btn>
                    <v-btn
                      size="small"
                      color="success"
                      variant="tonal"
                      :disabled="isRepairTaskStatus(line, 'done')"
                      @click="setLineTaskStatus(line, 'done')"
                    >
                      Готово
                    </v-btn>
                  </template>
                  <v-select
                    v-else-if="canAssignRepairTask(line)"
                    v-model="repairTaskAssignees[line.id]"
                    :items="employeeOptions"
                    density="compact"
                    hide-details
                    label="Ответственный"
                    min-width="220"
                    :disabled="isSavingRepairTasks"
                  />
                  <span v-else>Строка пока не готова к назначению.</span>
                </div>
              </article>
              <v-alert v-if="repairTaskLines.length === 0" type="info" variant="tonal" density="compact">
                Строк для ремонта пока нет. Они появятся после гарантии или согласования sales.
              </v-alert>
            </div>
          </v-window-item>

          <v-window-item value="files">
            <div class="detail-block repair-files-section">
              <span>Файлы заявки</span>
              <v-btn
                v-if="!isSalesUser"
                variant="tonal"
                prepend-icon="mdi-file-document-outline"
                :loading="isGeneratingDiagnosticsAct"
                @click="generateSelectedDiagnosticsAct"
              >
                Акт диагностики
              </v-btn>
              <FileAttachmentList
                :deleting-ids="deletingFileIds"
                empty-text="Прикрепленных файлов пока нет."
                :files="repairFiles"
                @delete="deleteRequestFile"
              />
              <v-file-input v-model="requestFiles" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы заявки" />
              <v-btn variant="tonal" prepend-icon="mdi-upload-outline" :disabled="!requestFiles.length" @click="submitRequestFiles">Загрузить</v-btn>
            </div>
          </v-window-item>

          <v-window-item value="history">
            <div class="repair-history-tab">
              <v-progress-linear v-if="isEventsLoading" indeterminate color="primary" />
              <BusinessEventHistoryList v-else :events="historyEvents" />
              <v-alert v-if="!isEventsLoading && historyEvents.length === 0" type="info" variant="tonal">
                История пока пуста.
              </v-alert>
            </div>
          </v-window-item>

          <v-window-item value="chat">
            <ObjectDiscussion
              v-if="drawerTab === 'chat'"
              target-type="repair_request"
              :target-id="selectedRequest.id"
              title="Обсуждение ремонта"
            />
          </v-window-item>
      </v-window>
    </DetailDrawer>
  </section>
</template>

<style scoped>
.repair-actions {
  align-items: center;
  display: grid;
  gap: 8px;
  grid-template-columns: minmax(220px, 320px) auto auto;
}

.repair-card-title {
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.repair-filters {
  display: grid;
  grid-template-columns: minmax(180px, 220px);
}

.list-count {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 500;
  margin-top: 2px;
}

.list-pagination {
  align-items: center;
  border-top: 1px solid var(--erp-border-muted);
  display: flex;
  gap: 12px;
  padding: 10px 16px;
}

.create-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.create-grid__wide {
  grid-column: 1 / -1;
}

.create-lines {
  display: grid;
  gap: 10px;
  margin-top: 12px;
}

.create-lines__header {
  align-items: center;
  display: flex;
  justify-content: space-between;
}

.create-line-row {
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  display: grid;
  gap: 10px;
  grid-template-columns: minmax(240px, 1fr) minmax(120px, 160px) auto;
  padding: 12px;
}

.create-line-row :deep(.v-textarea) {
  grid-column: 1 / -1;
}

.clickable-row {
  cursor: pointer;
}

.muted-cell {
  color: var(--erp-text-muted);
  font-size: 12px;
}

.equipment-cell {
  max-width: 420px;
}

.equipment-cell__summary {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.table-actions {
  white-space: nowrap;
  width: 48px;
}

.repair-drawer {
  display: grid;
  gap: 18px;
  padding: 20px;
}

.repair-drawer__header {
  align-items: flex-start;
  display: flex;
  gap: 16px;
  justify-content: space-between;
}

.drawer-header-actions {
  align-items: center;
  display: flex;
  flex: 0 0 auto;
  gap: 6px;
}

.repair-drawer__eyebrow {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.repair-drawer__header h2 {
  color: var(--erp-text-strong);
  font-size: 22px;
  line-height: 1.2;
  margin: 4px 0 8px;
}

.repair-drawer__meta {
  align-items: center;
  color: var(--erp-text-medium);
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.repair-drawer__content {
  min-height: 420px;
}

.detail-block,
.workflow-panel,
.line-row,
.task-row {
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  padding: 12px;
}

.detail-block span {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  margin-bottom: 4px;
}

.detail-block p,
.line-row p,
.task-row p {
  color: var(--erp-text-strong);
  margin: 0;
}

.repair-files-section {
  display: grid;
  gap: 10px;
}

.manage-panel {
  display: grid;
  gap: 12px;
}

.manage-panel h3 {
  color: var(--erp-text-soft);
  font-size: 14px;
  font-weight: 700;
  margin: 0;
}

.file-list {
  display: grid;
  gap: 6px;
}

.file-list a {
  color: var(--erp-text-soft);
  font-weight: 600;
  text-decoration: none;
}

.file-list a:hover {
  color: var(--erp-link);
}

.workflow-panel {
  display: grid;
  gap: 8px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-top: 12px;
}

.workflow-step {
  align-items: center;
  color: var(--erp-text-muted);
  display: flex;
  gap: 8px;
  min-width: 0;
}

.workflow-step span {
  align-items: center;
  background: var(--erp-surface-neutral);
  border-radius: 999px;
  color: var(--erp-text-muted);
  display: inline-flex;
  flex: 0 0 24px;
  font-size: 12px;
  font-weight: 700;
  height: 24px;
  justify-content: center;
}

.workflow-step strong {
  font-size: 12px;
  line-height: 1.2;
}

.workflow-step--done span {
  background: var(--erp-success-tint);
  color: var(--erp-success-text);
}

.workflow-step--active {
  color: var(--erp-link);
}

.workflow-step--active span {
  background: var(--erp-info-tint);
  color: var(--erp-link);
}

.line-list,
.task-list {
  display: grid;
  gap: 10px;
}

.line-list__toolbar {
  align-items: center;
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  display: flex;
  gap: 12px;
  justify-content: flex-end;
  padding: 12px;
}

.diagnostics-actions,
.sales-decision-actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.line-group,
.line-row,
.task-row {
  align-items: start;
  display: grid;
  gap: 12px;
}

.line-row {
  grid-template-columns: minmax(0, 1fr) auto;
}

.line-group {
  background: var(--erp-surface);
  grid-template-columns: minmax(0, 1fr) auto;
}

.line-group .unit-list {
  grid-column: 1 / -1;
}

.task-row {
  grid-template-columns: minmax(0, 1fr) auto auto;
}

.line-row__status,
.line-row__actions,
.task-row__actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.line-row__status {
  justify-content: flex-end;
}

.line-row__actions {
  grid-column: 1 / -1;
}

.unit-list {
  display: grid;
  gap: 10px;
}

.unit-row {
  background: var(--erp-surface-muted);
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  display: grid;
  gap: 10px;
  padding: 12px;
}

.unit-row--invalid {
  background: var(--erp-danger-tint);
  border-color: var(--erp-danger-border-strong);
  box-shadow: var(--erp-shadow-focus-danger);
}

.unit-row__header,
.unit-row__chips,
.unit-row__actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.unit-row__header {
  justify-content: space-between;
}

.unit-row__header span {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
}

.unit-row__grid {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.unit-row__actions {
  display: grid;
  grid-template-columns: auto;
  justify-content: start;
}

.unit-row__validation {
  color: var(--erp-danger-text);
  font-size: 12px;
  font-weight: 600;
}

@media (max-width: 760px) {
  .repair-actions,
  .repair-card-title,
  .create-grid,
  .create-line-row,
  .workflow-panel,
  .line-list__toolbar,
  .line-group,
  .line-row,
  .task-row,
  .unit-row__grid,
  .unit-row__actions {
    grid-template-columns: 1fr;
  }

  .line-list__toolbar {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
