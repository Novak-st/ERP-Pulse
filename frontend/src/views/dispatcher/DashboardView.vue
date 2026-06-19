<script setup lang="ts">
import { computed, onMounted, ref } from "vue"

import { listStockBalances, type StockBalance } from "@/api/inventory"
import { listProductionOrders, type ProductionOrderSummary } from "@/api/production"
import EmptyState from "@/components/EmptyState.vue"
import StatusChip from "@/components/StatusChip.vue"
import { formatQuantity } from "@/utils/formatters"

import { buildDashboardRisks, summarizeDashboardRisks, type DashboardRisk } from "./dashboardRisks"

const orders = ref<ProductionOrderSummary[]>([])
const balances = ref<StockBalance[]>([])
const isLoading = ref(false)
const errorMessage = ref("")

const activeOrders = computed(() =>
  orders.value.filter((order) => !["ready", "shipped"].includes(order.status)),
)
const shortageAllRows = computed(() => balances.value.filter((row) => Number(row.quantity_available) < 0))
const shortageRows = computed(() => shortageAllRows.value.slice(0, 6))
const dashboardRisks = computed(() => buildDashboardRisks(orders.value))
const riskRows = computed(() => dashboardRisks.value.slice(0, 8))
const riskSummary = computed(() => summarizeDashboardRisks(dashboardRisks.value))
const dashboardKpis = computed(() => [
  {
    label: "Активные заказы",
    value: activeOrders.value.length,
    icon: "mdi-clipboard-list-outline",
    tone: "brand",
  },
  {
    label: "Просрочено",
    value: riskSummary.value.overdue,
    icon: "mdi-alert-circle-outline",
    tone: "danger",
  },
  {
    label: "Позиции с дефицитом",
    value: shortageAllRows.value.length,
    icon: "mdi-package-variant-closed-alert",
    tone: "warning",
  },
  {
    label: "Готово к отгрузке",
    value: riskSummary.value.readyToShip,
    icon: "mdi-check-circle-outline",
    tone: "success",
  },
])

function formatPlannedDate(value: string | null) {
  if (!value) return "-"

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
  }).format(date)
}

function riskPriorityColor(priority: DashboardRisk["priority"]) {
  if (priority === "high") return "error"
  if (priority === "medium") return "warning"
  return "default"
}

function riskPriorityLabel(priority: DashboardRisk["priority"]) {
  if (priority === "high") return "Высокий"
  if (priority === "medium") return "Средний"
  return "Низкий"
}

async function loadDashboard() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const [orderRows, balanceRows] = await Promise.all([listProductionOrders(), listStockBalances()])
    orders.value = orderRows
    balances.value = balanceRows
  } catch {
    errorMessage.value = "Не удалось загрузить данные рабочего стола."
  } finally {
    isLoading.value = false
  }
}

onMounted(loadDashboard)
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Рабочий стол диспетчера</h1>
      </div>
      <v-btn color="primary" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadDashboard">
        Обновить
      </v-btn>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
      {{ errorMessage }}
    </v-alert>

    <div class="metric-grid mb-4">
      <v-card
        v-for="kpi in dashboardKpis"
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

    <v-row>
      <v-col cols="12" lg="7">
        <v-card class="dense-table">
          <v-card-title>Производственные заказы</v-card-title>
          <v-table density="compact">
            <thead>
              <tr>
                <th>Номер</th>
                <th>Клиент</th>
                <th>Статус</th>
                <th class="text-right">Строки</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="order in orders" :key="order.id">
                <td>{{ order.number }}</td>
                <td>{{ order.customer_name || "-" }}</td>
                <td><status-chip :value="order.status" /></td>
                <td class="text-right">{{ order.lines_count }}</td>
              </tr>
            </tbody>
          </v-table>
          <empty-state v-if="!isLoading && orders.length === 0" title="Заказов пока нет" />
        </v-card>
      </v-col>

      <v-col cols="12" lg="5">
        <v-card class="dense-table">
          <v-card-title class="risk-card-title">
            <span>Риски выполнения</span>
            <div class="risk-summary">
              <v-chip size="small" color="error" variant="tonal">Просрочено {{ riskSummary.overdue }}</v-chip>
              <v-chip size="small" color="error" variant="tonal">Дефицит {{ riskSummary.shortage }}</v-chip>
              <v-chip size="small" color="warning" variant="tonal">Без анализа {{ riskSummary.notChecked }}</v-chip>
              <v-chip size="small" color="success" variant="tonal">К отгрузке {{ riskSummary.readyToShip }}</v-chip>
            </div>
          </v-card-title>
          <v-table density="compact">
            <thead>
              <tr>
                <th>Заказ</th>
                <th>Срок</th>
                <th>Риск</th>
                <th>Приоритет</th>
                <th class="table-actions"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="risk in riskRows" :key="`${risk.orderId}-${risk.reason}`">
                <td>
                  <strong>{{ risk.orderNumber }}</strong>
                  <div class="text-caption text-medium-emphasis">{{ risk.customerLabel }}</div>
                </td>
                <td>{{ formatPlannedDate(risk.plannedFinishAt) }}</td>
                <td>{{ risk.reason }}</td>
                <td>
                  <v-chip size="small" :color="riskPriorityColor(risk.priority)" variant="tonal">
                    {{ riskPriorityLabel(risk.priority) }}
                  </v-chip>
                </td>
                <td class="text-right">
                  <v-btn
                    :to="{ name: 'dispatcher-production-detail', params: { id: risk.orderId } }"
                    size="small"
                    variant="text"
                  >
                    {{ risk.actionLabel }}
                  </v-btn>
                </td>
              </tr>
            </tbody>
          </v-table>
          <empty-state
            v-if="!isLoading && riskRows.length === 0"
            title="Критичных рисков нет"
            text="Заказы с просрочкой, дефицитом, отсутствием анализа или готовностью к отгрузке появятся здесь."
          />
        </v-card>
      </v-col>
    </v-row>

    <v-card class="dense-table mt-4">
      <v-card-title>Дефициты склада</v-card-title>
      <v-table density="compact">
        <thead>
          <tr>
            <th>Номенклатура</th>
            <th>Склад</th>
            <th class="text-right">Доступно</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in shortageRows" :key="row.id">
            <td>{{ row.item_sku }} · {{ row.item_name }}</td>
            <td>{{ row.warehouse_code }}</td>
            <td class="text-right">{{ formatQuantity(row.quantity_available) }}</td>
          </tr>
        </tbody>
      </v-table>
      <empty-state
        v-if="!isLoading && shortageRows.length === 0"
        title="Дефицитов нет"
        text="Отрицательные доступные остатки здесь появятся первыми."
      />
    </v-card>
  </section>
</template>

<style scoped>
.risk-card-title {
  align-items: flex-start;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: space-between;
}

.risk-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
</style>
