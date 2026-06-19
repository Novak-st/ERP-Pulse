<script setup lang="ts">
import { computed, onMounted, ref } from "vue"

import {
  listProductionOrdersPage,
  transferMicroelectronicsWip,
  type MicroelectronicsActiveStage,
  type ProductionOrderSummary,
} from "@/api/production"
import { listEmployees, type Employee } from "@/api/accounts"
import DataTableShell from "@/components/DataTableShell.vue"
import EmptyState from "@/components/EmptyState.vue"
import PageHeader from "@/components/PageHeader.vue"
import { useToastStore } from "@/stores/toasts"
import { selectInputText } from "@/utils/formInputs"
import { formatQuantity } from "@/utils/formatters"
import { userDisplayName } from "@/utils/users"

type MicroelectronicsEmployeeStage = Extract<
  MicroelectronicsActiveStage,
  "smt" | "manual_assembly" | "flashing" | "qc" | "rework"
>
type MicroelectronicsEmployeeTargetStage = MicroelectronicsEmployeeStage | "ready_for_stock"

type StageOption = {
  value: MicroelectronicsEmployeeStage
  title: string
}
type TargetStageOption = {
  value: MicroelectronicsEmployeeTargetStage
  title: string
}

const toasts = useToastStore()
const orders = ref<ProductionOrderSummary[]>([])
const employees = ref<Employee[]>([])
const isLoading = ref(false)
const isSaving = ref(false)
const errorMessage = ref("")
const isTransferDrawerOpen = ref(false)
const selectedOrder = ref<ProductionOrderSummary | null>(null)
const stageFilter = ref<MicroelectronicsEmployeeStage>("smt")
const targetStage = ref<MicroelectronicsEmployeeTargetStage>("manual_assembly")
const transferQuantity = ref("1.000")
const transferComment = ref("")
const selectedAssignees = ref<number[]>([])

const stages: StageOption[] = [
  { value: "smt", title: "SMT" },
  { value: "manual_assembly", title: "Ручная сборка" },
  { value: "flashing", title: "Прошивка" },
  { value: "qc", title: "ОТК" },
  { value: "rework", title: "Доработка" },
]
const targetStages: TargetStageOption[] = [
  { value: "smt", title: "SMT" },
  { value: "manual_assembly", title: "Ручная сборка" },
  { value: "flashing", title: "Прошивка" },
  { value: "qc", title: "ОТК" },
  { value: "ready_for_stock", title: "Готово на склад" },
  { value: "rework", title: "Доработка" },
]

const targetStageOptions = computed(() =>
  targetStages.map((stage) => ({
    ...stage,
    props: { disabled: stage.value === stageFilter.value },
  })),
)
const selectedStageTitle = computed(() => stageTitle(stageFilter.value))
const visibleOrders = computed(() =>
  orders.value
    .map((order) => ({
      order,
      quantity: stageQuantity(order, stageFilter.value),
    }))
    .filter((row) => row.quantity > 0),
)
const employeeOptions = computed(() =>
  employees.value.map((employee) => ({
    title: userDisplayName(employee),
    value: employee.id,
    subtitle: employee.username,
  })),
)
const requiresReworkComment = computed(() => targetStage.value === "rework")
const commentRules = computed(() =>
  requiresReworkComment.value
    ? [(value: string) => Boolean(value?.trim()) || "Укажите причину перевода в доработку"]
    : [],
)
const canSubmitTransfer = computed(() =>
  Boolean(
    selectedOrder.value
    && transferQuantity.value
    && targetStage.value
    && targetStage.value !== stageFilter.value
    && selectedAssignees.value.length > 0
    && (!requiresReworkComment.value || transferComment.value.trim()),
  ),
)

function stageTitle(stage: MicroelectronicsEmployeeStage) {
  return stages.find((option) => option.value === stage)?.title ?? stage
}

function numericQuantity(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") return 0
  const numberValue = Number(value)
  return Number.isFinite(numberValue) ? numberValue : 0
}

function stageQuantity(order: ProductionOrderSummary, stage: MicroelectronicsEmployeeStage) {
  return numericQuantity(order.wip_balances?.[stage])
}

function controllerLabel(order: ProductionOrderSummary) {
  const sourceLabel = [order.source_component_sku, order.source_component_name].filter(Boolean).join(" · ")
  if (sourceLabel) return sourceLabel
  if (order.customer_order_number) return order.customer_order_number
  return order.customer_name || "—"
}

function nextStage(stage: MicroelectronicsEmployeeStage): MicroelectronicsEmployeeTargetStage {
  const flow: Record<MicroelectronicsEmployeeStage, MicroelectronicsEmployeeTargetStage> = {
    smt: "manual_assembly",
    manual_assembly: "flashing",
    flashing: "qc",
    qc: "ready_for_stock",
    rework: "qc",
  }
  return flow[stage]
}

async function loadOrders() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const response = await listProductionOrdersPage({
      productionArea: "microelectronics",
      pageSize: 100,
    })
    orders.value = response.results
  } catch {
    errorMessage.value = "Не удалось загрузить партии микроэлектроники."
  } finally {
    isLoading.value = false
  }
}

async function loadEmployees() {
  try {
    employees.value = await listEmployees({ moduleAction: "microelectronics" })
  } catch {
    errorMessage.value = "Не удалось загрузить список ответственных."
  }
}

function openTransferDrawer(order: ProductionOrderSummary) {
  selectedOrder.value = order
  targetStage.value = nextStage(stageFilter.value)
  transferQuantity.value = formatQuantity(stageQuantity(order, stageFilter.value), "1.000").replace(/\s/g, "").replace(",", ".")
  if (transferQuantity.value === "-" || transferQuantity.value === "0") transferQuantity.value = "1.000"
  transferComment.value = ""
  selectedAssignees.value = []
  isTransferDrawerOpen.value = true
}

async function submitTransfer() {
  if (!selectedOrder.value || !canSubmitTransfer.value) return
  isSaving.value = true
  errorMessage.value = ""
  try {
    await transferMicroelectronicsWip(selectedOrder.value.id, {
      source_stage: stageFilter.value,
      target_stage: targetStage.value,
      quantity: transferQuantity.value,
      comment: transferComment.value,
      assignees: selectedAssignees.value,
    })
    isTransferDrawerOpen.value = false
    toasts.success("Партия переведена на следующий этап.")
    await loadOrders()
  } catch {
    errorMessage.value = "Не удалось перевести партию."
  } finally {
    isSaving.value = false
  }
}

onMounted(() => {
  void loadOrders()
  void loadEmployees()
})
</script>

<template>
  <section class="page-wrap microelectronics-queue-view">
    <page-header title="Микроэлектроника" />

    <v-alert v-if="errorMessage" class="mb-4" density="compact" type="error" variant="tonal">
      {{ errorMessage }}
    </v-alert>

    <data-table-shell
      :count-text="`${visibleOrders.length} партий`"
      :empty="visibleOrders.length === 0"
      empty-text="В выбранном этапе нет партий с остатком."
      empty-title="Очередь пуста"
      :loading="isLoading"
      title="Очередь этапа"
    >
      <template #tabs>
        <v-tabs v-model="stageFilter" class="stage-tabs" density="compact">
          <v-tab v-for="stage in stages" :key="stage.value" :value="stage.value">
            {{ stage.title }}
          </v-tab>
        </v-tabs>
      </template>

      <div class="table-scroll">
        <table class="queue-table">
          <thead>
            <tr>
              <th>Партия</th>
              <th>Контроллер / изделие</th>
              <th class="text-right">{{ selectedStageTitle }}</th>
              <th class="actions-col"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in visibleOrders" :key="row.order.id">
              <td>
                <strong>{{ row.order.number }}</strong>
              </td>
              <td>{{ controllerLabel(row.order) }}</td>
              <td class="text-right">{{ formatQuantity(row.quantity) }}</td>
              <td class="actions-cell">
                <v-btn
                  color="primary"
                  density="comfortable"
                  prepend-icon="mdi-swap-horizontal"
                  size="small"
                  variant="tonal"
                  @click="openTransferDrawer(row.order)"
                >
                  Перевести
                </v-btn>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <template #empty>
        <empty-state
          title="Очередь пуста"
          text="В выбранном этапе нет партий с остатком."
        />
      </template>
    </data-table-shell>

    <v-navigation-drawer v-model="isTransferDrawerOpen" location="right" temporary width="520">
      <div class="drawer-content">
        <div class="drawer-header">
          <div>
            <span class="drawer-kicker">Перевод НЗП</span>
            <h2>{{ selectedOrder?.number }}</h2>
          </div>
          <v-btn icon="mdi-close" variant="text" aria-label="Закрыть" @click="isTransferDrawerOpen = false" />
        </div>

        <v-alert class="mb-4" density="compact" type="info" variant="tonal">
          {{ selectedStageTitle }}: {{ selectedOrder ? formatQuantity(stageQuantity(selectedOrder, stageFilter)) : "0" }}
        </v-alert>

        <v-form @submit.prevent="submitTransfer">
          <v-select
            v-model="targetStage"
            class="mb-3"
            density="compact"
            hide-details="auto"
            item-title="title"
            item-value="value"
            :items="targetStageOptions"
            label="Целевой этап"
            variant="outlined"
          />
          <v-text-field
            v-model="transferQuantity"
            class="mb-3"
            density="compact"
            hide-details="auto"
            label="Количество"
            min="0.001"
            step="0.001"
            type="number"
            variant="outlined"
            @focus="selectInputText"
          />
          <v-textarea
            v-model="transferComment"
            class="mb-4"
            density="compact"
            hide-details="auto"
            label="Комментарий"
            rows="3"
            :rules="commentRules"
            variant="outlined"
          />
          <v-select
            v-model="selectedAssignees"
            class="mb-4"
            chips
            closable-chips
            density="compact"
            hide-details="auto"
            :items="employeeOptions"
            label="Ответственные"
            multiple
            variant="outlined"
          />
          <v-btn
            block
            color="primary"
            :disabled="!canSubmitTransfer"
            :loading="isSaving"
            prepend-icon="mdi-check"
            type="submit"
          >
            Перевести
          </v-btn>
        </v-form>
      </div>
    </v-navigation-drawer>
  </section>
</template>

<style scoped>
.microelectronics-queue-view {
  padding-bottom: 28px;
}

.stage-tabs {
  border-top: 1px solid var(--erp-border);
}

.table-scroll {
  overflow-x: auto;
}

.queue-table {
  border-collapse: collapse;
  min-width: 720px;
  width: 100%;
}

.queue-table th,
.queue-table td {
  border-bottom: 1px solid var(--erp-border);
  font-size: 13px;
  padding: 10px 14px;
  vertical-align: middle;
}

.queue-table th {
  color: var(--erp-muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0;
  text-align: left;
  text-transform: uppercase;
}

.queue-table tbody tr:hover {
  background: var(--erp-surface-muted);
}

.actions-col {
  width: 132px;
}

.actions-cell {
  text-align: right;
}

.drawer-content {
  padding: 18px;
}

.drawer-header {
  align-items: flex-start;
  display: flex;
  gap: 12px;
  justify-content: space-between;
  margin-bottom: 18px;
}

.drawer-header h2 {
  font-size: 20px;
  line-height: 1.2;
  margin: 2px 0 0;
}

.drawer-kicker {
  color: var(--erp-muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

@media (max-width: 720px) {
  .queue-table {
    min-width: 640px;
  }

  :deep(.v-navigation-drawer--right) {
    max-width: 100vw;
    width: 100vw !important;
  }
}
</style>
