<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"

import { listUsers, type Employee } from "@/api/accounts"
import {
  createLogisticsTask,
  deleteLogisticsTask,
  deleteLogisticsTaskFile,
  listLogisticsTags,
  listLogisticsTaskFiles,
  listLogisticsTaskEvents,
  listLogisticsTasksPage,
  updateLogisticsTask,
  updateLogisticsTaskStatus,
  uploadLogisticsTaskFiles,
  type LogisticsTag,
  type LogisticsStatus,
  type LogisticsTask,
  type LogisticsTaskEvent,
} from "@/api/logistics"
import { listRoomsPage } from "@/api/messaging"
import { type FileAttachment } from "@/api/purchasing"
import BusinessEventHistoryList from "@/components/BusinessEventHistoryList.vue"
import DetailDrawer from "@/components/DetailDrawer.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import ObjectDiscussion from "@/components/ObjectDiscussion.vue"
import { canActInModule, moduleActionScope } from "@/router/access"
import { hasRole } from "@/router/roles"
import { useAuthStore } from "@/stores/auth"
import { historyActorName, type BusinessHistoryEvent } from "@/utils/history"
import { userDisplayName, userDisplayNameFromFields } from "@/utils/users"

const auth = useAuthStore()
const tasks = ref<LogisticsTask[]>([])
const users = ref<Employee[]>([])
const tags = ref<LogisticsTag[]>([])
const isLoading = ref(false)
const isCreateOpen = ref(false)
const selectedTaskForEdit = ref<LogisticsTask | null>(null)
const selectedTask = ref<LogisticsTask | null>(null)
const taskDetailTab = ref<"info" | "manage" | "files" | "history" | "chat">("info")
const taskEvents = ref<LogisticsTaskEvent[]>([])
const logisticsFiles = ref<FileAttachment[]>([])
const taskFiles = ref<File[]>([])
const dialogTaskFiles = ref<File[]>([])
const deletingFileIds = ref<number[]>([])
const isEventsLoading = ref(false)
const errorMessage = ref("")
const statusFilter = ref("all")
const tagFilter = ref("all")
const overdueOnly = ref(false)
const showOnlyMine = ref(false)
const search = ref("")
const page = ref(1)
const pageSize = ref(25)
const totalTasks = ref(0)
const inWorkTaskCount = ref(0)
const focusTagCounts = ref<Record<string, number>>({})
const logisticsDiscussionUnreadCounts = ref<Record<number, number>>({})
let logisticsDiscussionUnreadTimer: number | null = null

const form = reactive({
  title: "",
  assignee: 0,
  pickup_date: new Date().toISOString().slice(0, 10),
  address_text: "",
  contact_text: "",
  tag: "",
  notes: "",
})

const statusOptions = [
  { title: "Все", value: "all" },
  { title: "Назначено", value: "assigned" },
  { title: "В работе", value: "in_work" },
  { title: "Доставлено", value: "delivered" },
]
const statusLabels: Record<LogisticsStatus, string> = {
  assigned: "Назначено",
  in_work: "В работе",
  delivered: "Доставлено",
}
const statusColors: Record<LogisticsStatus, string> = {
  assigned: "error",
  in_work: "info",
  delivered: "success",
}
const statusOrder: Record<LogisticsStatus, number> = {
  assigned: 0,
  in_work: 1,
  delivered: 2,
}
const dispatcherStatusOrder: Record<LogisticsStatus, number> = {
  in_work: 0,
  assigned: 1,
  delivered: 2,
}
const focusTagNames = ["ИО Технолоджи", "Соларворкс", "ИО Солар"]
const eventLabels: Record<string, string> = {
  created: "Создание",
  updated: "Обновление",
  status_changed: "Статус",
}
const historyEvents = computed<BusinessHistoryEvent[]>(() =>
  taskEvents.value.map((event) => ({
    id: event.id,
    actorName: historyActorName(event.actor_display_name, event.actor_username),
    createdAt: event.created_at,
    summary: eventLabels[event.event_type] || event.event_type,
    detail: event.summary,
  })),
)
const isEditingTask = computed(() => Boolean(selectedTaskForEdit.value))
const dialogTitle = computed(() => (isEditingTask.value ? "Редактировать логистическую задачу" : "Новая логистическая задача"))
const submitText = computed(() => (isEditingTask.value ? "Сохранить" : "Создать"))
const logisticsUserOptions = computed(() =>
  users.value.map((user) => ({ title: userDisplayName(user), value: user.id })),
)
const tagOptions = computed(() => tags.value.map((tag) => ({ title: tag.name, value: tag.name })))
const tagFilterOptions = computed(() => [{ title: "Все теги", value: "all" }, ...tagOptions.value])
const focusTagKpiLabel = computed(() => focusTagNames.join(" / "))
const focusTagKpiText = computed(() => focusTagNames.map((tagName) => focusTagCounts.value[tagName] ?? 0).join(" / "))
const dispatcherKpis = computed(() => [
  {
    label: "Всего заявок",
    value: totalTasks.value,
    icon: "mdi-clipboard-text-outline",
    tone: "brand",
  },
  {
    label: "В работе",
    value: inWorkTaskCount.value,
    icon: "mdi-truck-fast-outline",
    tone: "info",
  },
  {
    label: focusTagKpiLabel.value,
    value: focusTagKpiText.value,
    icon: "mdi-tag-multiple-outline",
    tone: "warning",
  },
])
const pageSizeOptions = [25, 50, 100]
const logisticsActionScope = computed(() => moduleActionScope(auth.moduleAccess, "logistics"))
const canUseLogisticsActions = computed(() => canActInModule(auth.moduleAccess, "logistics"))
const canManageSelectedTask = computed(() => selectedTask.value ? canManageTask(selectedTask.value) : false)
const pageCount = computed(() => Math.max(1, Math.ceil(totalTasks.value / pageSize.value)))
const userRoles = computed(() => auth.currentUser?.roles ?? auth.currentUser?.role)
const isDriverLogisticsView = computed(() =>
  hasRole(userRoles.value, "logistics")
  && !hasRole(userRoles.value, "dispatcher")
  && logisticsActionScope.value !== "all",
)
const visibleRange = computed(() => {
  if (totalTasks.value === 0) return "0"
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, totalTasks.value)
  return `${start}-${end}`
})
const visibleTasks = computed(() =>
  tasks.value.filter((task) => {
    const statusMatches = statusFilter.value === "all" || task.status === statusFilter.value
    const tagMatches = tagFilter.value === "all" || task.tag === tagFilter.value
    const overdueMatches = !overdueOnly.value || task.is_overdue
    const ownerMatches = !showOnlyMine.value || isTaskRelatedToCurrentUser(task)
    return statusMatches && tagMatches && overdueMatches && ownerMatches
  }),
)
const dispatcherLogisticsTasks = computed(() =>
  [...visibleTasks.value].sort((firstTask, secondTask) => {
    const statusDiff = dispatcherStatusOrder[firstTask.status] - dispatcherStatusOrder[secondTask.status]
    if (statusDiff !== 0) return statusDiff
    const dateDiff = firstTask.pickup_date.localeCompare(secondTask.pickup_date)
    return dateDiff || firstTask.id - secondTask.id
  }),
)
const driverLogisticsTasks = computed(() =>
  [...visibleTasks.value].sort((firstTask, secondTask) => {
    const statusDiff = statusOrder[firstTask.status] - statusOrder[secondTask.status]
    if (statusDiff !== 0) return statusDiff
    const dateDiff = firstTask.pickup_date.localeCompare(secondTask.pickup_date)
    return dateDiff || firstTask.id - secondTask.id
  }),
)
const driverActiveLogisticsTasks = computed(() =>
  driverLogisticsTasks.value.filter((task) => task.status !== "delivered"),
)
const driverDeliveredLogisticsTasks = computed(() =>
  driverLogisticsTasks.value.filter((task) => task.status === "delivered"),
)
const isTaskDrawerOpen = computed({
  get: () => Boolean(selectedTask.value),
  set: (value: boolean) => {
    if (!value) closeTaskDrawer()
  },
})

function formatDate(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
  })
}

function logisticsDiscussionUnreadCount(task: LogisticsTask) {
  return logisticsDiscussionUnreadCounts.value[task.id] ?? 0
}

function logisticsDiscussionUnreadBadge(task: LogisticsTask) {
  const count = logisticsDiscussionUnreadCount(task)
  return count > 99 ? "99+" : String(count)
}

function tagColor(tagName: string) {
  return tags.value.find((tag) => tag.name === tagName)?.color || "primary"
}

function isTaskRelatedToCurrentUser(task: LogisticsTask) {
  const currentUserId = auth.currentUser?.id
  if (!currentUserId) return true
  return task.created_by === currentUserId || task.assignee === currentUserId
}

function canManageTask(task: LogisticsTask) {
  if (logisticsActionScope.value === "all") return true
  if (logisticsActionScope.value === "own") return isTaskRelatedToCurrentUser(task)
  return false
}

function selectedTaskUnreadBadge() {
  if (!selectedTask.value) return "0"
  return logisticsDiscussionUnreadBadge(selectedTask.value)
}

function syncSelectedTask() {
  if (!selectedTask.value) return
  selectedTask.value = tasks.value.find((task) => task.id === selectedTask.value?.id) ?? null
}

async function loadTasks() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const listParams = {
      search: search.value,
      status: statusFilter.value,
      tag: tagFilter.value,
      overdue: overdueOnly.value,
      assignee: isDriverLogisticsView.value ? auth.currentUser?.id : null,
      ordering: isDriverLogisticsView.value ? "pickup_date" : "dispatcher_status_order,pickup_date",
    }
    if (showOnlyMine.value) {
      const allTasks: LogisticsTask[] = []
      let nextPage = 1
      let totalCount = 0
      do {
        const data = await listLogisticsTasksPage({
          ...listParams,
          page: nextPage,
          pageSize: 100,
        })
        allTasks.push(...data.results)
        totalCount = data.count
        nextPage += 1
      } while (allTasks.length < totalCount)

      const mineTasks = allTasks.filter(isTaskRelatedToCurrentUser)
      totalTasks.value = mineTasks.length
      const maxPage = Math.max(1, Math.ceil(mineTasks.length / pageSize.value))
      if (page.value > maxPage) page.value = maxPage
      const start = (page.value - 1) * pageSize.value
      tasks.value = mineTasks.slice(start, start + pageSize.value)
    } else {
      const data = await listLogisticsTasksPage({
        ...listParams,
        page: page.value,
        pageSize: pageSize.value,
      })
      tasks.value = data.results
      totalTasks.value = data.count
    }
    syncSelectedTask()
    await Promise.all([loadLogisticsDiscussionUnreadCounts(), loadInWorkTaskCount(), loadFocusTagCounts()])
  } catch {
    errorMessage.value = "Не удалось загрузить задачи логистики."
  } finally {
    isLoading.value = false
  }
}

async function loadFocusTagCounts() {
  if (isDriverLogisticsView.value) {
    focusTagCounts.value = {}
    return
  }
  try {
    const pages = await Promise.all(
      focusTagNames.map((tagName) =>
        listLogisticsTasksPage({
          page: 1,
          pageSize: 1,
          search: search.value,
          status: statusFilter.value,
          tag: tagName,
          overdue: overdueOnly.value,
          ordering: "dispatcher_status_order,pickup_date",
        }),
      ),
    )
    focusTagCounts.value = Object.fromEntries(focusTagNames.map((tagName, index) => [tagName, pages[index]?.count ?? 0]))
  } catch {
    focusTagCounts.value = {}
  }
}

async function loadInWorkTaskCount() {
  if (isDriverLogisticsView.value) {
    inWorkTaskCount.value = 0
    return
  }
  try {
    const data = await listLogisticsTasksPage({
      page: 1,
      pageSize: 1,
      search: search.value,
      status: ["assigned", "in_work"],
      tag: tagFilter.value,
      overdue: overdueOnly.value,
      ordering: "dispatcher_status_order,pickup_date",
    })
    inWorkTaskCount.value = data.count
  } catch {
    inWorkTaskCount.value = 0
  }
}

function reloadFromFirstPage() {
  page.value = 1
  loadTasks()
}

function setPage(value: number) {
  page.value = value
  loadTasks()
}

function setPageSize(value: number) {
  pageSize.value = value
  reloadFromFirstPage()
}

function setTagFilter(value: string) {
  tagFilter.value = value
  reloadFromFirstPage()
}

async function loadUsers() {
  users.value = await listUsers({ primaryRole: "logistics" })
  form.assignee = logisticsUserOptions.value[0]?.value ?? 0
}

async function loadTags() {
  tags.value = await listLogisticsTags()
}

async function loadTaskEvents(taskId = selectedTask.value?.id) {
  if (!taskId) return
  isEventsLoading.value = true
  try {
    taskEvents.value = await listLogisticsTaskEvents(taskId)
  } catch {
    taskEvents.value = []
  } finally {
    isEventsLoading.value = false
  }
}

async function loadTaskFiles(taskId = selectedTask.value?.id) {
  if (!taskId) return
  try {
    logisticsFiles.value = await listLogisticsTaskFiles(taskId)
  } catch {
    logisticsFiles.value = []
  }
}

function resetForm() {
  form.title = ""
  form.assignee = logisticsUserOptions.value[0]?.value ?? 0
  form.pickup_date = new Date().toISOString().slice(0, 10)
  form.address_text = ""
  form.contact_text = ""
  form.tag = ""
  form.notes = ""
}

function openCreateDialog() {
  if (!canUseLogisticsActions.value) return
  selectedTaskForEdit.value = null
  resetForm()
  dialogTaskFiles.value = []
  isCreateOpen.value = true
}

function openEditDialog(task: LogisticsTask) {
  if (!canManageTask(task)) return
  selectedTaskForEdit.value = task
  form.title = task.title
  form.assignee = task.assignee
  form.pickup_date = task.pickup_date
  form.address_text = task.address_text
  form.contact_text = task.contact_text
  form.tag = task.tag
  form.notes = task.notes
  dialogTaskFiles.value = []
  isCreateOpen.value = true
}

function closeTaskDialog() {
  isCreateOpen.value = false
  selectedTaskForEdit.value = null
  dialogTaskFiles.value = []
  resetForm()
}

function selectTask(task: LogisticsTask) {
  selectedTask.value = task
  taskDetailTab.value = "info"
  taskFiles.value = []
  logisticsFiles.value = []
  deletingFileIds.value = []
  void Promise.all([loadTaskEvents(task.id), loadTaskFiles(task.id)])
}

function closeTaskDrawer() {
  selectedTask.value = null
  taskDetailTab.value = "info"
  taskEvents.value = []
  logisticsFiles.value = []
  taskFiles.value = []
  deletingFileIds.value = []
}

async function submitTask() {
  if (!canUseLogisticsActions.value) return
  try {
    const payload = {
      title: form.title,
      assignee: form.assignee,
      pickup_date: form.pickup_date,
      address_text: form.address_text,
      contact_text: form.contact_text,
      tag: form.tag,
      notes: form.notes,
    }
    let savedTask: LogisticsTask
    if (selectedTaskForEdit.value && !canManageTask(selectedTaskForEdit.value)) return
    if (selectedTaskForEdit.value) {
      savedTask = await updateLogisticsTask(selectedTaskForEdit.value.id, payload)
    } else {
      savedTask = await createLogisticsTask({
        ...payload,
        purchase_request: null,
      })
    }
    if (dialogTaskFiles.value.length) await uploadLogisticsTaskFiles(savedTask.id, dialogTaskFiles.value)
    closeTaskDialog()
    await loadTasks()
    if (selectedTask.value) {
      await Promise.all([loadTaskEvents(), loadTaskFiles()])
    }
  } catch {
    errorMessage.value = selectedTaskForEdit.value
      ? "Не удалось обновить задачу логистики."
      : "Не удалось создать задачу логистики."
  }
}

async function removeTask(task: LogisticsTask) {
  if (!canManageTask(task)) return
  try {
    await deleteLogisticsTask(task.id)
    if (selectedTask.value?.id === task.id) closeTaskDrawer()
    await loadTasks()
  } catch {
    errorMessage.value = "Не удалось удалить задачу логистики."
  }
}

async function setStatus(task: LogisticsTask, status: LogisticsStatus) {
  if (!canManageTask(task)) return
  try {
    await updateLogisticsTaskStatus(task.id, status)
    await loadTasks()
    if (selectedTask.value?.id === task.id) await loadTaskEvents(task.id)
  } catch {
    errorMessage.value = "Не удалось обновить статус логистики."
  }
}

async function submitTaskFiles() {
  if (!selectedTask.value || !taskFiles.value.length || !canManageTask(selectedTask.value)) return
  try {
    await uploadLogisticsTaskFiles(selectedTask.value.id, taskFiles.value)
    taskFiles.value = []
    await loadTaskFiles(selectedTask.value.id)
  } catch {
    errorMessage.value = "Не удалось загрузить файлы задачи логистики."
  }
}

async function deleteTaskFile(file: FileAttachment) {
  if (!selectedTask.value || deletingFileIds.value.includes(file.id) || !canManageTask(selectedTask.value)) return
  deletingFileIds.value = [...deletingFileIds.value, file.id]
  try {
    await deleteLogisticsTaskFile(selectedTask.value.id, file.id)
    await loadTaskFiles(selectedTask.value.id)
  } catch {
    errorMessage.value = "Не удалось удалить файл задачи логистики."
  } finally {
    deletingFileIds.value = deletingFileIds.value.filter((id) => id !== file.id)
  }
}

async function loadLogisticsDiscussionUnreadCounts() {
  try {
    const page = await listRoomsPage({ pageSize: 200, ordering: "-updated_at" })
    const counts: Record<number, number> = {}
    page.results.forEach((room) => {
      if (room.target?.type === "logistics_task") counts[room.target.id] = room.unread_count
    })
    if (selectedTask.value && taskDetailTab.value === "chat") counts[selectedTask.value.id] = 0
    logisticsDiscussionUnreadCounts.value = counts
  } catch {
    logisticsDiscussionUnreadCounts.value = {}
  }
}

function startLogisticsDiscussionUnreadPolling() {
  stopLogisticsDiscussionUnreadPolling()
  logisticsDiscussionUnreadTimer = window.setInterval(() => {
    void loadLogisticsDiscussionUnreadCounts()
  }, 5000)
}

function stopLogisticsDiscussionUnreadPolling() {
  if (logisticsDiscussionUnreadTimer !== null) {
    window.clearInterval(logisticsDiscussionUnreadTimer)
    logisticsDiscussionUnreadTimer = null
  }
}

watch(taskDetailTab, (tab) => {
  if (tab === "history") void loadTaskEvents()
  if (tab === "chat" && selectedTask.value) {
    logisticsDiscussionUnreadCounts.value = {
      ...logisticsDiscussionUnreadCounts.value,
      [selectedTask.value.id]: 0,
    }
  }
})

onMounted(async () => {
  await Promise.all([loadUsers(), loadTags(), loadTasks()])
  startLogisticsDiscussionUnreadPolling()
})

onBeforeUnmount(() => {
  stopLogisticsDiscussionUnreadPolling()
})
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row" :class="{ 'toolbar-row--driver': isDriverLogisticsView }">
      <div>
        <h1 class="page-title">{{ isDriverLogisticsView ? "Мои доставки" : "Логистика" }}</h1>
      </div>
      <div class="logistics-actions">
        <v-text-field v-model="search" density="compact" hide-details label="Поиск" prepend-inner-icon="mdi-magnify" @update:model-value="reloadFromFirstPage" />
        <v-btn variant="tonal" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadTasks">Обновить</v-btn>
        <v-checkbox v-model="showOnlyMine" density="compact" hide-details label="Только мои" @update:model-value="reloadFromFirstPage" />
        <v-btn v-if="canUseLogisticsActions && !isDriverLogisticsView" color="primary" prepend-icon="mdi-plus" @click="openCreateDialog">Задача</v-btn>
      </div>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-3">
      {{ errorMessage }}
    </v-alert>

    <div v-if="!isDriverLogisticsView" class="logistics-kpi-grid">
      <v-card
        v-for="kpi in dispatcherKpis"
        :key="kpi.label"
        class="metric-card metric-card--operational"
        :class="[`metric-card--${kpi.tone}`]"
      >
        <v-card-text>
          <div class="metric-card__top">
            <v-avatar class="metric-card__icon" rounded="sm" size="40" variant="tonal">
              <v-icon :icon="kpi.icon" size="22" />
            </v-avatar>
            <div class="metric-value">{{ kpi.value }}</div>
          </div>
          <div class="metric-card__label">{{ kpi.label }}</div>
        </v-card-text>
      </v-card>
    </div>

    <div v-if="isDriverLogisticsView" class="mobile-logistics-list">
      <div class="mobile-logistics-list__header">
        <div>
          <strong>Задачи</strong>
          <span class="list-count">{{ visibleRange }} из {{ totalTasks }}</span>
        </div>
        <div class="logistics-filters logistics-filters--mobile">
          <v-select v-model="statusFilter" :items="statusOptions" density="compact" hide-details label="Статус" @update:model-value="reloadFromFirstPage" />
          <v-checkbox v-model="overdueOnly" density="compact" hide-details label="Только просроченные" @update:model-value="reloadFromFirstPage" />
          <v-checkbox v-model="showOnlyMine" density="compact" hide-details label="Только мои" @update:model-value="reloadFromFirstPage" />
        </div>
      </div>

      <article
        v-for="task in driverActiveLogisticsTasks"
        :key="task.id"
        class="mobile-logistics-card"
        :class="{ 'mobile-logistics-card--overdue': task.is_overdue }"
        role="button"
        tabindex="0"
        @click="selectTask(task)"
        @keydown.enter.prevent="selectTask(task)"
        @keydown.space.prevent="selectTask(task)"
      >
        <span class="mobile-logistics-card__top">
          <strong>{{ task.title }}</strong>
          <v-chip :color="statusColors[task.status]" size="small" variant="tonal">
            {{ statusLabels[task.status] }}
          </v-chip>
        </span>
        <span class="mobile-logistics-card__meta">Забор: {{ formatDate(task.pickup_date) }}</span>
        <span v-if="task.purchase_request_number" class="mobile-logistics-card__meta">Закупка: {{ task.purchase_request_number }}</span>
        <span class="mobile-logistics-card__text">{{ task.address_text || "Адрес не указан" }}</span>
        <span class="mobile-logistics-card__chips">
          <v-chip v-if="task.tag" :color="tagColor(task.tag)" density="comfortable" size="x-small" variant="tonal">
            {{ task.tag }}
          </v-chip>
          <v-chip v-if="task.is_overdue" color="error" density="comfortable" size="x-small" variant="tonal">
            Просрочено
          </v-chip>
        </span>
        <span class="mobile-logistics-card__actions" @click.stop>
          <v-btn
            block
            color="primary"
            :disabled="task.status === 'in_work' || !canManageTask(task)"
            :variant="task.status === 'in_work' ? 'flat' : 'tonal'"
            @click="setStatus(task, 'in_work')"
          >
            В работу
          </v-btn>
          <v-btn
            block
            color="success"
            :disabled="task.status === 'delivered' || !canManageTask(task)"
            :variant="task.status === 'delivered' ? 'flat' : 'tonal'"
            @click="setStatus(task, 'delivered')"
          >
            Готово
          </v-btn>
        </span>
      </article>

      <v-alert v-if="!isLoading && driverLogisticsTasks.length === 0" type="info" variant="tonal" density="compact">
        Назначенных задач пока нет.
      </v-alert>

      <v-expansion-panels v-if="driverDeliveredLogisticsTasks.length" class="mobile-logistics-completed" variant="accordion">
        <v-expansion-panel>
          <v-expansion-panel-title>
            <span>Готовые</span>
            <v-chip size="small" variant="tonal" color="success">{{ driverDeliveredLogisticsTasks.length }}</v-chip>
          </v-expansion-panel-title>
          <v-expansion-panel-text>
            <div class="mobile-logistics-completed__list">
              <article
                v-for="task in driverDeliveredLogisticsTasks"
                :key="task.id"
                class="mobile-logistics-card mobile-logistics-card--completed"
                :class="{ 'mobile-logistics-card--overdue': task.is_overdue }"
                role="button"
                tabindex="0"
                @click="selectTask(task)"
                @keydown.enter.prevent="selectTask(task)"
                @keydown.space.prevent="selectTask(task)"
              >
                <span class="mobile-logistics-card__top">
                  <strong>{{ task.title }}</strong>
                  <v-chip :color="statusColors[task.status]" size="small" variant="tonal">
                    {{ statusLabels[task.status] }}
                  </v-chip>
                </span>
                <span class="mobile-logistics-card__meta">Забор: {{ formatDate(task.pickup_date) }}</span>
                <span v-if="task.purchase_request_number" class="mobile-logistics-card__meta">Закупка: {{ task.purchase_request_number }}</span>
                <span class="mobile-logistics-card__text">{{ task.address_text || "Адрес не указан" }}</span>
                <span class="mobile-logistics-card__chips">
                  <v-chip v-if="task.tag" :color="tagColor(task.tag)" density="comfortable" size="x-small" variant="tonal">
                    {{ task.tag }}
                  </v-chip>
                  <v-chip v-if="task.is_overdue" color="error" density="comfortable" size="x-small" variant="tonal">
                    Просрочено
                  </v-chip>
                </span>
                <span class="mobile-logistics-card__actions" @click.stop>
                  <v-btn
                    block
                    color="primary"
                    :disabled="task.status === 'in_work' || !canManageTask(task)"
                    :variant="task.status === 'in_work' ? 'flat' : 'tonal'"
                    @click="setStatus(task, 'in_work')"
                  >
                    В работу
                  </v-btn>
                  <v-btn
                    block
                    color="success"
                    :disabled="task.status === 'delivered' || !canManageTask(task)"
                    :variant="task.status === 'delivered' ? 'flat' : 'tonal'"
                    @click="setStatus(task, 'delivered')"
                  >
                    Готово
                  </v-btn>
                </span>
              </article>
            </div>
          </v-expansion-panel-text>
        </v-expansion-panel>
      </v-expansion-panels>

      <v-card-actions class="list-pagination mobile-logistics-pagination">
        <v-select :model-value="pageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setPageSize(Number($event))" />
        <v-spacer />
        <v-pagination :model-value="page" :length="pageCount" :total-visible="3" density="compact" @update:model-value="setPage" />
      </v-card-actions>
    </div>

    <v-card v-show="!isDriverLogisticsView" class="dense-table">
      <v-card-title class="logistics-card-title">
        <div>
          <span>Задачи</span>
          <span class="list-count">{{ visibleRange }} из {{ totalTasks }}</span>
        </div>
        <div class="logistics-filters">
          <v-select v-model="statusFilter" :items="statusOptions" density="compact" hide-details label="Статус" @update:model-value="reloadFromFirstPage" />
          <v-select v-model="tagFilter" :items="tagFilterOptions" density="compact" hide-details label="Тег" @update:model-value="setTagFilter" />
          <v-checkbox v-model="overdueOnly" density="compact" hide-details label="Только просроченные" @update:model-value="reloadFromFirstPage" />
          <v-checkbox v-model="showOnlyMine" density="compact" hide-details label="Только мои" @update:model-value="reloadFromFirstPage" />
        </div>
      </v-card-title>
      <v-table density="compact">
        <thead>
          <tr>
            <th>Задача</th>
            <th>Можно забрать</th>
            <th>Статус</th>
            <th>Логист</th>
            <th>Постановщик</th>
            <th>Закупка</th>
            <th class="status-column">Смена статуса</th>
            <th class="table-actions" aria-label="Действия"></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="task in dispatcherLogisticsTasks"
            :key="task.id"
            class="clickable-row"
            :class="{ 'overdue-row': task.is_overdue }"
            @click="selectTask(task)"
          >
            <td>
              <div class="task-title-cell">
                <strong>{{ task.title }}</strong>
                <v-chip v-if="task.tag" :color="tagColor(task.tag)" density="comfortable" size="x-small" variant="tonal">
                  {{ task.tag }}
                </v-chip>
              </div>
              <div class="muted-cell">{{ task.address_text }}</div>
            </td>
            <td>{{ formatDate(task.pickup_date) }}</td>
            <td>
              <v-chip :color="statusColors[task.status]" size="small" variant="tonal">
                {{ statusLabels[task.status] }}
              </v-chip>
            </td>
            <td>{{ userDisplayNameFromFields(task.assignee_display_name, task.assignee_username) }}</td>
            <td>{{ userDisplayNameFromFields(task.created_by_display_name, task.created_by_username) }}</td>
            <td>{{ task.purchase_request_number || "-" }}</td>
            <td class="status-column" @click.stop>
              <div class="logistics-status-actions">
                <v-btn size="small" color="primary" :disabled="task.status === 'in_work' || !canManageTask(task)" :variant="task.status === 'in_work' ? 'flat' : 'tonal'" @click="setStatus(task, 'in_work')">В работу</v-btn>
                <v-btn size="small" color="success" :disabled="task.status === 'delivered' || !canManageTask(task)" :variant="task.status === 'delivered' ? 'flat' : 'tonal'" @click="setStatus(task, 'delivered')">Готово</v-btn>
              </div>
            </td>
            <td class="table-actions" @click.stop>
              <v-menu location="bottom end">
                <template #activator="{ props }">
                  <v-btn
                    v-if="canManageTask(task)"
                    v-bind="props"
                    icon="mdi-dots-horizontal"
                    size="small"
                    variant="text"
                    aria-label="Действия логистики"
                  />
                </template>
                <v-list density="compact">
                  <v-list-item prepend-icon="mdi-pencil" title="Редактировать" @click="openEditDialog(task)" />
                  <v-list-item base-color="error" prepend-icon="mdi-delete-outline" title="Удалить" @click="removeTask(task)" />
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

    <DetailDrawer
      v-if="selectedTask"
      v-model="isTaskDrawerOpen"
      eyebrow="Задача логистики"
      :title="selectedTask.title"
      :subtitle="`#${selectedTask.id}`"
      width="640"
      @close="closeTaskDrawer"
    >
      <template #meta>
        <v-chip :color="statusColors[selectedTask.status]" size="small" variant="tonal">
          {{ statusLabels[selectedTask.status] }}
        </v-chip>
        <v-chip v-if="selectedTask.tag" :color="tagColor(selectedTask.tag)" size="small" variant="tonal">
          {{ selectedTask.tag }}
        </v-chip>
        <span>{{ formatDate(selectedTask.pickup_date) }}</span>
      </template>
      <template #actions>
        <v-btn v-if="canManageSelectedTask && !isDriverLogisticsView" prepend-icon="mdi-pencil" variant="tonal" @click="openEditDialog(selectedTask)">Редактировать</v-btn>
      </template>
      <template #tabs>
        <v-tabs v-model="taskDetailTab" density="comfortable">
          <v-tab value="info">Информация</v-tab>
          <v-tab value="manage">Управление</v-tab>
          <v-tab value="files">Файлы</v-tab>
          <v-tab value="history">История</v-tab>
          <v-tab value="chat">
            Чат
            <v-badge
              v-if="logisticsDiscussionUnreadCount(selectedTask) > 0"
              :content="selectedTaskUnreadBadge()"
              color="error"
              inline
            />
          </v-tab>
        </v-tabs>
      </template>

      <v-window v-model="taskDetailTab">
          <v-window-item value="info">
            <div class="drawer-info-grid">
              <div>
                <span>Логист</span>
                <strong>{{ userDisplayNameFromFields(selectedTask.assignee_display_name, selectedTask.assignee_username) }}</strong>
              </div>
              <div>
                <span>Постановщик</span>
                <strong>{{ userDisplayNameFromFields(selectedTask.created_by_display_name, selectedTask.created_by_username) }}</strong>
              </div>
              <div>
                <span>Закупка</span>
                <strong>{{ selectedTask.purchase_request_number || "-" }}</strong>
              </div>
              <div>
                <span>Контакты</span>
                <strong>{{ selectedTask.contact_text || "-" }}</strong>
              </div>
            </div>
            <div class="drawer-info-field drawer-info-field--wide">
              <span>Адрес</span>
              <p>{{ selectedTask.address_text || "-" }}</p>
            </div>
            <div class="drawer-info-field drawer-info-field--wide">
              <span>Комментарий</span>
              <p>{{ selectedTask.notes || "-" }}</p>
            </div>
            <div v-if="canManageSelectedTask && !isDriverLogisticsView" class="drawer-danger-zone">
              <div>
                <span>Удаление</span>
                <p>Удаляет задачу логистики и связанные с ней события.</p>
              </div>
              <v-btn color="error" prepend-icon="mdi-delete-outline" variant="tonal" @click="removeTask(selectedTask)">
                Удалить задачу
              </v-btn>
            </div>
          </v-window-item>

          <v-window-item value="manage">
            <div class="manage-panel">
              <h3>Статус</h3>
              <div class="logistics-status-actions">
                <v-btn
                  color="primary"
                  prepend-icon="mdi-progress-clock"
                  :disabled="selectedTask.status === 'in_work' || !canManageSelectedTask"
                  :variant="selectedTask.status === 'in_work' ? 'flat' : 'tonal'"
                  @click="setStatus(selectedTask, 'in_work')"
                >
                  В работу
                </v-btn>
                <v-btn
                  color="success"
                  prepend-icon="mdi-check-circle-outline"
                  :disabled="selectedTask.status === 'delivered' || !canManageSelectedTask"
                  :variant="selectedTask.status === 'delivered' ? 'flat' : 'tonal'"
                  @click="setStatus(selectedTask, 'delivered')"
                >
                  Готово
                </v-btn>
              </div>
            </div>
          </v-window-item>

          <v-window-item value="files">
            <div class="detail-block logistics-files-section">
              <span>Файлы</span>
              <FileAttachmentList
                v-if="selectedTask"
                :can-delete="canManageSelectedTask"
                :deleting-ids="deletingFileIds"
                empty-text="Прикрепленных файлов пока нет."
                :files="logisticsFiles"
                @delete="deleteTaskFile"
              />
              <p v-else class="muted-cell">Файлов пока нет.</p>
              <v-file-input v-model="taskFiles" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы задачи" :disabled="!canManageSelectedTask" />
              <v-btn variant="tonal" prepend-icon="mdi-upload-outline" :disabled="!taskFiles.length || !canManageSelectedTask" @click="submitTaskFiles">Загрузить</v-btn>
            </div>
          </v-window-item>

          <v-window-item value="history">
            <div class="logistics-history-tab">
              <v-progress-linear v-if="isEventsLoading" indeterminate color="primary" />
              <BusinessEventHistoryList v-else :events="historyEvents" />
              <v-alert v-if="!isEventsLoading && historyEvents.length === 0" type="info" variant="tonal">
                История пока пуста.
              </v-alert>
            </div>
          </v-window-item>

          <v-window-item value="chat">
            <ObjectDiscussion
              v-if="taskDetailTab === 'chat'"
              target-type="logistics_task"
              :target-id="selectedTask.id"
              title="Обсуждение задачи"
            />
          </v-window-item>
      </v-window>
    </DetailDrawer>

    <v-dialog v-model="isCreateOpen" max-width="720">
      <v-card>
        <v-card-title>{{ dialogTitle }}</v-card-title>
        <v-card-text>
          <v-row>
            <v-col cols="12" md="7"><v-text-field v-model="form.title" label="Задача" /></v-col>
            <v-col cols="12" md="5"><v-select v-model="form.assignee" :items="logisticsUserOptions" label="Логист" /></v-col>
            <v-col cols="12" md="5"><v-text-field v-model="form.pickup_date" label="Можно забрать" type="date" /></v-col>
            <v-col cols="12" md="7"><v-text-field v-model="form.contact_text" label="Контакты" /></v-col>
            <v-col cols="12"><v-select v-model="form.tag" :items="tagOptions" clearable label="Тег" /></v-col>
            <v-col cols="12"><v-textarea v-model="form.address_text" rows="2" label="Адрес" /></v-col>
            <v-col cols="12"><v-textarea v-model="form.notes" rows="2" label="Комментарий" /></v-col>
            <v-col cols="12"><v-file-input v-model="dialogTaskFiles" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы задачи" /></v-col>
          </v-row>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="closeTaskDialog">Отмена</v-btn>
          <v-btn color="primary" :disabled="!canUseLogisticsActions || Boolean(isEditingTask && selectedTaskForEdit && !canManageTask(selectedTaskForEdit))" @click="submitTask">{{ submitText }}</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.logistics-actions {
  display: grid;
  grid-template-columns: minmax(220px, 320px) auto auto auto;
  gap: 8px;
  align-items: center;
}

.logistics-card-title {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.logistics-filters {
  display: grid;
  grid-template-columns: 180px 180px 220px 140px;
  gap: 10px;
  align-items: center;
}

.logistics-kpi-grid {
  display: grid;
  gap: 10px;
  grid-template-columns: minmax(150px, 0.8fr) minmax(150px, 0.8fr) minmax(360px, 1.8fr);
  margin-bottom: 14px;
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

.mobile-logistics-list {
  display: grid;
  gap: 10px;
}

.mobile-logistics-list__header {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  display: grid;
  gap: 10px;
  padding: 12px;
}

.logistics-filters--mobile {
  grid-template-columns: 1fr;
}

.mobile-logistics-card {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  color: var(--erp-text-strong);
  cursor: pointer;
  display: grid;
  font: inherit;
  gap: 9px;
  padding: 12px;
  text-align: left;
  width: 100%;
}

.mobile-logistics-card--overdue {
  border-color: var(--erp-danger-border);
  background: var(--erp-danger-tint);
}

.mobile-logistics-card--completed {
  background: var(--erp-surface-muted);
}

.mobile-logistics-card__top,
.mobile-logistics-card__chips,
.mobile-logistics-card__actions {
  align-items: center;
  display: flex;
  gap: 8px;
}

.mobile-logistics-card__top {
  justify-content: space-between;
}

.mobile-logistics-card__top strong {
  min-width: 0;
  overflow-wrap: anywhere;
}

.mobile-logistics-card__meta {
  color: var(--erp-text-medium);
  font-size: 13px;
  font-weight: 600;
}

.mobile-logistics-card__text {
  color: var(--erp-text-muted);
  font-size: 13px;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.mobile-logistics-card__chips {
  flex-wrap: wrap;
}

.mobile-logistics-card__actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin-top: 2px;
}

.mobile-logistics-card__actions :deep(.v-btn) {
  min-width: 0;
  width: 100%;
}

.mobile-logistics-pagination {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  padding: 8px;
}

.mobile-logistics-completed {
  margin-top: 2px;
}

.mobile-logistics-completed :deep(.v-expansion-panel) {
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  box-shadow: none;
}

.mobile-logistics-completed :deep(.v-expansion-panel-title) {
  color: var(--erp-text-soft);
  font-weight: 700;
  gap: 8px;
  min-height: 44px;
  padding: 10px 12px;
}

.mobile-logistics-completed__list {
  display: grid;
  gap: 10px;
  padding-top: 2px;
}

.clickable-row {
  cursor: pointer;
}

.task-title-cell {
  align-items: center;
  display: flex;
  gap: 8px;
  min-width: 280px;
}

.task-title-cell strong {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.muted-cell {
  color: var(--erp-text-muted);
  font-size: 12px;
}

.overdue-row {
  background: var(--erp-brand-soft);
}

.status-column {
  min-width: 164px;
  white-space: nowrap;
}

.table-actions {
  width: 48px;
  white-space: nowrap;
}

.logistics-status-actions {
  align-items: center;
  display: flex;
  gap: 6px;
}

.logistics-status-actions :deep(.v-btn) {
  min-width: 74px;
}

.logistics-task-drawer {
  display: grid;
  gap: 18px;
  padding: 20px;
}

.logistics-task-drawer__header {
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

.logistics-task-drawer__eyebrow {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.logistics-task-drawer__header h2 {
  color: var(--erp-text-strong);
  font-size: 22px;
  line-height: 1.2;
  margin: 4px 0 8px;
}

.logistics-task-drawer__meta {
  align-items: center;
  color: var(--erp-text-medium);
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.logistics-task-drawer__content {
  min-height: 420px;
}

.detail-block {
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

.detail-block p {
  color: var(--erp-text-strong);
  margin: 0;
}

.detail-block {
  margin-bottom: 12px;
}

.logistics-files-section {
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

@media (max-width: 760px) {
  .logistics-actions,
  .logistics-card-title,
  .logistics-filters,
  .logistics-kpi-grid {
    display: grid;
    grid-template-columns: 1fr;
  }

  .logistics-actions {
    width: 100%;
  }

  .toolbar-row--driver .logistics-actions,
  .mobile-logistics-list__header .logistics-filters--mobile {
    display: none;
  }

  .mobile-logistics-card__actions {
    grid-template-columns: 1fr 1fr;
  }

  .logistics-task-drawer {
    gap: 14px;
    padding: 14px;
  }

  .logistics-task-drawer__header {
    align-items: stretch;
    display: grid;
  }

  .drawer-header-actions {
    justify-content: space-between;
  }

  .logistics-task-drawer__content {
    min-height: 0;
  }

}
</style>
