<script setup lang="ts">
import { computed, onMounted, ref } from "vue"
import { useRouter } from "vue-router"

import {
  deleteProductionOrder,
  getProductionOrderKpis,
  listProductionOrdersPage,
  type ProductionOrderKpis,
  type ProductionOrdersPageParams,
  type ProductionOrderSummary,
} from "@/api/production"
import DataTableShell from "@/components/DataTableShell.vue"
import PageHeader from "@/components/PageHeader.vue"
import {
  displayAvailabilityStatus,
  productionAvailabilityColor,
  productionAvailabilityLabel,
} from "./productionAvailability"
import StatusChip from "@/components/StatusChip.vue"
import { canDeleteInModule } from "@/router/access"
import { useAuthStore } from "@/stores/auth"
import { useToastStore } from "@/stores/toasts"
import { formatQuantity } from "@/utils/formatters"
import { productionDueClass, productionDueState } from "./productionDue"

const router = useRouter()
const auth = useAuthStore()
const toasts = useToastStore()
const orders = ref<ProductionOrderSummary[]>([])
const productionKpis = ref<ProductionOrderKpis>({
  in_work: 0,
  company_io_technology: 0,
  company_io_solar: 0,
  overdue: 0,
  ready: 0,
  shipped: 0,
  shipped_late: 0,
})
const isLoading = ref(false)
const errorMessage = ref("")
const search = ref("")
const statusFilter = ref<string[]>([])
const productionTypeFilter = ref("to_order")
const availabilityFilter = ref<string[] | null>([])
const tasksFilter = ref<string[] | null>([])
const page = ref(1)
const pageSize = ref(25)
const totalOrders = ref(0)
const ordering = ref("-created_at")
const pendingDeleteOrder = ref<ProductionOrderSummary | null>(null)
const isDeleteDialogOpen = ref(false)

const statusOptions = [
  { title: "Новый", value: "new" },
  { title: "В работе", value: "in_work" },
  { title: "Готово", value: "ready" },
  { title: "Частично отгружено", value: "partially_shipped" },
  { title: "Отгружено", value: "shipped" },
]
const availabilityOptions = [
  { title: "Не проверено", value: "not_checked" },
  { title: "Без строк", value: "no_lines" },
  { title: "Обеспечен", value: "available" },
  { title: "Дефицит", value: "shortage" },
  { title: "Выполнен", value: "completed" },
]
const taskOptions = [
  { title: "Нет", value: "none" },
  { title: "Созданы", value: "created" },
  { title: "В работе", value: "in_progress" },
  { title: "Готово", value: "done" },
  { title: "Смешано", value: "mixed" },
]
const productionTypeTabs = [
  { title: "Все", value: "all" },
  { title: "Под заказ", value: "to_order" },
  { title: "На склад", value: "to_stock" },
  { title: "Выполненные", value: "completed" },
]
const activeProductionStatuses = ["new", "in_work", "ready", "partially_shipped"]
const completedProductionStatuses = ["shipped"]
const noMatchingStatusFilter = "__no_matching_status__"
const pageSizeOptions = [25, 50, 100]
type SortField = "number" | "status" | "planned_finish_at"
const pageCount = computed(() => Math.max(1, Math.ceil(totalOrders.value / pageSize.value)))
const isInternalProductionView = computed(() => productionTypeFilter.value === "to_stock")
const allowedStatusFilter = computed(() =>
  productionTypeFilter.value === "completed" ? completedProductionStatuses : activeProductionStatuses,
)
const effectiveStatusFilter = computed(() => {
  const selectedStatuses = statusFilter.value.filter((status) => status && status !== "all")
  if (selectedStatuses.length === 0) return allowedStatusFilter.value

  const matchingStatuses = selectedStatuses.filter((status) => allowedStatusFilter.value.includes(status))
  return matchingStatuses.length > 0 ? matchingStatuses : [noMatchingStatusFilter]
})
const productionOrderListParams = computed<ProductionOrdersPageParams>(() => {
  if (productionTypeFilter.value === "to_order") return { productionType: "to_order", productionArea: "general" }
  if (productionTypeFilter.value === "to_stock") {
    return { productionType: "to_stock", productionArea: "general" }
  }
  return { productionArea: "general" }
})
const visibleRange = computed(() => {
  if (totalOrders.value === 0) return "0"
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, totalOrders.value)
  return `${start}-${end}`
})
const filteredOrders = computed(() =>
  orders.value.filter((order) => {
    const typeMatches = productionTypeMatches(order)
    const displayedAvailability = displayAvailabilityStatus(order)
    const availabilityMatches = multiFilterMatches(availabilityFilter.value, displayedAvailability)
    const tasksMatches = multiFilterMatches(tasksFilter.value, order.tasks_status)
    return typeMatches && availabilityMatches && tasksMatches
  }),
)
const productionOrderKpis = computed(() => [
  {
    label: "В работе",
    value: productionKpis.value.in_work,
    icon: "mdi-progress-clock",
    tone: "info",
  },
  {
    label: "ИО Технолоджи / ИО Солар",
    value: `${productionKpis.value.company_io_technology} / ${productionKpis.value.company_io_solar}`,
    icon: "mdi-domain",
    tone: "brand",
  },
  {
    label: "Просрочены",
    value: productionKpis.value.overdue,
    icon: "mdi-alert-circle-outline",
    tone: "danger",
  },
  {
    label: "Готовы",
    value: productionKpis.value.ready,
    icon: "mdi-check-circle-outline",
    tone: "success",
  },
  {
    label: "Отгружены",
    value: productionKpis.value.shipped,
    icon: "mdi-truck-check-outline",
    tone: "success",
  },
  {
    label: "Отгружены с нарушением сроков",
    value: productionKpis.value.shipped_late,
    icon: "mdi-timer-alert-outline",
    tone: "warning",
  },
])
const hasFilters = computed(() =>
  Boolean(
    search.value
      || statusFilter.value.length
      || availabilityFilter.value?.length
      || tasksFilter.value?.length
      || productionTypeFilter.value !== "to_order",
  ),
)
const canDeleteProductionOrders = computed(() => canDeleteInModule(auth.moduleAccess, "production"))

function availabilityLabel(value: string) {
  return productionAvailabilityLabel(value)
}

function availabilityColor(value: string) {
  return productionAvailabilityColor(value)
}

function multiFilterMatches(selectedValues: string[] | null, value: string) {
  return !selectedValues || selectedValues.length === 0 || selectedValues.includes(value)
}

function productionTypeMatches(order: ProductionOrderSummary) {
  if (order.production_area === "microelectronics") return false
  if (productionTypeFilter.value === "completed") return order.status === "shipped"
  if (order.status === "shipped") return false
  if (productionTypeFilter.value === "all") return true
  if (productionTypeFilter.value === "to_stock") {
    return order.production_type === "to_stock" && order.production_area !== "microelectronics"
  }
  return order.production_type === productionTypeFilter.value
}

function productionDueIcon(order: ProductionOrderSummary) {
  const state = productionDueState(order)
  if (state === "overdue") return "mdi-alert-circle"
  if (state === "due-today") return "mdi-clock-alert-outline"
  return ""
}

function toggleOrdering(field: SortField) {
  const currentField = ordering.value.replace(/^-/, "")
  ordering.value = currentField === field && !ordering.value.startsWith("-") ? `-${field}` : field
  reloadFromFirstPage()
}

function sortIcon(field: SortField) {
  if (ordering.value === field) return "mdi-arrow-up"
  if (ordering.value === `-${field}`) return "mdi-arrow-down"
  return "mdi-swap-vertical"
}

function sortHeaderClass(field: SortField) {
  return {
    "sortable-header--active": ordering.value.replace(/^-/, "") === field,
  }
}

function formatDate(value: string | null) {
  if (!value) return "-"
  return new Date(value).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  })
}

async function loadOrders() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const response = await listProductionOrdersPage({
      page: page.value,
      pageSize: pageSize.value,
      search: search.value,
      status: effectiveStatusFilter.value,
      ordering: ordering.value,
      ...productionOrderListParams.value,
    })
    orders.value = response.results
    totalOrders.value = response.count
  } catch {
    errorMessage.value = "Не удалось загрузить производственные заказы."
  } finally {
    isLoading.value = false
  }
}

async function loadProductionKpis() {
  try {
    productionKpis.value = await getProductionOrderKpis()
  } catch {
    toasts.error("Не удалось загрузить показатели производства.")
  }
}

function refreshProductionOrders() {
  loadOrders()
  loadProductionKpis()
}

function reloadFromFirstPage() {
  page.value = 1
  loadOrders()
}

function setPage(value: number) {
  page.value = value
  loadOrders()
}

function setPageSize(value: number) {
  pageSize.value = value
  reloadFromFirstPage()
}

function resetFilters() {
  search.value = ""
  statusFilter.value = []
  availabilityFilter.value = []
  tasksFilter.value = []
  productionTypeFilter.value = "to_order"
  reloadFromFirstPage()
}

function requestDeleteOrder(order: ProductionOrderSummary) {
  if (!canDeleteProductionOrders.value) return
  pendingDeleteOrder.value = order
  isDeleteDialogOpen.value = true
}

async function confirmDeleteOrder() {
  if (!canDeleteProductionOrders.value) return
  if (!pendingDeleteOrder.value) return
  try {
    await deleteProductionOrder(pendingDeleteOrder.value.id)
    await loadOrders()
    await loadProductionKpis()
    toasts.success(`Заказ ${pendingDeleteOrder.value.number} удален.`)
    isDeleteDialogOpen.value = false
    pendingDeleteOrder.value = null
  } catch {
    const message = "Не удалось удалить заказ. Проверьте связанные строки или задания."
    errorMessage.value = message
    toasts.error(message)
  }
}

function openOrder(order: ProductionOrderSummary) {
  router.push(`/dispatcher/production/${order.id}`)
}

onMounted(refreshProductionOrders)
</script>

<template>
  <section class="page-wrap">
    <page-header
      title="Производство"
    >
      <template #actions>
        <v-btn variant="tonal" prepend-icon="mdi-refresh" :loading="isLoading" @click="refreshProductionOrders">
          Обновить
        </v-btn>
        <v-btn color="primary" prepend-icon="mdi-plus" @click="router.push('/dispatcher/production/new')">
          Новый заказ
        </v-btn>
      </template>
    </page-header>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
      {{ errorMessage }}
    </v-alert>

    <div class="kpi-strip">
      <v-card
        v-for="kpi in productionOrderKpis"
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

    <data-table-shell
      title="Заказы"
      :count-text="`${visibleRange} из ${totalOrders}`"
      :loading="isLoading && orders.length === 0"
      :empty="filteredOrders.length === 0"
      empty-title="Заказов пока нет"
      empty-text="Создайте первый заказ или сбросьте фильтры, если список пуст из-за отбора."
      empty-action-label="Новый заказ"
      empty-action-icon="mdi-plus"
      @empty-action="router.push('/dispatcher/production/new')"
    >
      <template #filters>
        <div class="production-filters">
          <v-text-field v-model="search" density="compact" hide-details label="Поиск" prepend-inner-icon="mdi-magnify" @update:model-value="reloadFromFirstPage" />
          <v-select v-model="statusFilter" :items="statusOptions" :multiple="true" chips clearable density="compact" hide-details label="Статус" @update:model-value="reloadFromFirstPage" />
          <v-select v-model="availabilityFilter" :items="availabilityOptions" :multiple="true" chips clearable density="compact" hide-details label="Обеспеченность" />
          <v-select v-model="tasksFilter" :items="taskOptions" :multiple="true" chips clearable density="compact" hide-details label="Задания" />
          <v-btn :disabled="!hasFilters" prepend-icon="mdi-filter-remove-outline" variant="tonal" @click="resetFilters">
            Сбросить
          </v-btn>
        </div>
      </template>
      <template #tabs>
        <v-tabs v-model="productionTypeFilter" density="comfortable" class="production-type-tabs" @update:model-value="reloadFromFirstPage">
          <v-tab v-for="tab in productionTypeTabs" :key="tab.value" :value="tab.value">
            {{ tab.title }}
          </v-tab>
        </v-tabs>
      </template>

      <v-table density="compact" class="production-table">
        <thead>
          <tr>
            <th>
              <button class="sortable-header" :class="sortHeaderClass('number')" type="button" @click="toggleOrdering('number')">
                <span>ЗК/ЗП</span>
                <v-icon :icon="sortIcon('number')" size="16" />
              </button>
            </th>
            <th v-if="isInternalProductionView" class="nomenclature-col">Номенклатура</th>
            <th v-if="!isInternalProductionView">Клиент</th>
            <th>Компания</th>
            <th>Доставка</th>
            <th>
              <button class="sortable-header" :class="sortHeaderClass('status')" type="button" @click="toggleOrdering('status')">
                <span>Статус</span>
                <v-icon :icon="sortIcon('status')" size="16" />
              </button>
            </th>
            <th v-if="!isInternalProductionView" class="text-right small-col">Мест</th>
            <th class="text-right qty-col">План</th>
            <th class="text-right qty-col">Выпуск</th>
            <th class="text-right qty-col">Отгружено</th>
            <th>Обеспеченность</th>
            <th>
              <button class="sortable-header" :class="sortHeaderClass('planned_finish_at')" type="button" @click="toggleOrdering('planned_finish_at')">
                <span>План финиш</span>
                <v-icon :icon="sortIcon('planned_finish_at')" size="16" />
              </button>
            </th>
            <th>Факт отгрузки</th>
            <th class="table-actions text-right actions-col" aria-label="Действия"></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="order in filteredOrders"
            :key="order.id"
            class="clickable-row"
            @click="openOrder(order)"
          >
            <td>
              <div class="production-order-code">
                <strong>ЗП {{ order.number }}</strong>
                <span>ЗК {{ order.customer_order_number || "-" }}</span>
              </div>
            </td>
            <td v-if="isInternalProductionView">{{ order.primary_item_name || '-' }}</td>
            <td v-if="!isInternalProductionView">{{ order.customer_name || "-" }}</td>
            <td>{{ order.company || "-" }}</td>
            <td>{{ order.delivery || "-" }}</td>
            <td><status-chip :value="order.status" /></td>
            <td v-if="!isInternalProductionView" class="text-right">{{ order.places_count ?? "-" }}</td>
            <td class="text-right">{{ formatQuantity(order.planned_quantity_total) }}</td>
            <td class="text-right">{{ formatQuantity(order.produced_quantity_total) }}</td>
            <td class="text-right">{{ formatQuantity(order.shipped_quantity_total) }}</td>
            <td>
              <v-chip :color="availabilityColor(displayAvailabilityStatus(order))" size="small" variant="tonal">
                {{ availabilityLabel(displayAvailabilityStatus(order)) }}
              </v-chip>
            </td>
            <td class="production-date-cell" :class="productionDueClass(order)">
              <span class="production-date-badge">
                <v-icon v-if="productionDueIcon(order)" :icon="productionDueIcon(order)" size="15" />
                {{ formatDate(order.planned_finish_at) }}
              </span>
            </td>
            <td>{{ formatDate(order.actual_shipped_at) }}</td>
            <td class="table-actions text-right" @click.stop>
              <v-menu location="bottom end">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    class="action-menu-button"
                    icon="mdi-dots-horizontal"
                    size="small"
                    variant="text"
                    aria-label="Действия заказа"
                  />
                </template>
                <v-list density="compact">
                  <v-list-item prepend-icon="mdi-open-in-new" title="Открыть карточку" @click="openOrder(order)" />
                  <v-list-item
                    v-if="canDeleteProductionOrders"
                    base-color="error"
                    prepend-icon="mdi-delete-outline"
                    title="Удалить"
                    @click="requestDeleteOrder(order)"
                  />
                </v-list>
              </v-menu>
            </td>
          </tr>
        </tbody>
      </v-table>
      <template #pagination>
        <v-card-actions class="list-pagination">
          <v-select :model-value="pageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setPageSize(Number($event))" />
          <v-spacer />
          <v-pagination :model-value="page" :length="pageCount" :total-visible="5" density="compact" @update:model-value="setPage" />
        </v-card-actions>
      </template>
    </data-table-shell>

    <v-dialog v-model="isDeleteDialogOpen" max-width="460">
      <v-card>
        <v-card-title>Удалить заказ?</v-card-title>
        <v-card-text v-if="pendingDeleteOrder">
          Заказ {{ pendingDeleteOrder.number }} будет удален, если у него нет связанных строк или заданий.
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="isDeleteDialogOpen = false">Отмена</v-btn>
          <v-btn color="error" @click="confirmDeleteOrder">Удалить</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(6, minmax(120px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.production-filters {
  display: grid;
  grid-template-columns: minmax(180px, 240px) repeat(3, minmax(140px, 180px)) auto;
  gap: 10px;
}

.sortable-header {
  align-items: center;
  color: inherit;
  display: inline-flex;
  font: inherit;
  font-weight: 700;
  gap: 4px;
  min-height: 28px;
}

.sortable-header:hover,
.sortable-header--active {
  color: var(--erp-link);
}

.production-type-tabs {
  border-top: 1px solid var(--erp-border-subtle);
  padding: 0 16px;
}

.list-count {
  color: var(--erp-text-muted);
  font-size: 13px;
  font-weight: 500;
  padding: 0 16px 10px;
}

.list-pagination {
  border-top: 1px solid var(--erp-border);
}

.production-table {
  table-layout: fixed;
}

.small-col {
  width: 72px;
}

.qty-col {
  width: 96px;
}

.production-order-code {
  display: grid;
  gap: 2px;
  line-height: 1.25;
}

.production-order-code strong {
  color: var(--erp-foreground);
  font-size: 13px;
  font-weight: 700;
}

.production-order-code span {
  color: var(--erp-muted);
  font-size: 12px;
}

.actions-col {
  width: 48px;
}

.clickable-row {
  cursor: pointer;
}

.readiness-cell {
  align-items: center;
  display: inline-flex;
  gap: 7px;
  white-space: nowrap;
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

.production-date-cell {
  white-space: nowrap;
}

.production-date-badge {
  align-items: center;
  border-radius: 6px;
  display: inline-flex;
  gap: 5px;
  min-height: 28px;
  padding: 3px 8px;
}

.production-order--due-today .production-date-badge {
  background: var(--erp-warning-soft);
  color: var(--erp-warning-text);
}

.production-order--overdue .production-date-badge {
  background: var(--erp-danger-subtle);
  color: var(--erp-danger-text);
  font-weight: 700;
}

.clickable-row:hover .production-order--due-today .production-date-badge {
  background: var(--erp-warning-hover);
}

.clickable-row:hover .production-order--overdue .production-date-badge {
  background: var(--erp-danger-hover);
}

@media (max-width: 1180px) {
  .production-filters,
  .kpi-strip {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 760px) {
  .production-filters,
  .kpi-strip {
    grid-template-columns: 1fr;
  }
}
</style>
