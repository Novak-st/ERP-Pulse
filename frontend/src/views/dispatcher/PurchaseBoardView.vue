<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"

import { listItemsPage, type Item } from "@/api/catalog"
import { listUsers, type Employee } from "@/api/accounts"
import { createLogisticsTask, type LogisticsStatus } from "@/api/logistics"
import { getObjectRoom, listRoomsPage } from "@/api/messaging"
import BusinessEventHistoryList from "@/components/BusinessEventHistoryList.vue"
import ObjectDiscussion from "@/components/ObjectDiscussion.vue"
import {
  confirmPurchaseReceipt,
  createPurchaseRequest,
  deletePurchaseRequest,
  deletePurchaseFile,
  listPurchaseEvents,
  listPurchaseRequestsPage,
  listPurchaseFiles,
  listPurchaseTags,
  uploadPurchaseFiles,
  updatePurchaseRequest,
  type FileAttachment,
  type PurchaseRequest,
  type PurchaseRequestEvent,
  type PurchaseRequestLine,
  type PurchaseStatus,
  type PurchaseTag,
} from "@/api/purchasing"
import { listWarehouses, type Warehouse } from "@/api/warehouses"
import DetailDrawer from "@/components/DetailDrawer.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import { canActInModule, moduleActionScope } from "@/router/access"
import { useAuthStore } from "@/stores/auth"
import { emptyNumberToNull, selectInputText } from "@/utils/formInputs"
import { formatQuantity } from "@/utils/formatters"
import { historyActorName, type BusinessHistoryEvent } from "@/utils/history"
import { userDisplayName, userDisplayNameFromFields } from "@/utils/users"

const auth = useAuthStore()

const statusColumns: Array<{ value: PurchaseStatus; title: string }> = [
  { value: "new", title: "Новые" },
  { value: "processing", title: "В обработке" },
  { value: "in_work", title: "В работе" },
  { value: "delivery", title: "Доставка" },
  { value: "pickup", title: "Самовывоз" },
  { value: "received", title: "Получено" },
  { value: "closed", title: "Закрыто" },
  { value: "cancelled", title: "Отменено" },
]

const requests = ref<PurchaseRequest[]>([])
const users = ref<Employee[]>([])
const logisticsUsers = ref<Employee[]>([])
const tags = ref<PurchaseTag[]>([])
const items = ref<Item[]>([])
const warehouses = ref<Warehouse[]>([])
const selectedRequest = ref<PurchaseRequest | null>(null)
const requestDetailTab = ref<"info" | "manage" | "files" | "history" | "chat">("info")
const search = ref("")
const showOnlyMine = ref(false)
const errorMessage = ref("")
const successMessage = ref("")
const isLoading = ref(false)
const isCreateOpen = ref(false)
const isEditingRequest = ref(false)
const editingRequestId = ref<number | null>(null)
const isLogisticsOpen = ref(false)
const purchaseBoard = ref<HTMLElement | null>(null)
const draggedRequestId = ref<number | null>(null)
const isBoardPanning = ref(false)
const receiptQuantities = ref<Record<number, string>>({})
const receiptComment = ref("")
const purchaseEvents = ref<PurchaseRequestEvent[]>([])
const purchaseFiles = ref<FileAttachment[]>([])
const requestFiles = ref<File[]>([])
const requestDialogFiles = ref<File[]>([])
const deletingFileIds = ref<number[]>([])
const isDeletingPurchaseRequest = ref(false)
const purchaseRequestUnreadCount = ref(0)
const purchaseUnreadByRequestId = ref<Record<number, number>>({})

const emptyLine = () => ({ item: 0, warehouse: 0, ordered_quantity: "1.000", notes: "" })
const createForm = reactive({
  title: "",
  due_date: null as string | null,
  assignees: [] as number[],
  tags: [] as number[],
  notes: "",
  lines: [emptyLine()],
})
const logisticsForm = reactive({
  assignee: 0,
  pickup_date: "",
  address_text: "",
  contact_text: "",
  notes: "",
})

const userOptions = computed(() =>
  users.value.map((user) => ({
    title: userDisplayName(user),
    value: user.id,
  })),
)
const tagOptions = computed(() => tags.value.map((tag) => ({ title: tag.name, value: tag.id })))
const itemOptions = computed(() => items.value.map((item) => ({ title: `${item.sku} · ${item.name}`, value: item.id })))
const warehouseOptions = computed(() =>
  warehouses.value.map((warehouse) => ({ title: `${warehouse.code} · ${warehouse.name}`, value: warehouse.id })),
)
const logisticsUserOptions = computed(() =>
  logisticsUsers.value.map((user) => ({ title: userDisplayName(user), value: user.id })),
)
const purchaseActionScope = computed(() => moduleActionScope(auth.moduleAccess, "purchases"))
const canUsePurchaseActions = computed(() => canActInModule(auth.moduleAccess, "purchases"))
const visibleRequests = computed(() =>
  showOnlyMine.value ? requests.value.filter(isRequestRelatedToCurrentUser) : requests.value,
)
const totalRequests = computed(() => visibleRequests.value.length)
const selectedLineCount = computed(() => selectedRequest.value?.lines.length ?? 0)
const requestDialogTitle = computed(() => (isEditingRequest.value ? "Редактирование закупочной заявки" : "Новая закупочная заявка"))
const requestDialogSubmitText = computed(() => (isEditingRequest.value ? "Сохранить" : "Создать"))
const canEditRequestLines = computed(() => !isEditingRequest.value || !selectedRequest.value || !requestHasReceipts(selectedRequest.value))
const isReceiptActionAvailable = computed(() => selectedRequest.value?.status === "received")
const isLogisticsActionAvailable = computed(() => selectedRequest.value?.status === "pickup")
const canManageSelectedRequest = computed(() => selectedRequest.value ? canManageRequest(selectedRequest.value) : false)
const isDetailDrawerOpen = computed({
  get: () => Boolean(selectedRequest.value),
  set: (value) => {
    if (!value) {
      selectedRequest.value = null
      requestDetailTab.value = "info"
      purchaseRequestUnreadCount.value = 0
    }
  },
})
const purchaseRequestUnreadBadge = computed(() =>
  purchaseRequestUnreadCount.value > 99 ? "99+" : String(purchaseRequestUnreadCount.value),
)

let boardPanPointerId: number | null = null
let boardPanStartX = 0
let boardPanStartScrollLeft = 0
let purchaseRequestUnreadTimer: number | null = null

function assigneeNames(ids: number[]) {
  return ids
    .map((id) => users.value.find((user) => user.id === id))
    .filter(Boolean)
    .map((user) => userDisplayName(user))
    .join(", ")
}

function tagRows(ids: number[]) {
  return ids.map((id) => tags.value.find((tag) => tag.id === id)).filter(Boolean) as PurchaseTag[]
}

function tagColor(tag: PurchaseTag) {
  return tag.color || "primary"
}

function isRequestRelatedToCurrentUser(request: PurchaseRequest) {
  const currentUserId = auth.currentUser?.id
  if (!currentUserId) return true
  return request.created_by === currentUserId || request.assignees.includes(currentUserId)
}

function canManageRequest(request: PurchaseRequest) {
  if (purchaseActionScope.value === "all") return true
  if (purchaseActionScope.value === "own") return isRequestRelatedToCurrentUser(request)
  return false
}

function logisticsStatusLabel(status: LogisticsStatus) {
  return {
    assigned: "Назначена",
    in_work: "В работе",
    delivered: "Доставлено",
  }[status]
}

function logisticsStatusColor(status: LogisticsStatus) {
  return {
    assigned: "primary",
    in_work: "warning",
    delivered: "success",
  }[status]
}

function statusTitle(status: unknown) {
  return statusColumns.find((column) => column.value === status)?.title ?? String(status || "-")
}

function eventTitle(event: PurchaseRequestEvent) {
  return event.summary || {
    created: "Заявка создана",
    updated: "Заявка изменена",
    status_changed: "Статус заявки изменен",
    receipt_confirmed: "Приход подтвержден",
    logistics_task_created: "Задача логистике создана",
    logistics_status_changed: "Статус задачи логистики изменен",
  }[event.event_type]
}

function eventDetail(event: PurchaseRequestEvent) {
  if (event.event_type === "status_changed") {
    return `${statusTitle(event.metadata.from)} -> ${statusTitle(event.metadata.to)}`
  }
  if (event.event_type === "receipt_confirmed") {
    return `Принято ${formatQuantity(event.metadata.total_quantity as string | number | null | undefined)}`
  }
  if (event.event_type === "logistics_status_changed") {
    return `${logisticsStatusLabel(event.metadata.from as LogisticsStatus)} -> ${logisticsStatusLabel(event.metadata.to as LogisticsStatus)}`
  }
  if (event.event_type === "updated" && Array.isArray(event.metadata.fields)) {
    return `Поля: ${event.metadata.fields.join(", ")}`
  }
  return ""
}

const historyEvents = computed<BusinessHistoryEvent[]>(() =>
  purchaseEvents.value.map((event) => ({
    id: event.id,
    actorName: historyActorName(event.actor_full_name, event.actor_username),
    createdAt: event.created_at,
    summary: eventTitle(event),
    detail: eventDetail(event),
  })),
)

function columnRequests(status: PurchaseStatus) {
  return visibleRequests.value.filter((request) => request.status === status)
}

function requestTitle(request: PurchaseRequest) {
  return request.title || requestSummary(request)
}

function requestSummary(request: PurchaseRequest) {
  const firstLine = request.lines[0]
  if (!firstLine) return "Без позиций"
  return firstLine.item_name
}

function todayDateKey() {
  const today = new Date()
  const year = today.getFullYear()
  const month = String(today.getMonth() + 1).padStart(2, "0")
  const day = String(today.getDate()).padStart(2, "0")
  return `${year}-${month}-${day}`
}

function dueDateColor(value: string | null) {
  if (!value) return "grey"
  const today = todayDateKey()
  if (today < value) return "grey"
  if (today === value) return "warning"
  return "error"
}

function receiptProgress(request: PurchaseRequest) {
  const ordered = request.lines.reduce((sum, line) => sum + Number(line.ordered_quantity), 0)
  const received = request.lines.reduce((sum, line) => sum + Number(line.received_quantity), 0)
  if (!ordered) return 0
  return Math.round((received / ordered) * 100)
}

function requestHasReceipts(request: PurchaseRequest) {
  return request.lines.some((line) => Number(line.received_quantity) > 0)
}

function hasReceiptProgress(request: PurchaseRequest) {
  return requestHasReceipts(request)
}

function isReceiptComplete(request: PurchaseRequest) {
  return request.lines.length > 0 && request.lines.every((line) => Number(line.remaining_quantity) <= 0)
}

function receiptQuantitySummary(request: PurchaseRequest) {
  const ordered = request.lines.reduce((sum, line) => sum + Number(line.ordered_quantity), 0)
  const received = request.lines.reduce((sum, line) => sum + Number(line.received_quantity), 0)
  const remaining = request.lines.reduce((sum, line) => sum + Math.max(Number(line.remaining_quantity), 0), 0)
  return {
    ordered,
    received,
    remaining,
  }
}

function lineProgress(line: PurchaseRequestLine) {
  return `${formatQuantity(line.received_quantity)} / ${formatQuantity(line.ordered_quantity)}`
}

function purchaseUnreadBadge(requestId: number) {
  const count = purchaseUnreadByRequestId.value[requestId] ?? 0
  return count > 99 ? "99+" : String(count)
}

function formatDate(value: string | null) {
  if (!value) return "-"
  return new Date(`${value}T00:00:00`).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" })
}

function formatDateTime(value: string | null) {
  if (!value) return "-"
  return new Date(value).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit" })
}

function resetCreateForm() {
  createForm.title = ""
  createForm.due_date = null
  createForm.assignees = []
  createForm.tags = []
  createForm.notes = ""
  createForm.lines = [emptyLine()]
  requestDialogFiles.value = []
}

function openCreateDialog() {
  if (!canUsePurchaseActions.value) return
  isEditingRequest.value = false
  editingRequestId.value = null
  resetCreateForm()
  isCreateOpen.value = true
}

function openEditDialog() {
  if (!selectedRequest.value) return
  if (!canManageRequest(selectedRequest.value)) return
  isEditingRequest.value = true
  editingRequestId.value = selectedRequest.value.id
  createForm.title = selectedRequest.value.title
  createForm.due_date = selectedRequest.value.due_date
  createForm.assignees = [...selectedRequest.value.assignees]
  createForm.tags = [...selectedRequest.value.tags]
  createForm.notes = selectedRequest.value.notes
  createForm.lines = selectedRequest.value.lines.map((line) => ({
    item: line.item,
    warehouse: line.warehouse,
    ordered_quantity: line.ordered_quantity,
    notes: line.notes,
  }))
  if (!createForm.lines.length) createForm.lines = [emptyLine()]
  isCreateOpen.value = true
}

function closeRequestDialog() {
  isCreateOpen.value = false
  isEditingRequest.value = false
  editingRequestId.value = null
  resetCreateForm()
}

function selectRequest(request: PurchaseRequest) {
  selectedRequest.value = request
  requestDetailTab.value = "info"
  purchaseRequestUnreadCount.value = 0
  receiptQuantities.value = Object.fromEntries(
    request.lines.map((line) => [line.id, line.remaining_quantity === "0.000" ? "" : line.remaining_quantity]),
  )
  receiptComment.value = ""
  requestFiles.value = []
  purchaseFiles.value = []
  purchaseEvents.value = []
  deletingFileIds.value = []
  purchaseRequestUnreadCount.value = purchaseUnreadByRequestId.value[request.id] ?? 0
  void loadRequestConversation(request.id)
  void loadPurchaseRequestUnreadCount(request.id)
}

async function loadRequestConversation(requestId: number) {
  try {
    const [files, events] = await Promise.all([
      listPurchaseFiles(requestId),
      listPurchaseEvents(requestId),
    ])
    if (selectedRequest.value?.id !== requestId) return
    purchaseFiles.value = files
    purchaseEvents.value = events
  } catch {
    errorMessage.value = "Не удалось загрузить файлы и историю заявки."
  }
}

async function loadPurchaseRequestUnreadCount(requestId = selectedRequest.value?.id) {
  if (!requestId || requestDetailTab.value === "chat") return
  try {
    const room = await getObjectRoom("purchase_request", requestId)
    if (selectedRequest.value?.id !== requestId) return
    purchaseRequestUnreadCount.value = room.unread_count
    purchaseUnreadByRequestId.value = {
      ...purchaseUnreadByRequestId.value,
      [requestId]: room.unread_count,
    }
  } catch {
    if (selectedRequest.value?.id === requestId) {
      purchaseRequestUnreadCount.value = 0
      purchaseUnreadByRequestId.value = {
        ...purchaseUnreadByRequestId.value,
        [requestId]: 0,
      }
    }
  }
}

async function loadPurchaseUnreadCounts() {
  try {
    const page = await listRoomsPage({ pageSize: 200, ordering: "-updated_at" })
    const unreadByRequest: Record<number, number> = {}
    for (const room of page.results) {
      if (room.target?.type === "purchase_request") {
        unreadByRequest[room.target.id] = room.unread_count
      }
    }
    purchaseUnreadByRequestId.value = unreadByRequest
    if (selectedRequest.value && requestDetailTab.value !== "chat") {
      purchaseRequestUnreadCount.value = unreadByRequest[selectedRequest.value.id] ?? 0
    }
  } catch {
    // Keep the last known unread counts on transient API errors.
  }
}

function startPurchaseRequestUnreadPolling() {
  stopPurchaseRequestUnreadPolling()
  purchaseRequestUnreadTimer = window.setInterval(() => {
    void loadPurchaseRequestUnreadCount()
  }, 5000)
}

function stopPurchaseRequestUnreadPolling() {
  if (purchaseRequestUnreadTimer !== null) {
    window.clearInterval(purchaseRequestUnreadTimer)
    purchaseRequestUnreadTimer = null
  }
}

async function loadBoard() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const data = await listPurchaseRequestsPage({
      pageSize: 200,
      search: search.value,
      ordering: "-created_at",
    })
    requests.value = data.results
    if (selectedRequest.value) {
      selectedRequest.value = requests.value.find((request) => request.id === selectedRequest.value?.id) ?? null
    }
    await loadPurchaseUnreadCounts()
  } catch {
    errorMessage.value = "Не удалось загрузить закупочные заявки."
  } finally {
    isLoading.value = false
  }
}

async function loadDictionaries() {
  const [userRows, logisticsUserRows, tagRowsResult, itemPage, warehouseRows] = await Promise.all([
    listUsers(),
    listUsers({ primaryRole: "logistics" }),
    listPurchaseTags(),
    listItemsPage({ pageSize: 1000, ordering: "name" }),
    listWarehouses(),
  ])
  users.value = userRows
  logisticsUsers.value = logisticsUserRows
  tags.value = tagRowsResult
  items.value = itemPage.results
  warehouses.value = warehouseRows
  logisticsForm.assignee = logisticsUserOptions.value[0]?.value ?? 0
  logisticsForm.pickup_date = new Date().toISOString().slice(0, 10)
}

async function submitRequest() {
  if (!canUsePurchaseActions.value) return
  if (isEditingRequest.value && selectedRequest.value && !canManageRequest(selectedRequest.value)) return
  errorMessage.value = ""
  try {
    const lines = createForm.lines.filter((line) => line.item && line.warehouse)
    const basePayload = {
      title: createForm.title,
      assignees: createForm.assignees,
      tags: createForm.tags,
      due_date: createForm.due_date,
      notes: createForm.notes,
      cancellation_reason: "",
    }
    const request =
      isEditingRequest.value && editingRequestId.value
        ? await updatePurchaseRequest(editingRequestId.value, canEditRequestLines.value ? { ...basePayload, lines } : basePayload)
        : await createPurchaseRequest({ ...basePayload, status: "new", lines })
    if (requestDialogFiles.value.length) await uploadPurchaseFiles(request.id, requestDialogFiles.value)
    successMessage.value = isEditingRequest.value
      ? `Заявка ${requestTitle(request)} обновлена.`
      : `Заявка ${requestTitle(request)} создана.`
    closeRequestDialog()
    await loadBoard()
    const row = requests.value.find((row) => row.id === request.id)
    if (row) selectRequest(row)
  } catch {
    errorMessage.value = isEditingRequest.value
      ? "Не удалось обновить закупочную заявку."
      : "Не удалось создать закупочную заявку."
  }
}

async function updateStatus(status: PurchaseStatus) {
  if (!selectedRequest.value) return
  if (!canManageRequest(selectedRequest.value)) return
  await moveRequestToStatus(selectedRequest.value, status)
}

async function moveRequestToStatus(request: PurchaseRequest, status: PurchaseStatus) {
  if (!canManageRequest(request)) return
  if (request.status === status) return
  try {
    const updated = await updatePurchaseRequest(request.id, { status })
    successMessage.value = `Статус ${requestTitle(updated)} обновлен.`
    await loadBoard()
    const row = requests.value.find((request) => request.id === updated.id)
    if (row && selectedRequest.value?.id === updated.id) selectRequest(row)
  } catch {
    errorMessage.value = "Не удалось обновить статус."
  }
}

async function removePurchaseRequest(request: PurchaseRequest) {
  if (!canManageRequest(request)) return
  isDeletingPurchaseRequest.value = true
  errorMessage.value = ""
  try {
    await deletePurchaseRequest(request.id)
    selectedRequest.value = null
    successMessage.value = `Заявка ${request.number} удалена.`
    await loadBoard()
  } catch {
    errorMessage.value = "Не удалось удалить закупочную заявку."
  } finally {
    isDeletingPurchaseRequest.value = false
  }
}

function startDrag(request: PurchaseRequest, event: DragEvent) {
  draggedRequestId.value = request.id
  event.dataTransfer?.setData("text/plain", String(request.id))
  if (event.dataTransfer) event.dataTransfer.effectAllowed = "move"
}

function canStartBoardPan(event: PointerEvent) {
  if (event.button !== 0) return false
  const target = event.target as HTMLElement | null
  return Boolean(
    target &&
      !target.closest(
        ".request-card, button, a, input, textarea, select, [role='button'], [contenteditable='true'], .v-field, .v-selection-control",
      ),
  )
}

function startBoardPan(event: PointerEvent) {
  const board = purchaseBoard.value
  if (!board || !canStartBoardPan(event) || board.scrollWidth <= board.clientWidth) return
  boardPanPointerId = event.pointerId
  boardPanStartX = event.clientX
  boardPanStartScrollLeft = board.scrollLeft
  isBoardPanning.value = true
  board.setPointerCapture(event.pointerId)
  event.preventDefault()
}

function moveBoardPan(event: PointerEvent) {
  const board = purchaseBoard.value
  if (!board || !isBoardPanning.value || event.pointerId !== boardPanPointerId) return
  board.scrollLeft = boardPanStartScrollLeft - (event.clientX - boardPanStartX)
  event.preventDefault()
}

function stopBoardPan(event: PointerEvent) {
  const board = purchaseBoard.value
  if (!board || event.pointerId !== boardPanPointerId) return
  if (board.hasPointerCapture(event.pointerId)) board.releasePointerCapture(event.pointerId)
  boardPanPointerId = null
  isBoardPanning.value = false
}

async function dropRequest(status: PurchaseStatus, event: DragEvent) {
  const requestId = Number(event.dataTransfer?.getData("text/plain") || draggedRequestId.value)
  draggedRequestId.value = null
  const request = requests.value.find((row) => row.id === requestId)
  if (!request) return
  await moveRequestToStatus(request, status)
}

async function submitReceipt() {
  if (!selectedRequest.value || !canManageRequest(selectedRequest.value)) return
  const lines = selectedRequest.value.lines
    .map((line) => ({ line: line.id, quantity: receiptQuantities.value[line.id] }))
    .filter((line) => line.quantity && Number(line.quantity) > 0)
  if (!lines.length) return
  try {
    const updated = await confirmPurchaseReceipt(selectedRequest.value.id, {
      lines,
      comment: receiptComment.value,
    })
    successMessage.value = `Приход по ${requestTitle(updated)} подтвержден.`
    await loadBoard()
    const row = requests.value.find((request) => request.id === updated.id)
    if (row) selectRequest(row)
  } catch {
    errorMessage.value = "Не удалось подтвердить приход."
  }
}

function openLogisticsDialog() {
  if (!selectedRequest.value || !canManageRequest(selectedRequest.value)) return
  logisticsForm.address_text = selectedRequest.value.pickup_address_text
  logisticsForm.contact_text = selectedRequest.value.contact_text
  logisticsForm.notes = selectedRequest.value.notes
  logisticsForm.pickup_date = selectedRequest.value.due_date ?? new Date().toISOString().slice(0, 10)
  logisticsForm.assignee = logisticsUserOptions.value[0]?.value ?? 0
  isLogisticsOpen.value = true
}

async function submitLogisticsTask() {
  if (!selectedRequest.value || !canManageRequest(selectedRequest.value)) return
  const requestId = selectedRequest.value.id
  try {
    await createLogisticsTask({
      title: requestTitle(selectedRequest.value),
      assignee: logisticsForm.assignee,
      pickup_date: logisticsForm.pickup_date,
      address_text: logisticsForm.address_text,
      contact_text: logisticsForm.contact_text,
      tag: "",
      notes: logisticsForm.notes,
      purchase_request: selectedRequest.value.id,
    })
    successMessage.value = "Задача логистике создана."
    isLogisticsOpen.value = false
    await loadBoard()
    const row = requests.value.find((request) => request.id === requestId)
    if (row) selectRequest(row)
  } catch {
    errorMessage.value = "Не удалось создать логистическую задачу. Возможно, она уже есть."
  }
}

async function submitRequestFiles() {
  if (!selectedRequest.value || !requestFiles.value.length || !canManageRequest(selectedRequest.value)) return
  try {
    await uploadPurchaseFiles(selectedRequest.value.id, requestFiles.value)
    requestFiles.value = []
    await loadRequestConversation(selectedRequest.value.id)
  } catch {
    errorMessage.value = "Не удалось загрузить файлы заявки."
  }
}

async function deleteRequestFile(file: FileAttachment) {
  if (!selectedRequest.value || deletingFileIds.value.includes(file.id) || !canManageRequest(selectedRequest.value)) return
  deletingFileIds.value = [...deletingFileIds.value, file.id]
  try {
    await deletePurchaseFile(selectedRequest.value.id, file.id)
    await loadRequestConversation(selectedRequest.value.id)
  } catch {
    errorMessage.value = "Не удалось удалить файл заявки."
  } finally {
    deletingFileIds.value = deletingFileIds.value.filter((id) => id !== file.id)
  }
}

onMounted(async () => {
  await Promise.all([loadDictionaries(), loadBoard()])
  startPurchaseRequestUnreadPolling()
})

watch(requestDetailTab, (tab, previousTab) => {
  if (tab === "chat") {
    purchaseRequestUnreadCount.value = 0
    if (selectedRequest.value) {
      purchaseUnreadByRequestId.value = {
        ...purchaseUnreadByRequestId.value,
        [selectedRequest.value.id]: 0,
      }
    }
  } else if (previousTab === "chat") {
    void loadPurchaseRequestUnreadCount()
  }
})

onBeforeUnmount(() => {
  stopPurchaseRequestUnreadPolling()
})
</script>

<template>
  <section class="purchase-page">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Закупки</h1>
      </div>
      <div class="purchase-actions">
        <v-text-field
          v-model="search"
          density="compact"
          hide-details
          label="Поиск"
          prepend-inner-icon="mdi-magnify"
          @update:model-value="loadBoard"
        />
        <v-btn variant="tonal" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadBoard">Обновить</v-btn>
        <v-checkbox v-model="showOnlyMine" density="compact" hide-details label="Только мои" />
        <v-btn v-if="canUsePurchaseActions" color="primary" prepend-icon="mdi-plus" @click="openCreateDialog">Заявка</v-btn>
      </div>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-3">
      {{ errorMessage }}
    </v-alert>
    <v-alert v-if="successMessage" type="success" variant="tonal" density="compact" class="mb-3">
      {{ successMessage }}
    </v-alert>

    <div class="board-shell">
      <div
        ref="purchaseBoard"
        class="purchase-board"
        :class="{ 'purchase-board--panning': isBoardPanning, 'purchase-board--with-drawer': selectedRequest }"
        @pointerdown="startBoardPan"
        @pointermove="moveBoardPan"
        @pointerup="stopBoardPan"
        @pointercancel="stopBoardPan"
        @lostpointercapture="stopBoardPan"
      >
        <section
          v-for="column in statusColumns"
          :key="column.value"
          class="board-column"
          @dragover.prevent
          @drop="dropRequest(column.value, $event)"
        >
          <header class="column-header board-column-header--operational">
            <span>{{ column.title }}</span>
            <strong>{{ columnRequests(column.value).length }}</strong>
          </header>

          <button
            v-for="request in columnRequests(column.value)"
            :key="request.id"
            class="request-card"
            :class="{ 'request-card--active': selectedRequest?.id === request.id }"
            type="button"
            :draggable="canManageRequest(request)"
            @dragstart.stop="startDrag(request, $event)"
            @dragend="draggedRequestId = null"
            @click="selectRequest(request)"
          >
            <div class="request-card__top">
              <strong class="request-card__title">{{ requestTitle(request) }}</strong>
              <div class="request-card__top-meta">
                <v-chip
                  v-if="purchaseUnreadByRequestId[request.id] > 0"
                  class="request-card__chat-badge"
                  color="primary"
                  density="comfortable"
                  size="small"
                  variant="tonal"
                >
                  <v-icon icon="mdi-message-text-outline" size="14" />
                  {{ purchaseUnreadBadge(request.id) }}
                </v-chip>
                <span>{{ receiptProgress(request) }}%</span>
              </div>
            </div>
            <div class="request-card__summary">{{ requestSummary(request) }}</div>
            <div class="request-card__meta">
              <span>{{ request.lines.length }} поз.</span>
              <v-chip
                class="request-card__due-date"
                density="comfortable"
                size="small"
                variant="tonal"
                :color="dueDateColor(request.due_date)"
              >
                {{ formatDate(request.due_date) }}
              </v-chip>
            </div>
            <div class="tag-row">
              <v-chip
                v-for="tag in tagRows(request.tags)"
                :key="tag.id"
                class="mini-tag"
                :color="tagColor(tag)"
                density="comfortable"
                size="small"
                variant="tonal"
              >
                {{ tag.name }}
              </v-chip>
            </div>
            <div class="request-card__assignees">{{ assigneeNames(request.assignees) || "Без ответственного" }}</div>
          </button>
        </section>
      </div>

    </div>

    <DetailDrawer
      v-if="selectedRequest"
      v-model="isDetailDrawerOpen"
      eyebrow="Закупочная заявка"
      :title="requestTitle(selectedRequest)"
      :subtitle="selectedRequest.number"
      width="860"
    >
      <template #meta>
        <span>{{ selectedLineCount }} позиций</span>
        <span>{{ receiptProgress(selectedRequest) }}% принято</span>
      </template>
      <template #actions>
        <v-btn v-if="canManageSelectedRequest" icon="mdi-pencil-outline" variant="text" aria-label="Редактировать" @click="openEditDialog" />
      </template>
      <template #tabs>
        <v-tabs v-model="requestDetailTab" density="comfortable">
            <v-tab value="info">Информация</v-tab>
            <v-tab value="manage">Управление</v-tab>
            <v-tab value="files">Файлы</v-tab>
            <v-tab value="history">История</v-tab>
            <v-tab value="chat">
              <v-badge
                :model-value="purchaseRequestUnreadCount > 0"
                :content="purchaseRequestUnreadBadge"
                color="primary"
                inline
              >
                Чат
              </v-badge>
            </v-tab>
          </v-tabs>
      </template>

      <v-window v-model="requestDetailTab" class="request-detail-window">
            <v-window-item value="info">
              <div class="request-info-tab">
          <dl class="drawer-info-grid detail-facts">
            <div>
              <dt>Ответственные</dt>
              <dd>{{ assigneeNames(selectedRequest.assignees) || "-" }}</dd>
            </div>
            <div>
              <dt>Срок</dt>
              <dd>{{ formatDate(selectedRequest.due_date) }}</dd>
            </div>
            <div>
              <dt>Дата постановки</dt>
              <dd>{{ formatDateTime(selectedRequest.created_at) }}</dd>
            </div>
          </dl>

          <div class="drawer-info-field drawer-info-field--wide">
            <span>Комментарий заявки</span>
            <p>{{ selectedRequest.notes || "-" }}</p>
          </div>

          <div class="drawer-info-field drawer-info-field--wide">
            <span>Позиции</span>
            <div class="drawer-info-list">
              <div v-for="line in selectedRequest.lines" :key="line.id" class="drawer-info-list__row">
                <div>
                  <strong>{{ line.item_name }}</strong>
                  <small>{{ line.item_sku }}</small>
                </div>
                <strong>{{ lineProgress(line) }}</strong>
              </div>
            </div>
          </div>
          <div v-if="canManageSelectedRequest" class="drawer-danger-zone">
            <div>
              <span>Удаление</span>
              <p>Удаляет закупочную заявку вместе со строками, файлами и историей.</p>
            </div>
            <v-btn
              color="error"
              prepend-icon="mdi-delete-outline"
              variant="tonal"
              :loading="isDeletingPurchaseRequest"
              @click="removePurchaseRequest(selectedRequest)"
            >
              Удалить заявку
            </v-btn>
          </div>
              </div>
            </v-window-item>

            <v-window-item value="manage">
        <div class="panel-section">
          <h3>Статус</h3>
          <v-select
            :model-value="selectedRequest.status"
            :items="statusColumns"
            item-title="title"
            item-value="value"
            density="compact"
            label="Статус"
            :disabled="!canManageSelectedRequest"
            @update:model-value="updateStatus"
          />
        </div>

        <div class="panel-section">
          <h3>Приход</h3>
          <div v-if="hasReceiptProgress(selectedRequest)" class="receipt-state-card" :class="{ 'receipt-state-card--done': isReceiptComplete(selectedRequest) }">
            <div class="receipt-state-card__head">
              <div>
                <strong>{{ isReceiptComplete(selectedRequest) ? "Приход завершен" : "Приход оформлен" }}</strong>
                <span>{{ receiptProgress(selectedRequest) }}% принято</span>
              </div>
              <v-chip size="small" variant="tonal" :color="isReceiptComplete(selectedRequest) ? 'success' : 'warning'">
                {{ isReceiptComplete(selectedRequest) ? "Закрыто" : "Частично" }}
              </v-chip>
            </div>
            <dl class="receipt-state-card__facts">
              <div>
                <dt>Принято</dt>
                <dd>{{ formatQuantity(receiptQuantitySummary(selectedRequest).received) }}</dd>
              </div>
              <div>
                <dt>Заказано</dt>
                <dd>{{ formatQuantity(receiptQuantitySummary(selectedRequest).ordered) }}</dd>
              </div>
              <div>
                <dt>Осталось</dt>
                <dd>{{ formatQuantity(receiptQuantitySummary(selectedRequest).remaining) }}</dd>
              </div>
            </dl>
          </div>
          <template v-if="isReceiptActionAvailable && canManageSelectedRequest">
            <v-row dense>
              <v-col v-for="line in selectedRequest.lines" :key="line.id" cols="12">
                <v-text-field
                  v-model="receiptQuantities[line.id]"
                  density="compact"
                  hide-details
                  :label="`${line.item_sku} · осталось ${formatQuantity(line.remaining_quantity)}`"
                  @focus="selectInputText"
                />
              </v-col>
            </v-row>
            <v-textarea v-model="receiptComment" density="compact" rows="2" label="Комментарий к приходу" />
            <v-btn color="primary" prepend-icon="mdi-tray-arrow-down" :disabled="!canManageSelectedRequest" @click="submitReceipt">Подтвердить приход</v-btn>
          </template>
        </div>

        <div class="panel-section">
          <h3>Логистика</h3>
          <div v-if="selectedRequest.logistics_task" class="logistics-task-card" :class="{ 'logistics-task-card--done': selectedRequest.logistics_task.status === 'delivered' }">
            <div class="logistics-task-card__head">
              <div>
                <strong>{{ selectedRequest.logistics_task.title }}</strong>
                <span>Задача #{{ selectedRequest.logistics_task.id }}</span>
              </div>
              <v-chip size="small" variant="tonal" :color="logisticsStatusColor(selectedRequest.logistics_task.status)">
                {{ logisticsStatusLabel(selectedRequest.logistics_task.status) }}
              </v-chip>
            </div>
            <dl class="logistics-task-card__facts">
              <div>
                <dt>Логист</dt>
                <dd>{{ userDisplayNameFromFields(selectedRequest.logistics_task.assignee_full_name, selectedRequest.logistics_task.assignee_username) }}</dd>
              </div>
              <div>
                <dt>Дата забора</dt>
                <dd>{{ formatDate(selectedRequest.logistics_task.pickup_date) }}</dd>
              </div>
            </dl>
            <v-alert v-if="selectedRequest.logistics_task.status === 'delivered'" type="success" variant="tonal" density="compact">
              Логистика выполнена
            </v-alert>
          </div>
          <template v-else>
            <v-btn v-if="isLogisticsActionAvailable && canManageSelectedRequest" prepend-icon="mdi-truck-outline" variant="tonal" @click="openLogisticsDialog">
              Создать задачу
            </v-btn>
          </template>
        </div>
            </v-window-item>

            <v-window-item value="files">
        <div class="panel-section">
          <h3>Файлы</h3>
          <FileAttachmentList
            v-if="selectedRequest"
            :can-delete="canManageSelectedRequest"
            :deleting-ids="deletingFileIds"
            empty-text="Файлы к заявке не прикреплены."
            :files="purchaseFiles"
            @delete="deleteRequestFile"
          />
          <p v-else class="muted-text">Файлы к заявке не прикреплены.</p>
          <v-file-input v-model="requestFiles" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы заявки" :disabled="!canManageSelectedRequest" />
          <v-btn variant="tonal" prepend-icon="mdi-upload-outline" :disabled="!requestFiles.length || !canManageSelectedRequest" @click="submitRequestFiles">Загрузить</v-btn>
        </div>
            </v-window-item>
            <v-window-item value="history">
              <div class="request-history-tab">
                <BusinessEventHistoryList v-if="historyEvents.length" :events="historyEvents" />
                <p v-else class="muted-text">История появится после первого действия.</p>
              </div>
            </v-window-item>
            <v-window-item value="chat">
              <div class="request-chat-tab">
                <ObjectDiscussion
                  v-if="requestDetailTab === 'chat'"
                  target-type="purchase_request"
                  :target-id="selectedRequest.id"
                  title="Обсуждение"
                />
              </div>
            </v-window-item>
      </v-window>
    </DetailDrawer>

    <v-dialog v-model="isCreateOpen" max-width="980">
      <v-card>
        <v-card-title>{{ requestDialogTitle }}</v-card-title>
        <v-card-text>
          <v-row>
            <v-col cols="12" md="8"><v-text-field v-model="createForm.title" label="Название" /></v-col>
            <v-col cols="12" md="4"><v-text-field v-model="createForm.due_date" label="Срок" type="date" /></v-col>
            <v-col cols="12" md="6"><v-select v-model="createForm.assignees" :items="userOptions" chips multiple label="Ответственные" /></v-col>
            <v-col cols="12" md="6"><v-select v-model="createForm.tags" :items="tagOptions" chips multiple label="Теги" /></v-col>
            <v-col cols="12"><v-textarea v-model="createForm.notes" rows="2" label="Комментарий" /></v-col>
            <v-col cols="12"><v-file-input v-model="requestDialogFiles" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы заявки" /></v-col>
          </v-row>

          <div class="dialog-section-title">Позиции</div>
          <div v-for="(line, index) in createForm.lines" :key="index" class="form-line">
            <v-autocomplete
              :model-value="emptyNumberToNull(line.item)"
              :items="itemOptions"
              density="compact"
              hide-details
              label="Номенклатура"
              clearable
              :disabled="!canEditRequestLines || !canUsePurchaseActions || (isEditingRequest && !canManageSelectedRequest)"
              @update:model-value="line.item = Number($event || 0)"
            />
            <v-select v-model="line.warehouse" :items="warehouseOptions" density="compact" hide-details label="Склад" :disabled="!canEditRequestLines || !canUsePurchaseActions || (isEditingRequest && !canManageSelectedRequest)" />
            <v-text-field v-model="line.ordered_quantity" density="compact" hide-details label="Кол-во" :disabled="!canEditRequestLines || !canUsePurchaseActions || (isEditingRequest && !canManageSelectedRequest)" @focus="selectInputText" />
            <v-text-field v-model="line.notes" density="compact" hide-details label="Примечание" :disabled="!canEditRequestLines || !canUsePurchaseActions || (isEditingRequest && !canManageSelectedRequest)" />
            <v-btn icon="mdi-delete-outline" variant="text" :disabled="!canEditRequestLines || !canUsePurchaseActions || (isEditingRequest && !canManageSelectedRequest)" @click="createForm.lines.splice(index, 1)" />
          </div>
          <v-btn variant="tonal" prepend-icon="mdi-plus" class="mt-3" :disabled="!canEditRequestLines || !canUsePurchaseActions || (isEditingRequest && !canManageSelectedRequest)" @click="createForm.lines.push(emptyLine())">
            Добавить позицию
          </v-btn>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="closeRequestDialog">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canUsePurchaseActions || (isEditingRequest && !canManageSelectedRequest)" @click="submitRequest">{{ requestDialogSubmitText }}</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-dialog v-model="isLogisticsOpen" max-width="680">
      <v-card>
        <v-card-title>Задача логистике</v-card-title>
        <v-card-text>
          <v-row>
            <v-col cols="12" md="6"><v-select v-model="logisticsForm.assignee" :items="logisticsUserOptions" label="Логист" /></v-col>
            <v-col cols="12" md="6"><v-text-field v-model="logisticsForm.pickup_date" label="Можно забрать" type="date" /></v-col>
            <v-col cols="12"><v-textarea v-model="logisticsForm.address_text" rows="2" label="Адрес" /></v-col>
            <v-col cols="12"><v-text-field v-model="logisticsForm.contact_text" label="Контакты" /></v-col>
            <v-col cols="12"><v-textarea v-model="logisticsForm.notes" rows="2" label="Комментарий" /></v-col>
          </v-row>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="isLogisticsOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canManageSelectedRequest" @click="submitLogisticsTask">Создать</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.purchase-page {
  width: calc(100% - 32px);
  margin: 0 auto;
  padding: 24px 0 36px;
}

.purchase-actions {
  display: grid;
  grid-template-columns: minmax(220px, 320px) auto auto auto;
  gap: 8px;
  align-items: center;
}

.board-shell {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}

.purchase-board {
  display: grid;
  grid-auto-columns: minmax(250px, 1fr);
  grid-auto-flow: column;
  gap: 10px;
  min-height: 620px;
  overflow-x: auto;
  padding-bottom: 8px;
  user-select: none;
}

.purchase-board--with-drawer {
  padding-right: min(860px, calc(100vw - 32px));
  scroll-padding-right: min(860px, calc(100vw - 32px));
}

.purchase-board--panning {
  cursor: grabbing;
}

.board-column {
  min-width: 250px;
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  background: var(--erp-surface-muted);
  padding: 10px;
}

.column-header {
  display: flex;
  justify-content: space-between;
  margin-bottom: 10px;
  color: var(--erp-text-soft);
  font-size: 13px;
  font-weight: 700;
}

.request-card {
  width: 100%;
  margin-bottom: 8px;
  border: 1px solid var(--erp-border-control);
  border-radius: 8px;
  background: var(--erp-surface);
  padding: 10px;
  text-align: left;
  cursor: pointer;
}

.request-card[draggable="true"] {
  cursor: pointer;
}

.request-card--active {
  border-color: var(--erp-info);
  box-shadow: var(--erp-shadow-focus-info);
}

.request-card__top,
.request-card__meta {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.request-card__top-meta {
  align-items: center;
  color: var(--erp-text-muted);
  display: inline-flex;
  flex: 0 0 auto;
  font-size: 12px;
  gap: 6px;
}

.request-card__chat-badge {
  flex: 0 0 auto;
}

.request-card__chat-badge :deep(.v-chip__content) {
  gap: 4px;
}

.request-card__title {
  min-width: 0;
  overflow: hidden;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.request-card__summary {
  margin-top: 8px;
  color: var(--erp-text-strong);
  font-size: 13px;
  line-height: 1.25;
}

.request-card__meta,
.request-card__assignees,
.muted-text {
  color: var(--erp-text-muted);
  font-size: 12px;
}

.request-card__due-date {
  justify-self: end;
}

.request-note {
  margin: 0;
  color: var(--erp-text-soft);
  font-size: 13px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.file-list {
  display: grid;
  gap: 6px;
  margin-top: 8px;
}

.file-list a {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: 6px;
  align-items: center;
  color: var(--erp-info);
  font-size: 12px;
  text-decoration: none;
}

.file-list a span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-list small {
  color: var(--erp-text-muted);
}

.file-list--standalone {
  margin-bottom: 10px;
}

.logistics-task-card,
.receipt-state-card {
  background: var(--erp-surface-muted);
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  display: grid;
  gap: 10px;
  padding: 12px;
}

.logistics-task-card--done,
.receipt-state-card--done {
  background: var(--erp-success-soft);
  border-color: var(--erp-success-border);
}

.logistics-task-card__head,
.receipt-state-card__head {
  align-items: flex-start;
  display: flex;
  gap: 10px;
  justify-content: space-between;
}

.logistics-task-card__head div,
.receipt-state-card__head div {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.logistics-task-card__head strong,
.receipt-state-card__head strong {
  color: var(--erp-text-strong);
  font-size: 13px;
  overflow-wrap: anywhere;
}

.logistics-task-card__head span,
.logistics-task-card__facts dt,
.receipt-state-card__head span,
.receipt-state-card__facts dt {
  color: var(--erp-text-muted);
  font-size: 12px;
}

.logistics-task-card__facts,
.receipt-state-card__facts {
  display: grid;
  gap: 6px;
  margin: 0;
}

.logistics-task-card__facts div,
.receipt-state-card__facts div {
  display: grid;
  grid-template-columns: 90px 1fr;
  gap: 8px;
}

.logistics-task-card__facts dd,
.receipt-state-card__facts dd {
  color: var(--erp-text-strong);
  font-size: 13px;
  margin: 0;
}

.tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 8px 0;
}

.mini-tag {
  max-width: 100%;
}

.detail-drawer {
  display: grid;
  gap: 18px;
  padding: 20px;
}

.detail-drawer__header {
  align-items: flex-start;
  display: flex;
  gap: 16px;
  justify-content: space-between;
}

.detail-actions {
  display: flex;
  gap: 2px;
  align-items: flex-start;
}

.detail-drawer__eyebrow {
  color: var(--erp-muted);
  display: block;
  font-size: 12px;
  font-weight: 650;
  margin-bottom: 5px;
}

.detail-drawer__header h2 {
  color: var(--erp-foreground);
  font-size: 22px;
  line-height: 1.2;
  margin: 0;
}

.detail-drawer__header p {
  color: var(--erp-muted);
  font-size: 13px;
  margin: 8px 0 0;
}

.detail-drawer__content {
  min-width: 0;
}

.request-detail-window {
  overflow: visible;
}

.request-info-tab,
.request-history-tab,
.request-chat-tab {
  min-width: 0;
}

.detail-facts {
  margin: 8px 0 14px;
}

.detail-facts div {
  align-content: center;
  background: var(--erp-surface);
  border: 1px solid var(--erp-border);
  border-radius: 6px;
  display: grid;
  min-height: 42px;
  padding: 11px 12px 8px;
  position: relative;
}

.detail-facts dt {
  background: var(--erp-surface);
  color: var(--erp-muted);
  font-size: 12px;
  font-weight: 500;
  left: 10px;
  line-height: 1.1;
  max-width: calc(100% - 20px);
  padding: 0 4px;
  position: absolute;
  text-overflow: ellipsis;
  top: -7px;
  white-space: nowrap;
}

.detail-facts dd {
  color: var(--erp-foreground);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.35;
  margin: 0;
  min-width: 0;
  overflow-wrap: anywhere;
}

.panel-section {
  border-top: 1px solid var(--erp-border-muted);
  padding-top: 12px;
  margin-top: 12px;
}

.request-detail-window .panel-section:first-child {
  border-top: 0;
  margin-top: 0;
  padding-top: 0;
}

.panel-section h3,
.dialog-section-title {
  margin: 0 0 10px;
  color: var(--erp-text-soft);
  font-size: 14px;
  font-weight: 700;
}

.line-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid var(--erp-surface-neutral);
  font-size: 13px;
}

.line-row div {
  display: grid;
  min-width: 0;
}

.line-row div strong,
.line-row div span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.line-row > span,
.line-row div span {
  color: var(--erp-text-muted);
}

.form-line {
  display: grid;
  grid-template-columns: minmax(220px, 1.4fr) minmax(160px, 0.9fr) 110px minmax(160px, 1fr) 40px;
  gap: 8px;
  align-items: center;
  margin-top: 8px;
}

@media (max-width: 900px) {
  .purchase-board--with-drawer {
    padding-right: min(100vw, 860px);
    scroll-padding-right: min(100vw, 860px);
  }
}

@media (max-width: 760px) {
  .purchase-page {
    width: calc(100% - 20px);
    padding-top: 16px;
  }

  .purchase-actions,
  .form-line {
    grid-template-columns: 1fr;
  }
}
</style>
