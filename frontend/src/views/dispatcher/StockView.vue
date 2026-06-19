<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue"

import type { ItemType } from "@/api/catalog"
import {
  createBalanceAdjustment,
  createBalanceReceipt,
  createStockReceipt,
  listGroupedStockBalancesPage,
  listInventoryMovementsPage,
  listItemMovements,
  listStockReservationsPage,
  type GroupedStockBalance,
  type InventoryMovement,
  type StockReservation,
} from "@/api/inventory"
import { listWarehouses, type Warehouse } from "@/api/warehouses"
import DetailDrawer from "@/components/DetailDrawer.vue"
import EmptyState from "@/components/EmptyState.vue"
import InventoryMovementHistoryList from "@/components/InventoryMovementHistoryList.vue"
import { selectInputText } from "@/utils/formInputs"
import { formatMoney, formatQuantity } from "@/utils/formatters"
import { movementTypeLabel } from "@/utils/inventoryHistory"
import {
  buildSelectedWarehouseOptions,
  displayWarehouseRows,
  initialSelectedWarehouseId,
  isProblemStockBalance,
  sortStockRiskRows,
  stockRiskLabel,
  stockRiskStatus,
  type DisplayWarehouseRow,
} from "./stockViewState"

type StockTab = "problems" | "balances" | "reservations" | "movements"
type StockDrawerTab = "info" | "manage" | "history"

const balances = ref<GroupedStockBalance[]>([])
const movements = ref<InventoryMovement[]>([])
const reservations = ref<StockReservation[]>([])
const warehouses = ref<Warehouse[]>([])
const tab = ref<StockTab>("problems")
const isLoading = ref(false)
const search = ref("")
const warehouseFilter = ref<number | null>(null)
const itemTypeFilter = ref<ItemType | "all">("all")
const ordering = ref("item__sku")
const showNonzeroOnly = ref(false)
const showBelowMinimumOnly = ref(false)
const page = ref(1)
const pageSize = ref(25)
const totalBalances = ref(0)
const movementPage = ref(1)
const movementPageSize = ref(50)
const totalMovements = ref(0)
const reservationPage = ref(1)
const reservationPageSize = ref(50)
const totalReservations = ref(0)
const selectedItem = ref<GroupedStockBalance | null>(null)
const stockDialog = ref(false)
const selectedMovements = ref<InventoryMovement[]>([])
const isSelectedMovementsLoading = ref(false)
const stockDrawerTab = ref<StockDrawerTab>("info")
const selectedActionTab = ref("receipt")
const selectedWarehouseId = ref<number | null>(null)
const historyWarehouseFilter = ref<number | null>(null)
const receiptQuantity = ref("")
const receiptComment = ref("")
const adjustActualQuantity = ref("")
const adjustComment = ref("")
const actionLoading = ref(false)
const actionError = ref("")
const actionSuccess = ref("")
const isProblemTab = computed(() => tab.value === "problems")

const warehouseOptions = computed(() => [
  { title: "Все склады", value: null },
  ...warehouses.value.map((warehouse) => ({
    title: `${warehouse.code} - ${warehouse.name}`,
    value: warehouse.id,
  })),
])
const itemTypeOptions = [
  { title: "Все типы", value: "all" },
  { title: "Материалы", value: "material" },
  { title: "Полуфабрикаты", value: "semi_finished" },
  { title: "Продукты", value: "product" },
]
const sortOptions = [
  { title: "SKU по возрастанию", value: "item__sku" },
  { title: "SKU по убыванию", value: "-item__sku" },
  { title: "Название по возрастанию", value: "item__name" },
  { title: "Название по убыванию", value: "-item__name" },
  { title: "На руках по убыванию", value: "-quantity_on_hand" },
  { title: "Резерв по убыванию", value: "-quantity_reserved" },
]
const pageSizeOptions = [25, 50, 100]
const pageCount = computed(() => Math.max(1, Math.ceil(totalBalances.value / pageSize.value)))
const movementPageCount = computed(() => Math.max(1, Math.ceil(totalMovements.value / movementPageSize.value)))
const reservationPageCount = computed(() => Math.max(1, Math.ceil(totalReservations.value / reservationPageSize.value)))
const problemCount = computed(() => {
  if (isProblemTab.value) return totalBalances.value
  return balances.value.filter(isProblemStockBalance).length
})
const criticalCount = computed(() => balances.value.filter((row) => stockRiskStatus(row) === "critical").length)
const belowMinimumCount = computed(() => balances.value.filter((row) => stockRiskStatus(row) === "below_minimum").length)
const reservedItemCount = computed(() => balances.value.filter((row) => Number(row.quantity_reserved) > 0).length)
const latestStockMovements = computed(() => movements.value.slice(0, 5))
const visibleRange = computed(() => {
  if (totalBalances.value === 0) return "0"
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, totalBalances.value)
  return `${start}-${end}`
})
const movementVisibleRange = computed(() => {
  if (totalMovements.value === 0) return "0"
  const start = (movementPage.value - 1) * movementPageSize.value + 1
  const end = Math.min(movementPage.value * movementPageSize.value, totalMovements.value)
  return `${start}-${end}`
})
const reservationVisibleRange = computed(() => {
  if (totalReservations.value === 0) return "0"
  const start = (reservationPage.value - 1) * reservationPageSize.value + 1
  const end = Math.min(reservationPage.value * reservationPageSize.value, totalReservations.value)
  return `${start}-${end}`
})
const actionWarehouses = computed(() => {
  if (!warehouseFilter.value) return warehouses.value
  return warehouses.value.filter((warehouse) => warehouse.id === warehouseFilter.value)
})
const selectedWarehouseRows = computed<DisplayWarehouseRow[]>(() => {
  if (!selectedItem.value) return []
  return displayWarehouseRows(selectedItem.value, actionWarehouses.value)
})
const selectedWarehouse = computed<DisplayWarehouseRow | null>(() => {
  if (!selectedWarehouseId.value) return null
  return selectedWarehouseRows.value.find((row) => row.warehouse === selectedWarehouseId.value) ?? null
})
const selectedWarehouseOptions = computed(() => {
  if (!selectedItem.value) return []
  return buildSelectedWarehouseOptions(selectedItem.value, actionWarehouses.value)
})
const historyWarehouseOptions = computed(() => [
  { title: "Все склады", value: null },
  ...selectedWarehouseRows.value.map((row) => ({
    title: `${row.warehouse_code} - ${row.warehouse_name}`,
    value: row.warehouse,
  })),
])

function itemTypeLabel(value: ItemType) {
  if (value === "product") return "Продукт"
  if (value === "semi_finished") return "Полуфабрикат"
  return "Материал"
}

function warehouseSummary(row: GroupedStockBalance) {
  return displayWarehouseRows(row, actionWarehouses.value)
    .slice(0, 3)
    .map((warehouse) => `${warehouse.warehouse_code}: ${formatQuantity(warehouse.quantity_on_hand)}`)
    .join("; ")
}

function latestMovementForItem(row: GroupedStockBalance) {
  return movements.value.find((movement) => movement.item === row.item) ?? null
}

function movementDocumentLabel(row: InventoryMovement) {
  return row.production_order_number || row.purchase_request_number || "-"
}

function formatMovementDate(value: string) {
  return new Date(value).toLocaleString()
}

function movementSummary(row: InventoryMovement | null) {
  if (!row) return "-"
  return `${movementTypeLabel(row.movement_type)} ${formatQuantity(row.quantity)}; ${movementDocumentLabel(row)}`
}

function reservationSummaryForItem(row: GroupedStockBalance) {
  const itemReservations = reservations.value.filter((reservation) => reservation.item_name === row.item_name)
  if (itemReservations.length === 0) return "-"
  const quantity = itemReservations.reduce((total, reservation) => total + Number(reservation.quantity || 0), 0)
  return `${itemReservations.length} рез.; ${formatQuantity(String(quantity))}`
}

function syncActualQuantity() {
  adjustActualQuantity.value = selectedWarehouse.value?.quantity_on_hand ?? ""
}

async function loadBalances() {
  const response = await listGroupedStockBalancesPage({
    page: page.value,
    pageSize: pageSize.value,
    search: search.value,
    warehouse: warehouseFilter.value,
    itemType: itemTypeFilter.value,
    ordering: ordering.value,
    nonzero: showNonzeroOnly.value,
    belowMinimum: isProblemTab.value || showBelowMinimumOnly.value,
  })
  balances.value = isProblemTab.value ? [...response.results].sort(sortStockRiskRows) : response.results
  totalBalances.value = response.count
  if (page.value > 1 && balances.value.length === 0) {
    page.value -= 1
    await loadBalances()
  }
}

async function loadMovements() {
  const response = await listInventoryMovementsPage({
    page: movementPage.value,
    pageSize: movementPageSize.value,
  })
  movements.value = response.results
  totalMovements.value = response.count
  if (movementPage.value > 1 && movements.value.length === 0) {
    movementPage.value -= 1
    await loadMovements()
  }
}

async function loadReservations() {
  const response = await listStockReservationsPage({
    page: reservationPage.value,
    pageSize: reservationPageSize.value,
  })
  reservations.value = response.results
  totalReservations.value = response.count
  if (reservationPage.value > 1 && reservations.value.length === 0) {
    reservationPage.value -= 1
    await loadReservations()
  }
}

async function loadData() {
  isLoading.value = true
  try {
    warehouses.value = await listWarehouses()
    await loadBalances()
    await Promise.all([
      loadMovements().catch(() => undefined),
      loadReservations().catch(() => undefined),
    ])
  } finally {
    isLoading.value = false
  }
}

function reloadBalancesFromFirstPage() {
  page.value = 1
  loadBalances()
}

function setPage(value: number) {
  page.value = value
  loadBalances()
}

function setPageSize(value: number) {
  pageSize.value = value
  reloadBalancesFromFirstPage()
}

function setMovementPage(value: number) {
  movementPage.value = value
  loadMovements()
}

function setMovementPageSize(value: number) {
  movementPageSize.value = value
  movementPage.value = 1
  loadMovements()
}

function setReservationPage(value: number) {
  reservationPage.value = value
  loadReservations()
}

function setReservationPageSize(value: number) {
  reservationPageSize.value = value
  reservationPage.value = 1
  loadReservations()
}

function setShowNonzeroOnly(value: boolean) {
  showNonzeroOnly.value = value
  reloadBalancesFromFirstPage()
}

function setShowBelowMinimumOnly(value: boolean) {
  showBelowMinimumOnly.value = value
  reloadBalancesFromFirstPage()
}

async function loadSelectedMovements() {
  if (!selectedItem.value) return
  isSelectedMovementsLoading.value = true
  try {
    selectedMovements.value = await listItemMovements(selectedItem.value.item, {
      warehouse: historyWarehouseFilter.value,
      pageSize: 30,
    })
  } finally {
    isSelectedMovementsLoading.value = false
  }
}

function closeStockDrawer() {
  stockDialog.value = false
}

async function openStockActions(row: GroupedStockBalance) {
  selectedItem.value = row
  stockDrawerTab.value = "info"
  selectedActionTab.value = "receipt"
  selectedWarehouseId.value = initialSelectedWarehouseId(row, actionWarehouses.value)
  historyWarehouseFilter.value = null
  receiptQuantity.value = ""
  receiptComment.value = ""
  adjustComment.value = ""
  actionError.value = ""
  actionSuccess.value = ""
  syncActualQuantity()
  stockDialog.value = true
  await loadSelectedMovements()
}

async function refreshAfterAction() {
  await loadBalances()
  if (selectedItem.value) {
    const fresh = balances.value.find((row) => row.item === selectedItem.value?.item)
    if (fresh) selectedItem.value = fresh
  }
  await loadSelectedMovements()
}

async function submitReceipt() {
  if (!selectedItem.value || !selectedWarehouse.value || !receiptQuantity.value) return
  actionLoading.value = true
  actionError.value = ""
  actionSuccess.value = ""
  try {
    if (selectedWarehouse.value.balanceId) {
      await createBalanceReceipt(selectedWarehouse.value.balanceId, {
        quantity: receiptQuantity.value,
        comment: receiptComment.value,
      })
    } else {
      await createStockReceipt({
        warehouse: selectedWarehouse.value.warehouse,
        item: selectedItem.value.item,
        quantity: receiptQuantity.value,
        comment: receiptComment.value,
      })
    }
    receiptQuantity.value = ""
    receiptComment.value = ""
    await refreshAfterAction()
    actionSuccess.value = "Поступление проведено"
  } catch (error: any) {
    actionError.value = error?.response?.data?.detail || "Не удалось провести поступление"
  } finally {
    actionLoading.value = false
  }
}

async function submitAdjustment() {
  if (
    !selectedWarehouse.value?.balanceId
    || !adjustActualQuantity.value
    || !adjustComment.value.trim()
  ) return
  actionLoading.value = true
  actionError.value = ""
  actionSuccess.value = ""
  try {
    await createBalanceAdjustment(selectedWarehouse.value.balanceId, {
      actual_quantity: adjustActualQuantity.value,
      comment: adjustComment.value,
    })
    await refreshAfterAction()
    actionSuccess.value = "Корректировка проведена"
  } catch (error: any) {
    actionError.value = error?.response?.data?.detail || "Не удалось провести корректировку"
  } finally {
    actionLoading.value = false
  }
}

watch(selectedWarehouseId, syncActualQuantity)
watch(historyWarehouseFilter, loadSelectedMovements)
watch(tab, (value, previous) => {
  if ((value === "problems" || value === "balances") && value !== previous) {
    void reloadBalancesFromFirstPage()
  }
})
watch(stockDrawerTab, (value) => {
  if (value === "history") void loadSelectedMovements()
})

onMounted(loadData)
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Склад</h1>
      </div>
      <v-btn color="primary" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadData">Обновить</v-btn>
    </div>

    <v-card class="dense-table">
      <v-tabs v-model="tab" density="compact">
        <v-tab value="problems">Проблемные</v-tab>
        <v-tab value="balances">Все позиции</v-tab>
        <v-tab value="reservations">Резервы</v-tab>
        <v-tab value="movements">Движения</v-tab>
      </v-tabs>
      <v-window v-model="tab">
        <v-window-item value="problems">
          <div class="stock-summary-row">
            <div>
              <span>Проблемные</span>
              <strong>{{ problemCount }}</strong>
            </div>
            <div>
              <span>Критично</span>
              <strong>{{ criticalCount }}</strong>
            </div>
            <div>
              <span>Ниже минимума</span>
              <strong>{{ belowMinimumCount }}</strong>
            </div>
            <div>
              <span>Есть резерв</span>
              <strong>{{ reservedItemCount }}</strong>
            </div>
          </div>
          <v-card-text class="stock-filters">
            <v-text-field v-model="search" density="compact" hide-details label="Поиск" prepend-inner-icon="mdi-magnify" @update:model-value="reloadBalancesFromFirstPage" />
            <v-select v-model="warehouseFilter" :items="warehouseOptions" density="compact" hide-details label="Склад" @update:model-value="reloadBalancesFromFirstPage" />
            <v-select v-model="itemTypeFilter" :items="itemTypeOptions" density="compact" hide-details label="Тип" @update:model-value="reloadBalancesFromFirstPage" />
            <v-checkbox :model-value="showNonzeroOnly" density="compact" hide-details label="Только ненулевые" @update:model-value="setShowNonzeroOnly(Boolean($event))" />
          </v-card-text>
          <div class="list-count">{{ visibleRange }} из {{ totalBalances }}</div>
          <v-table density="compact">
            <thead>
              <tr>
                <th>Статус</th>
                <th>SKU</th>
                <th>Номенклатура</th>
                <th>Склады</th>
                <th class="text-right">Резерв</th>
                <th class="text-right">Доступно</th>
                <th class="text-right">Минимум</th>
                <th>Последнее движение</th>
                <th>Резервы</th>
                <th class="table-actions text-right" aria-label="Действия"></th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in balances"
                :key="row.item"
                class="clickable-row"
                :class="`stock-risk-row--${stockRiskStatus(row)}`"
                @click="openStockActions(row)"
              >
                <td>
                  <v-chip
                    :color="stockRiskStatus(row) === 'critical' ? 'error' : 'warning'"
                    size="x-small"
                    variant="tonal"
                  >
                    {{ stockRiskLabel(row) }}
                  </v-chip>
                </td>
                <td>{{ row.item_sku }}</td>
                <td>{{ row.item_name }}</td>
                <td>{{ warehouseSummary(row) }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_reserved) }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_available) }}</td>
                <td class="text-right">{{ formatQuantity(row.minimum_stock_quantity) }}</td>
                <td>{{ movementSummary(latestMovementForItem(row)) }}</td>
                <td>{{ reservationSummaryForItem(row) }}</td>
                <td class="table-actions text-right" @click.stop>
                  <v-btn size="small" variant="text" icon="mdi-open-in-new" @click="openStockActions(row)" />
                </td>
              </tr>
            </tbody>
          </v-table>
          <v-card-actions class="list-pagination">
            <v-select :model-value="pageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setPageSize(Number($event))" />
            <v-spacer />
            <v-pagination :model-value="page" :length="pageCount" :total-visible="5" density="compact" @update:model-value="setPage" />
          </v-card-actions>
          <empty-state v-if="balances.length === 0" title="Проблемных остатков пока нет" />
        </v-window-item>
        <v-window-item value="balances">
          <v-card-text class="stock-filters">
            <v-text-field v-model="search" density="compact" hide-details label="Поиск" prepend-inner-icon="mdi-magnify" @update:model-value="reloadBalancesFromFirstPage" />
            <v-select v-model="warehouseFilter" :items="warehouseOptions" density="compact" hide-details label="Склад" @update:model-value="reloadBalancesFromFirstPage" />
            <v-select v-model="itemTypeFilter" :items="itemTypeOptions" density="compact" hide-details label="Тип" @update:model-value="reloadBalancesFromFirstPage" />
            <v-select v-model="ordering" :items="sortOptions" density="compact" hide-details label="Сортировка" @update:model-value="reloadBalancesFromFirstPage" />
            <v-checkbox :model-value="showNonzeroOnly" density="compact" hide-details label="Только ненулевые" @update:model-value="setShowNonzeroOnly(Boolean($event))" />
            <v-checkbox :model-value="showBelowMinimumOnly" density="compact" hide-details label="Ниже минимума" @update:model-value="setShowBelowMinimumOnly(Boolean($event))" />
          </v-card-text>
          <div class="list-count">{{ visibleRange }} из {{ totalBalances }}</div>
          <v-table density="compact">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Номенклатура</th>
                <th>Тип</th>
                <th>Склады</th>
                <th class="text-right">На руках</th>
                <th class="text-right">Резерв</th>
                <th class="text-right">Доступно</th>
                <th class="text-right">Минимум</th>
                <th class="text-right">Цена</th>
                <th class="text-right">Стоимость</th>
                <th class="table-actions text-right" aria-label="Действия"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in balances" :key="row.item" class="clickable-row" @click="openStockActions(row)">
                <td>{{ row.item_sku }}</td>
                <td>{{ row.item_name }}</td>
                <td>{{ itemTypeLabel(row.item_type) }}</td>
                <td>{{ warehouseSummary(row) }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_on_hand) }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_reserved) }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_available) }}</td>
                <td class="text-right">{{ formatQuantity(row.minimum_stock_quantity) }}</td>
                <td class="text-right">{{ formatMoney(row.unit_price) }}</td>
                <td class="text-right">{{ formatMoney(row.inventory_value) }}</td>
                <td class="table-actions text-right" @click.stop>
                  <v-btn size="small" variant="text" icon="mdi-pencil" @click="openStockActions(row)" />
                </td>
              </tr>
            </tbody>
          </v-table>
          <v-card-actions class="list-pagination">
            <v-select :model-value="pageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setPageSize(Number($event))" />
            <v-spacer />
            <v-pagination :model-value="page" :length="pageCount" :total-visible="5" density="compact" @update:model-value="setPage" />
          </v-card-actions>
          <empty-state v-if="balances.length === 0" title="Остатков пока нет" />
        </v-window-item>
        <v-window-item value="reservations">
          <div class="list-count">{{ reservationVisibleRange }} из {{ totalReservations }}</div>
          <v-table density="compact">
            <thead><tr><th>Дата</th><th>Заявка</th><th>Номенклатура</th><th>Склад</th><th class="text-right">Кол-во</th></tr></thead>
            <tbody>
              <tr v-for="row in reservations" :key="row.id">
                <td>{{ formatMovementDate(row.created_at) }}</td><td>{{ row.production_order_number || "-" }}</td><td>{{ row.item_name }}</td><td>{{ row.warehouse_code }}</td><td class="text-right">{{ formatQuantity(row.quantity) }}</td>
              </tr>
            </tbody>
          </v-table>
          <v-card-actions class="list-pagination">
            <v-select :model-value="reservationPageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setReservationPageSize(Number($event))" />
            <v-spacer />
            <v-pagination :model-value="reservationPage" :length="reservationPageCount" :total-visible="5" density="compact" @update:model-value="setReservationPage" />
          </v-card-actions>
          <empty-state v-if="reservations.length === 0" title="Резервов пока нет" />
        </v-window-item>
        <v-window-item value="movements">
          <div class="stock-recent-movements">
            <span>Последние движения</span>
            <strong v-for="row in latestStockMovements" :key="row.id">
              {{ formatMovementDate(row.created_at) }} - {{ movementTypeLabel(row.movement_type) }} {{ formatQuantity(row.quantity) }}; {{ row.item_name }}
            </strong>
          </div>
          <div class="list-count">{{ movementVisibleRange }} из {{ totalMovements }}</div>
          <v-table density="compact">
            <thead><tr><th>Дата</th><th>Тип</th><th>Заявка</th><th>Номенклатура</th><th>Склад</th><th class="text-right">Кол-во</th></tr></thead>
            <tbody>
              <tr v-for="row in movements" :key="row.id">
                <td>{{ formatMovementDate(row.created_at) }}</td><td>{{ movementTypeLabel(row.movement_type) }}</td><td>{{ movementDocumentLabel(row) }}</td><td>{{ row.item_name }}</td><td>{{ row.warehouse_code }}</td><td class="text-right">{{ formatQuantity(row.quantity) }}</td>
              </tr>
            </tbody>
          </v-table>
          <v-card-actions class="list-pagination">
            <v-select :model-value="movementPageSize" :items="pageSizeOptions" density="compact" hide-details label="Строк" max-width="110" @update:model-value="setMovementPageSize(Number($event))" />
            <v-spacer />
            <v-pagination :model-value="movementPage" :length="movementPageCount" :total-visible="5" density="compact" @update:model-value="setMovementPage" />
          </v-card-actions>
          <empty-state v-if="movements.length === 0" title="Движений пока нет" />
        </v-window-item>
      </v-window>
    </v-card>

    <DetailDrawer
      v-if="selectedItem"
      v-model="stockDialog"
      eyebrow="Складская позиция"
      :title="selectedItem.item_name"
      :subtitle="selectedItem.item_sku"
      width="860"
      @close="closeStockDrawer"
    >
      <template #meta>
        <span>Всего: {{ formatQuantity(selectedItem.quantity_on_hand) }}</span>
        <span>Резерв: {{ formatQuantity(selectedItem.quantity_reserved) }}</span>
        <span>Доступно: {{ formatQuantity(selectedItem.quantity_available) }}</span>
      </template>
      <template #tabs>
        <v-tabs v-model="stockDrawerTab" density="comfortable">
          <v-tab value="info">Информация</v-tab>
          <v-tab value="manage">Управление</v-tab>
          <v-tab value="history">История</v-tab>
        </v-tabs>
      </template>

      <v-window v-model="stockDrawerTab">
        <v-window-item value="info">
          <div class="drawer-info-grid">
            <div>
              <span>Статус</span>
              <strong>{{ stockRiskLabel(selectedItem) }}</strong>
            </div>
            <div>
              <span>Тип</span>
              <strong>{{ itemTypeLabel(selectedItem.item_type) }}</strong>
            </div>
            <div>
              <span>На руках</span>
              <strong>{{ formatQuantity(selectedItem.quantity_on_hand) }}</strong>
            </div>
            <div>
              <span>Резерв</span>
              <strong>{{ formatQuantity(selectedItem.quantity_reserved) }}</strong>
            </div>
            <div>
              <span>Доступно</span>
              <strong>{{ formatQuantity(selectedItem.quantity_available) }}</strong>
            </div>
            <div>
              <span>Минимум</span>
              <strong>{{ formatQuantity(selectedItem.minimum_stock_quantity) }}</strong>
            </div>
            <div>
              <span>Цена</span>
              <strong>{{ formatMoney(selectedItem.unit_price) }}</strong>
            </div>
            <div>
              <span>Стоимость</span>
              <strong>{{ formatMoney(selectedItem.inventory_value) }}</strong>
            </div>
          </div>

          <v-table density="compact" class="mb-4">
            <thead>
              <tr>
                <th>Склад</th>
                <th class="text-right">На руках</th>
                <th class="text-right">Резерв</th>
                <th class="text-right">Доступно</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in selectedWarehouseRows" :key="row.warehouse">
                <td>{{ row.warehouse_code }} - {{ row.warehouse_name }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_on_hand) }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_reserved) }}</td>
                <td class="text-right">{{ formatQuantity(row.quantity_available) }}</td>
              </tr>
            </tbody>
          </v-table>
        </v-window-item>

        <v-window-item value="manage">
          <v-tabs v-model="selectedActionTab" density="compact">
            <v-tab value="receipt">Поступление</v-tab>
            <v-tab value="adjust">Корректировка</v-tab>
          </v-tabs>
          <v-window v-model="selectedActionTab">
            <v-window-item value="receipt">
              <div class="action-form">
                <v-select v-model="selectedWarehouseId" :items="selectedWarehouseOptions" density="compact" label="Склад" />
                <v-text-field v-model="receiptQuantity" density="compact" label="Количество к добавлению" type="number" @focus="selectInputText" />
                <v-text-field v-model="receiptComment" density="compact" label="Комментарий" />
                <v-btn color="primary" :loading="actionLoading" @click="submitReceipt">Провести</v-btn>
              </div>
            </v-window-item>
            <v-window-item value="adjust">
              <div class="action-form">
                <v-select v-model="selectedWarehouseId" :items="selectedWarehouseOptions" density="compact" label="Склад" />
                <v-text-field v-model="adjustActualQuantity" density="compact" label="Фактический остаток" type="number" @focus="selectInputText" />
                <v-text-field v-model="adjustComment" density="compact" label="Причина" />
                <v-btn color="primary" :disabled="!selectedWarehouse?.balanceId" :loading="actionLoading" @click="submitAdjustment">Провести</v-btn>
              </div>
            </v-window-item>
          </v-window>
          <v-alert v-if="actionError" type="error" variant="tonal" density="compact" class="mt-3">{{ actionError }}</v-alert>
          <v-alert v-if="actionSuccess" type="success" variant="tonal" density="compact" class="mt-3">{{ actionSuccess }}</v-alert>
        </v-window-item>

        <v-window-item value="history">
          <div class="stock-history-tab">
            <v-select v-model="historyWarehouseFilter" :items="historyWarehouseOptions" density="compact" hide-details label="Склад" max-width="260" />
            <v-progress-linear v-if="isSelectedMovementsLoading" indeterminate color="primary" />
            <InventoryMovementHistoryList v-else :rows="selectedMovements" :show-item="false" />
            <v-alert v-if="!isSelectedMovementsLoading && selectedMovements.length === 0" type="info" variant="tonal">
              Движений пока нет.
            </v-alert>
          </div>
        </v-window-item>
      </v-window>
    </DetailDrawer>
  </section>
</template>

<style scoped>
.stock-filters,
.list-pagination {
  display: flex;
  align-items: center;
  gap: 12px;
}

.stock-filters {
  flex-wrap: wrap;
}

.stock-filters > * {
  min-width: 180px;
  flex: 1 1 180px;
}

.stock-summary-row {
  border-bottom: 1px solid var(--erp-border);
  display: grid;
  gap: 1px;
  grid-template-columns: repeat(4, minmax(120px, 1fr));
}

.stock-summary-row > div {
  background: var(--erp-surface);
  border-right: 1px solid var(--erp-border);
  min-width: 0;
  padding: 12px 16px;
}

.stock-summary-row span,
.stock-recent-movements span {
  color: var(--erp-muted);
  display: block;
  font-size: 12px;
  font-weight: 600;
}

.stock-summary-row strong {
  color: var(--erp-foreground);
  display: block;
  font-size: 22px;
  line-height: 1.25;
  margin-top: 2px;
}

.stock-risk-row--critical {
  background: var(--erp-danger-soft);
}

.stock-risk-row--below_minimum {
  background: var(--erp-warning-soft);
}

.stock-recent-movements {
  border-bottom: 1px solid var(--erp-border);
  display: grid;
  gap: 6px;
  padding: 12px 16px;
}

.stock-recent-movements strong {
  color: var(--erp-foreground);
  font-size: 13px;
  font-weight: 500;
}

.list-count {
  color: var(--erp-text-muted);
  font-size: 13px;
  font-weight: 500;
  padding: 0 16px 10px;
}

.list-pagination {
  border-top: 1px solid var(--erp-border-ui);
}

.action-form {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) minmax(160px, 1fr) minmax(220px, 1.5fr) auto;
  gap: 12px;
  align-items: start;
  margin-top: 12px;
}

.stock-drawer {
  display: grid;
  gap: 18px;
  padding: 20px;
}

.stock-drawer__header {
  align-items: flex-start;
  display: flex;
  gap: 16px;
  justify-content: space-between;
}

.stock-drawer__actions {
  align-items: center;
  display: flex;
  flex: 0 0 auto;
  gap: 8px;
}

.stock-drawer__eyebrow {
  color: var(--erp-muted);
  display: block;
  font-size: 12px;
  font-weight: 650;
  margin-bottom: 5px;
}

.stock-drawer__header h2 {
  color: var(--erp-foreground);
  font-size: 22px;
  line-height: 1.2;
  margin: 0;
}

.stock-drawer__header p {
  color: var(--erp-muted);
  font-size: 13px;
  margin: 8px 0 0;
}

.stock-drawer__content {
  min-width: 0;
}

.stock-drawer__tabs,
.stock-history-tab {
  display: grid;
  gap: 12px;
  padding-top: 12px;
}

@media (max-width: 900px) {
  .stock-summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .action-form {
    grid-template-columns: 1fr;
  }
}
</style>
