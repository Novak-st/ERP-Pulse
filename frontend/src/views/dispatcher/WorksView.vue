<script setup lang="ts">
import { computed, onMounted, ref } from "vue"

import { listUsers, type Employee } from "@/api/accounts"
import {
  listDispatcherWorksPage,
  type DispatcherWork,
  type DispatcherWorkAssigneeSummary,
  type DispatcherWorkSourceType,
} from "@/api/tasks"
import DetailDrawer from "@/components/DetailDrawer.vue"
import EmptyState from "@/components/EmptyState.vue"
import { formatQuantity } from "@/utils/formatters"
import { userDisplayNameFromFields } from "@/utils/users"

type WorkDrawerTab = "info" | "manage" | "history" | "chat"

const works = ref<DispatcherWork[]>([])
const assigneeSummary = ref<DispatcherWorkAssigneeSummary[]>([])
const assigneeUsers = ref<Employee[]>([])
const selectedWork = ref<DispatcherWork | null>(null)
const isWorkDrawerOpen = ref(false)
const workDrawerTab = ref<WorkDrawerTab>("info")
const isLoading = ref(false)
const errorMessage = ref("")
const search = ref("")
const sourceTypeFilter = ref<DispatcherWorkSourceType | "all">("all")
const statusFilter = ref("open")
const assigneeFilter = ref<number | null>(null)
const overdueOnly = ref(false)
const page = ref(1)
const pageSize = ref(25)
const totalWorks = ref(0)
const pageSizeOptions = [25, 50, 100]
const assigneeSummaryCardLimit = 6

const sourceTypeOptions: Array<{ title: string; value: DispatcherWorkSourceType | "all" }> = [
  { title: "Все работы", value: "all" },
  { title: "Производство", value: "production" },
  { title: "Ремонт", value: "repair" },
  { title: "Прошивка", value: "software" },
]
const statusOptions = [
  { title: "Открытые", value: "open" },
  { title: "Новые", value: "new" },
  { title: "Назначены", value: "assigned" },
  { title: "В работе", value: "in_progress,in_work" },
  { title: "Пауза", value: "paused" },
  { title: "Готово", value: "done" },
  { title: "Отменено", value: "cancelled" },
  { title: "Все статусы", value: "all" },
]
const assigneeOptions = computed(() => [
  { title: "Все ответственные", value: null },
  ...assigneeUsers.value.map((user) => ({
    title: userDisplayNameFromFields(user.full_name, user.username),
    value: user.id,
  })),
])
const sourceTypeLabels: Record<DispatcherWorkSourceType, string> = {
  production: "Производство",
  repair: "Ремонт",
  software: "Прошивка",
}
const sourceTypeColors: Record<DispatcherWorkSourceType, string> = {
  production: "success",
  repair: "deep-purple",
  software: "indigo",
}
const statusLabels: Record<string, string> = {
  new: "Новая",
  assigned: "Назначена",
  in_progress: "В работе",
  in_work: "В работе",
  paused: "Пауза",
  done: "Готово",
  cancelled: "Отменено",
}
const statusColors: Record<string, string> = {
  new: "grey",
  assigned: "warning",
  in_progress: "info",
  in_work: "info",
  paused: "warning",
  done: "success",
  cancelled: "error",
}

const pageCount = computed(() => Math.max(1, Math.ceil(totalWorks.value / pageSize.value)))
const visibleRange = computed(() => {
  if (totalWorks.value === 0) return "0"
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, totalWorks.value)
  return `${start}-${end}`
})
const unassignedWorkCount = computed(() => works.value.filter((work) => !work.assignee).length)
const overdueWorkCount = computed(() => works.value.filter((work) => work.is_overdue).length)
const inProgressWorkCount = computed(() => works.value.filter((work) => ["in_progress", "in_work"].includes(work.status)).length)
const rankedAssigneeSummaryRows = computed(() =>
  [...assigneeSummary.value].sort((first, second) => {
    const unassignedRank = Number(second.assignee === null) - Number(first.assignee === null)
    if (unassignedRank !== 0) return unassignedRank

    const overdueRank = second.overdue_count - first.overdue_count
    if (overdueRank !== 0) return overdueRank

    return second.count - first.count
  }),
)
const visibleAssigneeSummaryRows = computed(() => {
  if (rankedAssigneeSummaryRows.value.length <= assigneeSummaryCardLimit) return rankedAssigneeSummaryRows.value
  return rankedAssigneeSummaryRows.value.slice(0, assigneeSummaryCardLimit - 1)
})
const hiddenAssigneeSummaryRows = computed(() => rankedAssigneeSummaryRows.value.slice(visibleAssigneeSummaryRows.value.length))
const hiddenAssigneeSummaryCount = computed(() => hiddenAssigneeSummaryRows.value.length)
const hiddenAssigneeSummaryWorkCount = computed(() =>
  hiddenAssigneeSummaryRows.value.reduce((total, row) => total + row.count, 0),
)
const hiddenAssigneeSummaryInProgressCount = computed(() =>
  hiddenAssigneeSummaryRows.value.reduce((total, row) => total + row.in_progress_count, 0),
)
const hiddenAssigneeSummaryOverdueCount = computed(() =>
  hiddenAssigneeSummaryRows.value.reduce((total, row) => total + row.overdue_count, 0),
)
const worksKpis = computed(() => [
  {
    label: "В списке",
    value: totalWorks.value,
    icon: "mdi-clipboard-text-outline",
    tone: "brand",
  },
  {
    label: "В работе",
    value: inProgressWorkCount.value,
    icon: "mdi-progress-clock",
    tone: "info",
  },
  {
    label: "Без исполнителя",
    value: unassignedWorkCount.value,
    icon: "mdi-account-alert-outline",
    tone: "warning",
  },
  {
    label: "Просрочено",
    value: overdueWorkCount.value,
    icon: "mdi-alert-circle-outline",
    tone: "danger",
  },
])

function statusParam() {
  if (statusFilter.value === "open") return ["new", "assigned", "in_progress", "in_work", "paused"]
  if (statusFilter.value === "all") return null
  return statusFilter.value.split(",")
}

function workAssigneeLabel(work: DispatcherWork) {
  return userDisplayNameFromFields(work.assignee_full_name, work.assignee_username, "Не назначен")
}

function assigneeSummaryLabel(row: DispatcherWorkAssigneeSummary) {
  return userDisplayNameFromFields(row.assignee_full_name, row.assignee_username, "Не назначен")
}

function workStatusLabel(work: DispatcherWork) {
  return statusLabels[work.status] ?? work.status
}

function sourceTypeLabel(work: DispatcherWork) {
  return sourceTypeLabels[work.source_type]
}

function sourceTypeColor(work: DispatcherWork) {
  return sourceTypeColors[work.source_type]
}

function statusColor(work: DispatcherWork) {
  if (work.is_overdue) return "error"
  return statusColors[work.status] ?? "grey"
}

function quantityLabel(work: DispatcherWork) {
  if (!work.planned_quantity) return "-"
  return `${formatQuantity(work.actual_quantity ?? "0")} / ${formatQuantity(work.planned_quantity)}`
}

function formatDateTime(value: string | null) {
  if (!value) return "-"
  return new Date(value).toLocaleString("ru-RU")
}

function formatDate(value: string | null) {
  if (!value) return "-"
  return new Date(value).toLocaleDateString("ru-RU")
}

function selectWork(work: DispatcherWork) {
  selectedWork.value = work
  workDrawerTab.value = "info"
  isWorkDrawerOpen.value = true
}

function closeWorkDrawer() {
  isWorkDrawerOpen.value = false
}

async function loadWorks() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const data = await listDispatcherWorksPage({
      page: page.value,
      pageSize: pageSize.value,
      search: search.value,
      sourceType: sourceTypeFilter.value,
      status: statusParam(),
      assignee: assigneeFilter.value,
      overdue: overdueOnly.value ? true : null,
    })
    works.value = data.results
    assigneeSummary.value = data.assignee_summary ?? []
    totalWorks.value = data.count
    if (page.value > 1 && works.value.length === 0) {
      page.value -= 1
      await loadWorks()
    }
  } catch {
    works.value = []
    assigneeSummary.value = []
    totalWorks.value = 0
    errorMessage.value = "Не удалось загрузить работы."
  } finally {
    isLoading.value = false
  }
}

async function loadAssigneeUsers() {
  assigneeUsers.value = await listUsers()
}

function reloadFromFirstPage() {
  page.value = 1
  void loadWorks()
}

function setPage(value: number) {
  page.value = value
  void loadWorks()
}

function setPageSize(value: number) {
  pageSize.value = value
  reloadFromFirstPage()
}

onMounted(() => {
  void loadAssigneeUsers()
  void loadWorks()
})
</script>

<template>
  <section class="page-wrap works-page">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Работы</h1>
        <p class="works-page-description">Производство, ремонт и прошивка в одной диспетчерской очереди.</p>
      </div>
      <v-btn color="primary" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadWorks">Обновить</v-btn>
    </div>

    <div class="metric-grid works-kpi-grid">
      <v-card
        v-for="kpi in worksKpis"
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

    <div class="assignee-summary-grid">
      <div v-for="row in visibleAssigneeSummaryRows" :key="row.assignee ?? 'unassigned'" class="assignee-summary-card">
        <div class="assignee-summary-card__head">
          <div>
            <span>{{ assigneeSummaryLabel(row) }}</span>
            <small>В работе: {{ row.in_progress_count }} · просрочено: {{ row.overdue_count }}</small>
          </div>
          <strong>{{ row.count }}</strong>
        </div>
        <div class="assignee-summary-card__progress">
          <span :style="{ width: `${Math.min(100, Math.max(8, row.count * 12))}%` }" />
        </div>
      </div>
      <div v-if="hiddenAssigneeSummaryCount > 0" class="assignee-summary-card assignee-summary-card--more">
        <div class="assignee-summary-card__head">
          <div>
            <span>Ещё {{ hiddenAssigneeSummaryCount }}</span>
            <small>В работе: {{ hiddenAssigneeSummaryInProgressCount }} · просрочено: {{ hiddenAssigneeSummaryOverdueCount }}</small>
          </div>
          <strong>{{ hiddenAssigneeSummaryWorkCount }}</strong>
        </div>
        <div class="assignee-summary-card__progress">
          <span :style="{ width: `${Math.min(100, Math.max(8, hiddenAssigneeSummaryWorkCount * 12))}%` }" />
        </div>
      </div>
    </div>

    <v-card class="dense-table">
      <v-card-text class="works-filters">
        <v-text-field v-model="search" density="compact" hide-details label="Поиск" prepend-inner-icon="mdi-magnify" @update:model-value="reloadFromFirstPage" />
        <v-select v-model="sourceTypeFilter" :items="sourceTypeOptions" density="compact" hide-details label="Тип" @update:model-value="reloadFromFirstPage" />
        <v-select v-model="statusFilter" :items="statusOptions" density="compact" hide-details label="Статус" @update:model-value="reloadFromFirstPage" />
        <v-select v-model="assigneeFilter" :items="assigneeOptions" density="compact" hide-details label="Ответственный" @update:model-value="reloadFromFirstPage" />
        <v-checkbox v-model="overdueOnly" density="compact" hide-details label="Только просроченные" @update:model-value="reloadFromFirstPage" />
      </v-card-text>

      <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mx-4 mb-3">{{ errorMessage }}</v-alert>
      <div class="list-count">{{ visibleRange }} из {{ totalWorks }}</div>

      <v-table density="compact" class="works-table">
        <thead>
          <tr>
            <th>Тип</th>
            <th>Заявка / заказ</th>
            <th>Работа</th>
            <th>Исполнитель</th>
            <th>Статус</th>
            <th>Прогресс</th>
            <th>Срок</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="work in works"
            :key="work.id"
            class="clickable-row"
            :class="{ 'works-row--selected': selectedWork?.id === work.id, 'works-row--overdue': work.is_overdue }"
            @click="selectWork(work)"
          >
            <td>
              <v-chip :color="sourceTypeColor(work)" size="x-small" variant="tonal">{{ sourceTypeLabel(work) }}</v-chip>
            </td>
            <td>
              <strong>{{ work.request_display_number || work.request_number }}</strong>
              <div class="muted-cell">{{ work.request_title || "-" }}</div>
            </td>
            <td>
              <strong>{{ work.work_title }}</strong>
              <div class="muted-cell">{{ work.item_label || work.work_code || "-" }}</div>
            </td>
            <td>{{ workAssigneeLabel(work) }}</td>
            <td>
              <v-chip :color="statusColor(work)" size="small" variant="tonal">{{ workStatusLabel(work) }}</v-chip>
            </td>
            <td>{{ quantityLabel(work) }}</td>
            <td>{{ formatDate(work.planned_finish_at) }}</td>
          </tr>
        </tbody>
      </v-table>

      <v-card-actions class="list-pagination">
        <v-select :model-value="pageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setPageSize(Number($event))" />
        <v-spacer />
        <v-pagination :model-value="page" :length="pageCount" :total-visible="5" density="compact" @update:model-value="setPage" />
      </v-card-actions>
      <EmptyState v-if="!isLoading && works.length === 0" title="Работ по текущим фильтрам нет" />
    </v-card>

    <DetailDrawer
      v-if="selectedWork"
      v-model="isWorkDrawerOpen"
      eyebrow="Работа"
      :title="selectedWork.work_title"
      :subtitle="`${selectedWork.request_display_number || selectedWork.request_number} · ${selectedWork.item_label || selectedWork.work_code || '-'}`"
      width="720"
      @close="closeWorkDrawer"
    >
      <template #meta>
        <v-chip :color="sourceTypeColor(selectedWork)" size="small" variant="tonal">{{ sourceTypeLabel(selectedWork) }}</v-chip>
        <v-chip :color="statusColor(selectedWork)" size="small" variant="tonal">{{ workStatusLabel(selectedWork) }}</v-chip>
        <span>{{ workAssigneeLabel(selectedWork) }}</span>
      </template>
      <template #actions>
        <v-btn :to="selectedWork.source_url" prepend-icon="mdi-open-in-new" variant="tonal">Открыть источник</v-btn>
      </template>
      <template #tabs>
        <v-tabs v-model="workDrawerTab" density="comfortable">
          <v-tab value="info">Информация</v-tab>
          <v-tab value="manage">Управление</v-tab>
          <v-tab value="history">История</v-tab>
          <v-tab value="chat">Чат</v-tab>
        </v-tabs>
      </template>

      <v-window v-model="workDrawerTab">
        <v-window-item value="info">
          <div class="drawer-info-grid">
            <div class="drawer-info-field">
              <span>Источник</span>
              <strong>{{ sourceTypeLabel(selectedWork) }}</strong>
            </div>
            <div class="drawer-info-field">
              <span>Исполнитель</span>
              <strong>{{ workAssigneeLabel(selectedWork) }}</strong>
            </div>
            <div class="drawer-info-field">
              <span>Количество</span>
              <strong>{{ quantityLabel(selectedWork) }}</strong>
            </div>
            <div class="drawer-info-field">
              <span>Плановый срок</span>
              <strong>{{ formatDate(selectedWork.planned_finish_at) }}</strong>
            </div>
            <div class="drawer-info-field">
              <span>Начало</span>
              <strong>{{ formatDateTime(selectedWork.actual_start_at) }}</strong>
            </div>
            <div class="drawer-info-field">
              <span>Завершение</span>
              <strong>{{ formatDateTime(selectedWork.actual_finish_at) }}</strong>
            </div>
            <div class="drawer-info-field drawer-info-field--wide">
              <span>Комментарий</span>
              <strong>{{ selectedWork.notes || "-" }}</strong>
            </div>
          </div>
        </v-window-item>

        <v-window-item value="manage">
          <div class="works-drawer-section">
            <h3>Действия</h3>
            <p>Из этой витрины диспетчер быстро открывает исходную карточку. Назначение, смена статуса и профильные операции выполняются в карточке заявки или заказа.</p>
            <v-btn :to="selectedWork.source_url" color="primary" prepend-icon="mdi-open-in-new">Открыть источник</v-btn>
          </div>
        </v-window-item>

        <v-window-item value="history">
          <div class="works-drawer-section">
            <h3>История</h3>
            <p>История исполнения остается в исходной карточке работы. Витрина показывает текущий статус, сроки и ответственного.</p>
          </div>
        </v-window-item>

        <v-window-item value="chat">
          <div class="works-drawer-section">
            <h3>Чат</h3>
            <p>Обсуждение ведется в исходной заявке или заказе, чтобы не дробить коммуникацию между витриной и карточкой объекта.</p>
            <v-btn :to="selectedWork.source_url" variant="tonal" prepend-icon="mdi-message-text-outline">Перейти к объекту</v-btn>
          </div>
        </v-window-item>
      </v-window>
    </DetailDrawer>
  </section>
</template>

<style scoped>
.works-page {
  display: grid;
  gap: 16px;
}

.works-page-description {
  color: var(--erp-muted);
  margin: 4px 0 0;
}

.works-kpi-grid {
  grid-template-columns: repeat(4, minmax(140px, 1fr));
}

.assignee-summary-grid {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
}

.assignee-summary-card {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  min-height: 78px;
  padding: 10px 12px;
}

.assignee-summary-card--more {
  background: var(--erp-muted-soft);
  border-style: dashed;
}

.assignee-summary-card__head {
  align-items: center;
  display: flex;
  gap: 10px;
  justify-content: space-between;
}

.assignee-summary-card span,
.assignee-summary-card small {
  color: var(--erp-muted);
  display: block;
  font-size: 12px;
}

.assignee-summary-card strong {
  color: var(--erp-foreground);
  display: block;
  font-size: 24px;
  line-height: 1.15;
}

.assignee-summary-card__progress {
  background: var(--erp-muted-soft);
  border-radius: 999px;
  height: 6px;
  margin-top: 10px;
  overflow: hidden;
}

.assignee-summary-card__progress span {
  background: var(--erp-brand);
  border-radius: inherit;
  display: block;
  height: 100%;
}

.works-filters,
.list-pagination {
  align-items: center;
  display: flex;
  gap: 12px;
}

.works-filters {
  flex-wrap: wrap;
}

.works-filters > * {
  flex: 1 1 180px;
  min-width: 180px;
}

.list-count {
  color: var(--erp-muted);
  font-size: 13px;
  font-weight: 500;
  padding: 0 16px 10px;
}

.list-pagination {
  border-top: 1px solid var(--erp-border);
}

.works-row--selected {
  background: var(--erp-brand-soft);
}

.works-row--overdue {
  box-shadow: inset 3px 0 0 rgb(var(--v-theme-error));
}

.drawer-info-grid {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.drawer-info-field {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  min-height: 58px;
  padding: 10px 12px;
}

.drawer-info-field--wide {
  grid-column: 1 / -1;
}

.drawer-info-field span {
  color: var(--erp-muted);
  display: block;
  font-size: 12px;
  margin-bottom: 5px;
}

.drawer-info-field strong {
  color: var(--erp-foreground);
  font-size: 14px;
  overflow-wrap: anywhere;
}

.works-drawer-section {
  display: grid;
  gap: 10px;
}

.works-drawer-section h3 {
  font-size: 16px;
  margin: 0;
}

.works-drawer-section p {
  color: var(--erp-muted);
  margin: 0;
}

@media (max-width: 900px) {
  .works-kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .works-table {
    min-width: 860px;
  }
}
</style>
