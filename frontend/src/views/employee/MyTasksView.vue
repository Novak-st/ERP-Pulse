<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { listRoomsPage } from "@/api/messaging"
import { listMyRepairTasks, updateRepairTaskStatus, type RepairTask, type RepairTaskStatus } from "@/api/repairs"
import {
  deleteSoftwareDevelopmentTaskFile,
  listMySoftwareDevelopmentTasks,
  listMyTasks,
  listSoftwareDevelopmentTaskFiles,
  updateSoftwareDevelopmentTaskStatus,
  updateTaskStatus,
  uploadSoftwareDevelopmentTaskFiles,
  type ProductionTask,
  type SoftwareDevelopmentTask,
  type SoftwareTaskStatus,
} from "@/api/tasks"
import type { FileAttachment } from "@/api/purchasing"
import EmptyState from "@/components/EmptyState.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import ObjectDiscussion from "@/components/ObjectDiscussion.vue"
import StatusChip from "@/components/StatusChip.vue"
import { selectInputText } from "@/utils/formInputs"
import { formatQuantity } from "@/utils/formatters"

type EmployeeTaskKind = "production" | "repair" | "software"
type DiscussionTargetType = "production_task" | "repair_request"

interface EmployeeTaskRow {
  key: string
  kind: EmployeeTaskKind
  typeLabel: string
  typeColor: string
  id: number
  source: ProductionTask | RepairTask | SoftwareDevelopmentTask
  orderNumber: string
  lineNo: number
  itemName: string
  operationName: string
  status: string
  actualStartAt: string | null
  actualFinishAt: string | null
  plannedQuantity: string
  actualQuantity: string
  actualDurationMinutes: number | null
  discussionTargetType: DiscussionTargetType
  discussionTargetId: number
}

const productionTasks = ref<ProductionTask[]>([])
const repairTasks = ref<RepairTask[]>([])
const softwareTasks = ref<SoftwareDevelopmentTask[]>([])
const isLoading = ref(false)
const errorMessage = ref("")
const taskTabs = ref("active")
const isCompleteDialogOpen = ref(false)
const isSoftwareTaskDrawerOpen = ref(false)
const isSoftwareTaskSaving = ref(false)
const isCompletingTask = ref(false)
const selectedTaskToComplete = ref<EmployeeTaskRow | null>(null)
const selectedTaskForDiscussion = ref<EmployeeTaskRow | null>(null)
const selectedSoftwareTask = ref<SoftwareDevelopmentTask | null>(null)
const isTaskDiscussionOpen = ref(false)
const completeQuantity = ref("")
const softwareResultForm = ref({
  status: "new" as SoftwareTaskStatus,
  software_version: "",
  result_link: "",
  result_comment: "",
})
const softwareTaskFiles = ref<FileAttachment[]>([])
const softwareTaskUploadFiles = ref<File[]>([])
const softwareTaskDeletingFileIds = ref<number[]>([])
const taskDiscussionUnreadCounts = ref<Record<string, number>>({})
let taskDiscussionUnreadTimer: number | null = null

const statusActions = [
  { value: "in_progress", label: "В работу", icon: "mdi-play", color: "primary" },
  { value: "paused", label: "Пауза", icon: "mdi-pause", color: "warning" },
  { value: "done", label: "Готово", icon: "mdi-check", color: "success" },
]

const tasks = computed<EmployeeTaskRow[]>(() => [
  ...productionTasks.value.map((task) => ({
    key: `production:${task.id}`,
    kind: "production" as const,
    typeLabel: "Производство",
    typeColor: "primary",
    id: task.id,
    source: task,
    orderNumber: task.order_number,
    lineNo: task.order_line_no,
    itemName: task.item_name,
    operationName: task.operation_name,
    status: task.status,
    actualStartAt: task.actual_start_at,
    actualFinishAt: task.actual_finish_at,
    plannedQuantity: task.planned_quantity,
    actualQuantity: task.actual_quantity,
    actualDurationMinutes: task.actual_duration_minutes,
    discussionTargetType: "production_task" as const,
    discussionTargetId: task.id,
  })),
  ...repairTasks.value.map((task) => ({
    key: `repair:${task.id}`,
    kind: "repair" as const,
    typeLabel: "Ремонт",
    typeColor: "teal",
    id: task.id,
    source: task,
    orderNumber: task.repair_request_display_number || "-",
    lineNo: task.line_no,
    itemName: task.equipment_label,
    operationName: "Ремонт",
    status: task.status,
    actualStartAt: task.actual_start_at,
    actualFinishAt: task.actual_finish_at,
    plannedQuantity: task.planned_quantity,
    actualQuantity: task.actual_quantity,
    actualDurationMinutes: null,
    discussionTargetType: "repair_request" as const,
    discussionTargetId: task.repair_request,
  })),
  ...softwareTasks.value.map((task) => ({
    key: `software:${task.id}`,
    kind: "software" as const,
    typeLabel: "ПО",
    typeColor: "indigo",
    id: task.id,
    source: task,
    orderNumber: task.order_number,
    lineNo: task.order_line_no ?? 0,
    itemName: task.item_name || "-",
    operationName: "Разработка ПО",
    status: task.status,
    actualStartAt: task.actual_start_at,
    actualFinishAt: task.actual_finish_at,
    plannedQuantity: "1.000",
    actualQuantity: task.status === "done" ? "1.000" : "0.000",
    actualDurationMinutes: null,
    discussionTargetType: "production_task" as const,
    discussionTargetId: 0,
  })),
])
const activeTasks = computed(() => tasks.value.filter((task) => !["done", "cancelled"].includes(task.status)))
const completedTasks = computed(() => tasks.value.filter((task) => task.status === "done"))
const employeeTaskKpis = computed(() => [
  {
    label: "Активные задачи",
    value: activeTasks.value.length,
    icon: "mdi-clipboard-clock-outline",
    tone: "info",
  },
  {
    label: "Всего назначено",
    value: tasks.value.length,
    icon: "mdi-clipboard-list-outline",
    tone: "brand",
  },
  {
    label: "Выполненные",
    value: completedTasks.value.length,
    icon: "mdi-check-circle-outline",
    tone: "success",
  },
])
const visibleTasks = computed(() => (taskTabs.value === "active" ? activeTasks.value : completedTasks.value))

function isCurrentAction(task: EmployeeTaskRow, status: string) {
  return task.status === status
}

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

function quantityDifference(left: string, right: string) {
  return Math.max(Number(left) - Number(right), 0).toFixed(3)
}

function remainingTaskQuantity(task: EmployeeTaskRow) {
  return quantityDifference(task.plannedQuantity, task.actualQuantity)
}

function taskProgressText(task: EmployeeTaskRow) {
  return `${formatQuantity(task.actualQuantity)} / ${formatQuantity(task.plannedQuantity)}`
}

function taskDiscussionKey(task: EmployeeTaskRow) {
  return `${task.discussionTargetType}:${task.discussionTargetId}`
}

function taskDiscussionUnreadCount(task: EmployeeTaskRow) {
  return taskDiscussionUnreadCounts.value[taskDiscussionKey(task)] ?? 0
}

function taskDiscussionUnreadBadge(task: EmployeeTaskRow) {
  const count = taskDiscussionUnreadCount(task)
  return count > 99 ? "99+" : String(count)
}

async function loadTasks() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const [production, repair, software] = await Promise.all([
      listMyTasks(),
      listMyRepairTasks({ pageSize: 200 }),
      listMySoftwareDevelopmentTasks(),
    ])
    productionTasks.value = production
    repairTasks.value = repair.results
    softwareTasks.value = software
    await loadTaskDiscussionUnreadCounts()
  } catch {
    errorMessage.value = "Не удалось загрузить задачи."
  } finally {
    isLoading.value = false
  }
}

async function loadTaskDiscussionUnreadCounts() {
  if (isTaskDiscussionOpen.value) return
  try {
    const page = await listRoomsPage({ pageSize: 200, ordering: "-updated_at" })
    const counts: Record<string, number> = {}
    page.results.forEach((room) => {
      if (room.target?.type === "production_task" || room.target?.type === "repair_request") {
        counts[`${room.target.type}:${room.target.id}`] = room.unread_count
      }
    })
    taskDiscussionUnreadCounts.value = counts
  } catch {
    taskDiscussionUnreadCounts.value = {}
  }
}

function openTaskDiscussion(task: EmployeeTaskRow) {
  selectedTaskForDiscussion.value = task
  isTaskDiscussionOpen.value = true
  taskDiscussionUnreadCounts.value = {
    ...taskDiscussionUnreadCounts.value,
    [taskDiscussionKey(task)]: 0,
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

async function setStatus(task: EmployeeTaskRow, status: string, quantityDone?: string) {
  if (task.kind === "production") {
    const updated = await updateTaskStatus(task.id, status, quantityDone)
    const index = productionTasks.value.findIndex((row) => row.id === task.id)
    if (index !== -1) productionTasks.value[index] = updated
    return
  }

  if (task.kind === "software") {
    const updated = await updateSoftwareDevelopmentTaskStatus(task.id, {
      status: status as SoftwareTaskStatus,
    })
    const index = softwareTasks.value.findIndex((row) => row.id === task.id)
    if (index !== -1) softwareTasks.value[index] = updated
    return
  }

  const updated = await updateRepairTaskStatus(task.id, {
    status: status as RepairTaskStatus,
    quantity_done: quantityDone,
  })
  const index = repairTasks.value.findIndex((row) => row.id === task.id)
  if (index !== -1) repairTasks.value[index] = updated
}

function openCompleteDialog(task: EmployeeTaskRow) {
  selectedTaskToComplete.value = task
  completeQuantity.value = remainingTaskQuantity(task)
  isCompleteDialogOpen.value = true
}

function closeCompleteDialog() {
  isCompleteDialogOpen.value = false
  selectedTaskToComplete.value = null
  completeQuantity.value = ""
}

async function submitCompleteQuantity() {
  if (!selectedTaskToComplete.value) return
  isCompletingTask.value = true
  errorMessage.value = ""
  try {
    await setStatus(selectedTaskToComplete.value, "done", completeQuantity.value)
    closeCompleteDialog()
  } catch {
    errorMessage.value = "Не удалось сохранить выполненное количество."
  } finally {
    isCompletingTask.value = false
  }
}

async function reopenCompletedTask(task: EmployeeTaskRow) {
  await setStatus(task, "in_progress")
}

async function openSoftwareTask(task: EmployeeTaskRow) {
  if (task.kind !== "software") return
  const source = task.source as SoftwareDevelopmentTask
  selectedSoftwareTask.value = source
  softwareResultForm.value = {
    status: source.status,
    software_version: source.software_version,
    result_link: source.result_link,
    result_comment: source.result_comment,
  }
  softwareTaskUploadFiles.value = []
  isSoftwareTaskDrawerOpen.value = true
  await loadSoftwareTaskFiles(source.id)
}

async function loadSoftwareTaskFiles(taskId: number) {
  try {
    softwareTaskFiles.value = await listSoftwareDevelopmentTaskFiles(taskId)
  } catch {
    softwareTaskFiles.value = []
  }
}

async function submitSoftwareTaskResult() {
  if (!selectedSoftwareTask.value) return
  isSoftwareTaskSaving.value = true
  errorMessage.value = ""
  try {
    const updated = await updateSoftwareDevelopmentTaskStatus(selectedSoftwareTask.value.id, softwareResultForm.value)
    if (softwareTaskUploadFiles.value.length) {
      await uploadSoftwareDevelopmentTaskFiles(updated.id, softwareTaskUploadFiles.value)
      await loadSoftwareTaskFiles(updated.id)
    }
    const index = softwareTasks.value.findIndex((row) => row.id === updated.id)
    if (index !== -1) softwareTasks.value[index] = updated
    selectedSoftwareTask.value = updated
    softwareTaskUploadFiles.value = []
    isSoftwareTaskDrawerOpen.value = false
  } catch {
    errorMessage.value = "Не удалось сохранить результат разработки ПО."
  } finally {
    isSoftwareTaskSaving.value = false
  }
}

async function deleteSoftwareTaskFile(file: FileAttachment) {
  if (!selectedSoftwareTask.value) return
  softwareTaskDeletingFileIds.value.push(file.id)
  try {
    await deleteSoftwareDevelopmentTaskFile(selectedSoftwareTask.value.id, file.id)
    await loadSoftwareTaskFiles(selectedSoftwareTask.value.id)
  } catch {
    errorMessage.value = "Не удалось удалить файл задания ПО."
  } finally {
    softwareTaskDeletingFileIds.value = softwareTaskDeletingFileIds.value.filter((id) => id !== file.id)
  }
}

onMounted(() => {
  loadTasks()
  startTaskDiscussionUnreadPolling()
})

watch(isTaskDiscussionOpen, (isOpen, wasOpen) => {
  if (!isOpen && wasOpen) {
    selectedTaskForDiscussion.value = null
    void loadTaskDiscussionUnreadCounts()
  }
})

onBeforeUnmount(() => {
  stopTaskDiscussionUnreadPolling()
})
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Мои задачи</h1>
      </div>
      <v-btn color="primary" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadTasks">
        Обновить
      </v-btn>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
      {{ errorMessage }}
    </v-alert>

    <div class="metric-grid mb-4">
      <v-card
        v-for="kpi in employeeTaskKpis"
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

    <v-tabs v-model="taskTabs" density="comfortable" class="mb-3">
      <v-tab value="active">Активные</v-tab>
      <v-tab value="done">Выполненные</v-tab>
    </v-tabs>

    <v-card class="dense-table">
      <v-table density="compact">
        <thead>
          <tr>
            <th>Тип</th>
            <th>Заказ</th>
            <th>Номенклатура</th>
            <th class="text-right">Кол-во</th>
            <th class="text-right">Выполнено</th>
            <th>Начало</th>
            <th>Финиш</th>
            <th>Операция</th>
            <th>Этап / действия</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="task in visibleTasks" :key="task.key">
            <td>
              <v-chip :color="task.typeColor" size="small" variant="tonal">
                {{ task.typeLabel }}
              </v-chip>
            </td>
            <td>{{ task.orderNumber }}</td>
            <td>{{ task.itemName }}</td>
            <td class="text-right">{{ formatQuantity(task.plannedQuantity) }}</td>
            <td class="text-right">
              <div>{{ taskProgressText(task) }}</div>
              <div class="task-remaining">ост. {{ formatQuantity(remainingTaskQuantity(task)) }}</div>
            </td>
            <td>{{ formatDate(task.actualStartAt) }}</td>
            <td>{{ formatDate(task.actualFinishAt) }}</td>
            <td>
              <div class="task-operation-cell">
                <span>{{ task.operationName }}</span>
                <v-tooltip v-if="task.kind !== 'software'" text="Чат">
                  <template #activator="{ props }">
                    <v-badge
                      :model-value="taskDiscussionUnreadCount(task) > 0"
                      :content="taskDiscussionUnreadBadge(task)"
                      color="error"
                      offset-x="3"
                      offset-y="3"
                    >
                      <v-btn
                        v-bind="props"
                        icon="mdi-comment-text-outline"
                        size="x-small"
                        variant="text"
                        @click="openTaskDiscussion(task)"
                      />
                    </v-badge>
                  </template>
                </v-tooltip>
              </div>
            </td>
            <td>
              <div v-if="task.kind === 'software'" class="done-state">
                <status-chip :value="task.status" />
                <v-btn
                  size="small"
                  color="primary"
                  variant="tonal"
                  prepend-icon="mdi-open-in-new"
                  @click="openSoftwareTask(task)"
                >
                  Открыть
                </v-btn>
              </div>
              <div v-else-if="task.status === 'done'" class="done-state">
                <status-chip :value="task.status" />
                <span v-if="task.actualDurationMinutes !== null">{{ task.actualDurationMinutes }} мин</span>
                <v-btn
                  size="small"
                  color="primary"
                  variant="tonal"
                  prepend-icon="mdi-restart"
                  @click="reopenCompletedTask(task)"
                >
                  Вернуть в работу
                </v-btn>
              </div>
              <v-btn-toggle v-else divided density="compact" class="status-actions">
                <v-btn
                  v-for="action in statusActions"
                  :key="action.value"
                  size="small"
                  :color="action.color"
                  :prepend-icon="action.icon"
                  :variant="isCurrentAction(task, action.value) ? 'flat' : 'tonal'"
                  :disabled="isCurrentAction(task, action.value) || (action.value === 'done' && Number(remainingTaskQuantity(task)) <= 0)"
                  @click="action.value === 'done' ? openCompleteDialog(task) : setStatus(task, action.value)"
                >
                  {{ action.label }}
                </v-btn>
              </v-btn-toggle>
            </td>
          </tr>
        </tbody>
      </v-table>
    </v-card>

    <empty-state
      v-if="!isLoading && visibleTasks.length === 0"
      :title="taskTabs === 'active' ? 'Активных задач нет' : 'Выполненных задач нет'"
      text="Назначенные задачи появятся здесь после создания маршрута диспетчером."
    />

    <v-navigation-drawer v-model="isSoftwareTaskDrawerOpen" location="right" temporary width="620">
      <div v-if="selectedSoftwareTask" class="software-task-drawer">
        <div class="software-task-drawer__header">
          <div>
            <span class="software-task-drawer__eyebrow">ПО</span>
            <h2>Разработка ПО</h2>
            <p>{{ selectedSoftwareTask.order_number }} · {{ selectedSoftwareTask.item_name || "-" }}</p>
          </div>
          <v-btn icon="mdi-close" variant="text" aria-label="Закрыть" @click="isSoftwareTaskDrawerOpen = false" />
        </div>

        <div class="software-task-info">
          <div><span>Срок</span><strong>{{ formatDate(selectedSoftwareTask.due_date) }}</strong></div>
          <div><span>Строка</span><strong>{{ selectedSoftwareTask.order_line_no || "Заказ целиком" }}</strong></div>
          <div><span>Питание</span><strong>{{ selectedSoftwareTask.power_supply || "-" }}</strong></div>
          <div><span>АКБ</span><strong>{{ selectedSoftwareTask.battery_voltage || "-" }} {{ selectedSoftwareTask.battery_capacity || "" }}</strong></div>
          <div><span>Контроллер</span><strong>{{ selectedSoftwareTask.controller || "-" }}</strong></div>
          <div><span>Канал 1</span><strong>{{ selectedSoftwareTask.channel_1 || "-" }} {{ selectedSoftwareTask.channel_1_pwm || "" }}</strong></div>
          <div><span>Канал 2</span><strong>{{ selectedSoftwareTask.channel_2 || "-" }} {{ selectedSoftwareTask.channel_2_pwm || "" }}</strong></div>
          <div><span>Модуль</span><strong>{{ selectedSoftwareTask.expansion_module || "-" }}</strong></div>
          <div><span>РМ</span><strong>{{ selectedSoftwareTask.has_rm ? "Да" : "Нет" }}</strong></div>
          <div><span>Телеметрия</span><strong>{{ selectedSoftwareTask.has_telemetry ? "Да" : "Нет" }}</strong></div>
          <div class="software-task-info__wide"><span>Комментарий</span><strong>{{ selectedSoftwareTask.request_comment || "-" }}</strong></div>
        </div>

        <div class="software-task-result">
          <v-select
            v-model="softwareResultForm.status"
            :items="[
              { title: 'Новая', value: 'new' },
              { title: 'В работе', value: 'in_work' },
              { title: 'Выполнена', value: 'done' },
            ]"
            label="Статус"
            density="compact"
          />
          <v-text-field v-model="softwareResultForm.software_version" label="Версия ПО" density="compact" />
          <v-text-field v-model="softwareResultForm.result_link" label="Ссылка на результат" density="compact" />
          <v-textarea v-model="softwareResultForm.result_comment" label="Комментарий" density="compact" rows="2" />
          <FileAttachmentList
            :files="softwareTaskFiles"
            empty-text="Файлы задания ПО не прикреплены."
            :deleting-ids="softwareTaskDeletingFileIds"
            @delete="deleteSoftwareTaskFile"
          />
          <v-file-input
            v-model="softwareTaskUploadFiles"
            density="compact"
            multiple
            prepend-icon="mdi-paperclip"
            label="Добавить файлы"
          />
        </div>

        <div class="software-task-drawer__actions">
          <v-spacer />
          <v-btn variant="text" :disabled="isSoftwareTaskSaving" @click="isSoftwareTaskDrawerOpen = false">Отмена</v-btn>
          <v-btn color="primary" :loading="isSoftwareTaskSaving" @click="submitSoftwareTaskResult">Сохранить</v-btn>
        </div>
      </div>
    </v-navigation-drawer>

    <v-navigation-drawer v-model="isTaskDiscussionOpen" location="right" temporary width="560">
      <div v-if="selectedTaskForDiscussion" class="task-chat-drawer">
        <div class="task-chat-drawer__header">
          <div>
            <span class="task-chat-drawer__eyebrow">Задание</span>
            <h2>Чат</h2>
            <p>
              {{ selectedTaskForDiscussion.orderNumber }} · строка {{ selectedTaskForDiscussion.lineNo }} ·
              {{ selectedTaskForDiscussion.operationName }}
            </p>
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
          :target-type="selectedTaskForDiscussion.discussionTargetType"
          :target-id="selectedTaskForDiscussion.discussionTargetId"
          title="Обсуждение задания"
        />
      </div>
    </v-navigation-drawer>

    <v-dialog v-model="isCompleteDialogOpen" max-width="520">
      <v-card>
        <v-card-title>Выполнить задание</v-card-title>
        <v-card-text v-if="selectedTaskToComplete">
          <div class="dialog-summary mb-3">
            {{ selectedTaskToComplete.operationName }} · строка {{ selectedTaskToComplete.lineNo }}
          </div>
          <div class="text-medium-emphasis mb-3">
            План: {{ formatQuantity(selectedTaskToComplete.plannedQuantity) }} · Выполнено: {{ formatQuantity(selectedTaskToComplete.actualQuantity) }} · Осталось: {{ formatQuantity(remainingTaskQuantity(selectedTaskToComplete)) }}
          </div>
          <v-text-field
            v-model="completeQuantity"
            label="Количество выполнено"
            type="number"
            min="0"
            step="0.001"
            density="compact"
            @focus="selectInputText"
          />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="closeCompleteDialog">Отмена</v-btn>
          <v-btn color="success" :loading="isCompletingTask" @click="submitCompleteQuantity">Готово</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.status-actions {
  min-width: 292px;
}

.done-state {
  align-items: center;
  color: var(--erp-text-medium);
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 13px;
}

.task-operation-cell {
  align-items: center;
  display: flex;
  gap: 6px;
}

.task-remaining {
  color: var(--erp-text-muted);
  font-size: 12px;
}

:deep(.v-navigation-drawer--right) {
  background: var(--erp-surface-muted);
  border-left: 1px solid var(--erp-border-control);
  box-shadow: var(--erp-shadow-panel-side);
}

.task-chat-drawer {
  display: grid;
  gap: 18px;
  padding: 20px;
}

.task-chat-drawer__header {
  align-items: flex-start;
  display: flex;
  gap: 16px;
  justify-content: space-between;
}

.task-chat-drawer__eyebrow {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.task-chat-drawer__header h2 {
  color: var(--erp-text-strong);
  font-size: 22px;
  line-height: 1.2;
  margin: 4px 0 2px;
}

.task-chat-drawer__header p {
  color: var(--erp-text-medium);
  margin: 0;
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

.software-task-info,
.software-task-result {
  display: grid;
  gap: 10px 12px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.software-task-result > * {
  grid-column: 1 / -1;
}

.software-task-info div {
  border: 1px solid var(--erp-border-control);
  border-radius: 8px;
  min-width: 0;
  padding: 10px;
}

.software-task-info span {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  margin-bottom: 4px;
}

.software-task-info strong {
  color: var(--erp-text-strong);
  display: block;
  font-size: 13px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.software-task-info__wide,
.software-task-drawer__actions {
  grid-column: 1 / -1;
}

.software-task-drawer__actions {
  align-items: center;
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}

@media (max-width: 700px) {
  .software-task-info,
  .software-task-result {
    grid-template-columns: 1fr;
  }
}
</style>
