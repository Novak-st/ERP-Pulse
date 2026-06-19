<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue"
import { useRoute } from "vue-router"

import {
  createItem,
  deleteItem,
  deleteItemFile,
  listCategories,
  listItemFiles,
  listItemWhereUsed,
  listUnits,
  updateItem,
  uploadItemFiles,
  type ItemCategory,
  type ItemPayload,
  type ItemType,
  type ItemWhereUsed,
  type UnitOfMeasure,
} from "@/api/catalog"
import {
  createBalanceAdjustment,
  createBalanceReceipt,
  createStockReceipt,
  listAllGroupedStockBalances,
  listGroupedStockBalancesPage,
  listItemMovements,
  type GroupedStockBalance,
  type InventoryMovement,
} from "@/api/inventory"
import type { FileAttachment } from "@/api/purchasing"
import { listWarehouses, type Warehouse } from "@/api/warehouses"
import EmptyState from "@/components/EmptyState.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import InventoryMovementHistoryList from "@/components/InventoryMovementHistoryList.vue"
import { selectInputText } from "@/utils/formInputs"
import { formatMoney, formatQuantity } from "@/utils/formatters"
import {
  buildSelectedWarehouseOptions,
  displayWarehouseRows,
  initialSelectedWarehouseId,
  type DisplayWarehouseRow,
} from "./stockViewState"
import DetailDrawer from "@/components/DetailDrawer.vue"
import { calculateItemCatalogKpis } from "./itemCatalogKpis"
import { createItemCatalogQueryState } from "./itemCatalogState"

type CatalogItemType = ItemType | "all"
type DrawerTab = "info" | "stock" | "where-used" | "files" | "history"

const route = useRoute()
const routeItemType = computed(() => route.meta.itemType as CatalogItemType)
const isUnifiedPage = computed(() => routeItemType.value === "all")
const itemTypeFilter = ref<CatalogItemType>("all")
const effectiveItemType = computed<CatalogItemType>(() =>
  isUnifiedPage.value ? itemTypeFilter.value : routeItemType.value,
)
const title = computed(() => {
  if (isUnifiedPage.value) return "Номенклатура"
  return routeItemType.value === "product" ? "Продукты" : "Материалы"
})

const items = ref<GroupedStockBalance[]>([])
const kpiRows = ref<GroupedStockBalance[]>([])
const categories = ref<ItemCategory[]>([])
const units = ref<UnitOfMeasure[]>([])
const warehouses = ref<Warehouse[]>([])
const selectedItem = ref<GroupedStockBalance | null>(null)
const isDrawerOpen = ref(false)
const drawerTab = ref<DrawerTab>("info")
const editDialog = ref(false)
const isLoading = ref(false)
const isSaving = ref(false)
const errorMessage = ref("")
const totalItems = ref(0)
const query = createItemCatalogQueryState()
const form = reactive<ItemPayload>({
  sku: "",
  name: "",
  item_type: "material",
  produced_in_microelectronics: false,
  purchase_price: "0.000",
  minimum_stock_quantity: "0.000",
  minimum_production_quantity: "0.000",
  notes: "",
  category: 0,
  base_unit: 0,
})

const movements = ref<InventoryMovement[]>([])
const isMovementsLoading = ref(false)
const whereUsedRows = ref<ItemWhereUsed[]>([])
const isWhereUsedLoading = ref(false)
const itemFiles = ref<FileAttachment[]>([])
const selectedFiles = ref<File[]>([])
const isFilesLoading = ref(false)
const isUploadingFiles = ref(false)
const deletingFileIds = ref<number[]>([])

const selectedActionTab = ref<"receipt" | "adjust">("receipt")
const selectedWarehouseId = ref<number | null>(null)
const receiptQuantity = ref("")
const receiptComment = ref("")
const adjustActualQuantity = ref("")
const adjustComment = ref("")
const actionLoading = ref(false)
const actionError = ref("")
const actionSuccess = ref("")
const producedInMicroelectronicsOnly = ref(false)

const categoryOptions = computed(() =>
  categories.value.map((category) => ({ title: category.name, value: category.id })),
)
const unitOptions = computed(() => units.value.map((unit) => ({ title: unit.symbol, value: unit.id })))
const categoryFilterOptions = computed(() => [
  { title: "Все категории", value: null },
  ...categoryOptions.value,
])
const itemTypeOptions = [
  { title: "Все типы", value: "all" },
  { title: "Материалы", value: "material" },
  { title: "Полуфабрикаты", value: "semi_finished" },
  { title: "Продукты", value: "product" },
]
const formItemTypeOptions = itemTypeOptions.filter((option) => option.value !== "all")
const sortOptions = [
  { title: "SKU по возрастанию", value: "item__sku" },
  { title: "SKU по убыванию", value: "-item__sku" },
  { title: "Название по возрастанию", value: "item__name" },
  { title: "Название по убыванию", value: "-item__name" },
  { title: "На руках по убыванию", value: "-quantity_on_hand" },
  { title: "Резерв по убыванию", value: "-quantity_reserved" },
]
const pageSizeOptions = [25, 50, 100]
const pageCount = computed(() => Math.max(1, Math.ceil(totalItems.value / query.pageSize.value)))
const visibleRange = computed(() => {
  if (totalItems.value === 0) return "0"
  const start = (query.page.value - 1) * query.pageSize.value + 1
  const end = Math.min(query.page.value * query.pageSize.value, totalItems.value)
  return `${start}-${end}`
})
const kpis = computed(() => calculateItemCatalogKpis(kpiRows.value))
const catalogKpis = computed(() => [
  {
    label: "Всего позиций",
    value: kpis.value.total,
    icon: "mdi-view-list-outline",
    tone: "brand",
  },
  {
    label: "Всего продуктов",
    value: kpis.value.products,
    icon: "mdi-package-variant-closed",
    tone: "success",
  },
  {
    label: "Всего материалов",
    value: kpis.value.materials,
    icon: "mdi-cube-outline",
    tone: "info",
  },
  {
    label: "Всего п/ф",
    value: kpis.value.semiFinished,
    icon: "mdi-layers-outline",
    tone: "info",
  },
  {
    label: "Всего ниже минимума",
    value: kpis.value.belowMinimum,
    icon: "mdi-alert-outline",
    tone: "warning",
  },
])
const selectedWarehouseRows = computed<DisplayWarehouseRow[]>(() => {
  if (!selectedItem.value) return []
  return displayWarehouseRows(selectedItem.value, warehouses.value)
})
const selectedWarehouse = computed<DisplayWarehouseRow | null>(() => {
  if (!selectedWarehouseId.value) return null
  return selectedWarehouseRows.value.find((row) => row.warehouse === selectedWarehouseId.value) ?? null
})
const selectedWarehouseOptions = computed(() => {
  if (!selectedItem.value) return []
  return buildSelectedWarehouseOptions(selectedItem.value, warehouses.value)
})
const editDialogTitle = computed(() => (selectedItem.value ? "Редактировать номенклатуру" : "Новая номенклатура"))

function defaultItemType(): ItemType {
  return effectiveItemType.value === "all" ? "material" : effectiveItemType.value
}

function resetForm() {
  form.sku = ""
  form.name = ""
  form.item_type = defaultItemType()
  form.produced_in_microelectronics = false
  form.purchase_price = "0.000"
  form.minimum_stock_quantity = "0.000"
  form.minimum_production_quantity = "0.000"
  form.notes = ""
  form.category = categories.value[0]?.id ?? 0
  form.base_unit = units.value[0]?.id ?? 0
}

function fillForm(item: GroupedStockBalance) {
  form.sku = item.item_sku
  form.name = item.item_name
  form.item_type = item.item_type
  form.produced_in_microelectronics = item.produced_in_microelectronics
  form.purchase_price = item.purchase_price
  form.minimum_stock_quantity = item.minimum_stock_quantity
  form.minimum_production_quantity = item.minimum_production_quantity
  form.notes = item.notes
  form.category = item.category
  form.base_unit = item.base_unit
}

function catalogRequestParams() {
  const params = query.requestParams(effectiveItemType.value)
  if (producedInMicroelectronicsOnly.value) {
    return { ...params, producedInMicroelectronics: true }
  }
  return params
}

function resetStockActionState(item: GroupedStockBalance) {
  selectedActionTab.value = "receipt"
  selectedWarehouseId.value = initialSelectedWarehouseId(item, warehouses.value)
  receiptQuantity.value = ""
  receiptComment.value = ""
  adjustComment.value = ""
  actionError.value = ""
  actionSuccess.value = ""
  syncActualQuantity()
}

async function loadData() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const [itemResponse, categoryRows, unitRows, warehouseRows] = await Promise.all([
      listGroupedStockBalancesPage(catalogRequestParams()),
      listCategories(),
      listUnits(),
      listWarehouses(),
    ])
    items.value = itemResponse.results
    totalItems.value = itemResponse.count
    categories.value = categoryRows
    units.value = unitRows
    warehouses.value = warehouseRows
    if (query.page.value > pageCount.value) query.page.value = pageCount.value
    if (selectedItem.value) {
      const fresh = items.value.find((item) => item.item === selectedItem.value?.item)
      if (fresh) selectedItem.value = fresh
    } else {
      resetForm()
    }
  } catch {
    errorMessage.value = "Не удалось загрузить номенклатуру."
  } finally {
    isLoading.value = false
  }
}

async function loadKpis() {
  try {
    kpiRows.value = await listAllGroupedStockBalances({ ordering: "item__name", includePrices: false })
  } catch {
    kpiRows.value = []
  }
}

function openNewDialog() {
  selectedItem.value = null
  resetForm()
  editDialog.value = true
}

function openEditDialog(item: GroupedStockBalance | null) {
  if (!item) return
  selectedItem.value = item
  fillForm(item)
  editDialog.value = true
}

async function saveItem() {
  errorMessage.value = ""
  isSaving.value = true
  const payload = { ...form, item_type: isUnifiedPage.value ? form.item_type : (routeItemType.value as ItemType) }
  if (payload.item_type === "material") payload.produced_in_microelectronics = false
  try {
    const saved = selectedItem.value
      ? await updateItem(selectedItem.value.item, payload)
      : await createItem(payload)
    await loadData()
    const fresh = items.value.find((item) => item.item === saved.id)
    selectedItem.value = fresh ?? selectedItem.value
    if (fresh) {
      fillForm(fresh)
      resetStockActionState(fresh)
    }
    editDialog.value = false
  } catch (error: any) {
    const details = error?.response?.data
    if (details?.sku?.length) {
      errorMessage.value = `Не удалось сохранить номенклатуру: код ${details.sku.join(" ")}`
      return
    }
    if (details?.name?.length) {
      errorMessage.value = `Не удалось сохранить номенклатуру: название ${details.name.join(" ")}`
      return
    }
    errorMessage.value = details?.detail || "Не удалось сохранить номенклатуру. Проверьте поля карточки."
  } finally {
    isSaving.value = false
  }
}

async function removeItem(item: GroupedStockBalance) {
  errorMessage.value = ""
  try {
    await deleteItem(item.item)
    if (selectedItem.value?.item === item.item) closeDrawer()
    await loadData()
  } catch (error: any) {
    errorMessage.value =
      error?.response?.data?.detail || "Не удалось удалить номенклатуру. Проверьте связанные документы."
  }
}

function closeDrawer() {
  isDrawerOpen.value = false
}

function editItem(item: GroupedStockBalance) {
  selectedItem.value = item
  fillForm(item)
  resetStockActionState(item)
  drawerTab.value = "info"
  isDrawerOpen.value = true
  void loadMovements()
}

function setSearch(value: string) {
  query.setSearch(value)
  loadData()
}

function setCategory(value: number | null) {
  query.setCategory(value)
  loadData()
}

function setOrdering(value: string) {
  query.setOrdering(value)
  loadData()
}

function setNonzeroOnly(value: boolean) {
  query.setNonzeroOnly(value)
  loadData()
}

function setBelowMinimumOnly(value: boolean) {
  query.setBelowMinimumOnly(value)
  loadData()
}

function setProducedInMicroelectronicsOnly(value: boolean) {
  producedInMicroelectronicsOnly.value = value
  query.page.value = 1
  loadData()
}

function setItemType(value: CatalogItemType) {
  itemTypeFilter.value = value
  query.page.value = 1
  selectedItem.value = null
  resetForm()
  loadData()
}

function setPage(value: number) {
  query.page.value = value
  loadData()
}

function setPageSize(value: number) {
  query.setPageSize(value)
  loadData()
}

function itemTypeLabel(value: ItemType) {
  if (value === "product") return "Продукт"
  if (value === "semi_finished") return "Полуфабрикат"
  return "Материал"
}

function itemBelowMinimum(item: GroupedStockBalance) {
  return Number(item.quantity_available) < Number(item.minimum_stock_quantity)
}

function syncActualQuantity() {
  adjustActualQuantity.value = selectedWarehouse.value?.quantity_on_hand ?? ""
}

async function refreshSelectedItem() {
  await loadData()
  if (!selectedItem.value) return
  const fresh = items.value.find((item) => item.item === selectedItem.value?.item)
  if (fresh) {
    selectedItem.value = fresh
    fillForm(fresh)
  }
}

async function loadMovements() {
  if (!selectedItem.value) return
  isMovementsLoading.value = true
  try {
    movements.value = await listItemMovements(selectedItem.value.item, { pageSize: 50 })
  } finally {
    isMovementsLoading.value = false
  }
}

async function loadWhereUsed() {
  if (!selectedItem.value) return
  isWhereUsedLoading.value = true
  try {
    whereUsedRows.value = await listItemWhereUsed(selectedItem.value.item)
  } finally {
    isWhereUsedLoading.value = false
  }
}

async function loadFiles() {
  if (!selectedItem.value) return
  isFilesLoading.value = true
  try {
    itemFiles.value = await listItemFiles(selectedItem.value.item)
  } finally {
    isFilesLoading.value = false
  }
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
    await refreshSelectedItem()
    await loadMovements()
    actionSuccess.value = "Поступление проведено"
  } catch (error: any) {
    actionError.value = error?.response?.data?.detail || "Не удалось провести поступление"
  } finally {
    actionLoading.value = false
  }
}

async function submitAdjustment() {
  if (!selectedWarehouse.value?.balanceId || !adjustActualQuantity.value || !adjustComment.value.trim()) return
  actionLoading.value = true
  actionError.value = ""
  actionSuccess.value = ""
  try {
    await createBalanceAdjustment(selectedWarehouse.value.balanceId, {
      actual_quantity: adjustActualQuantity.value,
      comment: adjustComment.value,
    })
    await refreshSelectedItem()
    await loadMovements()
    actionSuccess.value = "Корректировка проведена"
  } catch (error: any) {
    actionError.value = error?.response?.data?.detail || "Не удалось провести корректировку"
  } finally {
    actionLoading.value = false
  }
}

async function submitItemFiles() {
  if (!selectedItem.value || selectedFiles.value.length === 0) return
  isUploadingFiles.value = true
  try {
    await uploadItemFiles(selectedItem.value.item, selectedFiles.value)
    selectedFiles.value = []
    await loadFiles()
  } finally {
    isUploadingFiles.value = false
  }
}

async function deleteSelectedItemFile(file: FileAttachment) {
  if (!selectedItem.value) return
  deletingFileIds.value = [...deletingFileIds.value, file.id]
  try {
    await deleteItemFile(selectedItem.value.item, file.id)
    await loadFiles()
  } finally {
    deletingFileIds.value = deletingFileIds.value.filter((id) => id !== file.id)
  }
}

watch(selectedWarehouseId, syncActualQuantity)
watch(
  () => form.item_type,
  (itemType) => {
    if (itemType === "material") form.produced_in_microelectronics = false
  },
)
watch(drawerTab, (tab) => {
  if (tab === "where-used") void loadWhereUsed()
  if (tab === "files") void loadFiles()
  if (tab === "history") void loadMovements()
})
watch(routeItemType, () => {
  itemTypeFilter.value = "all"
  selectedItem.value = null
  resetForm()
  query.setSearch("")
  query.setCategory(null)
  query.setOrdering("item__name")
  query.setNonzeroOnly(false)
  query.setBelowMinimumOnly(false)
  producedInMicroelectronicsOnly.value = false
  loadData()
})

onMounted(() => {
  void loadKpis()
  void loadData()
})
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">{{ title }}</h1>
      </div>
      <div class="toolbar-actions">
        <v-btn prepend-icon="mdi-refresh" :loading="isLoading" variant="tonal" @click="loadData">
          Обновить
        </v-btn>
        <v-btn color="primary" prepend-icon="mdi-plus" @click="openNewDialog">
          Новая номенклатура
        </v-btn>
      </div>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
      {{ errorMessage }}
    </v-alert>

    <div class="catalog-kpi-strip">
      <v-card
        v-for="kpi in catalogKpis"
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

    <v-card class="dense-table">
      <v-card-title>Список номенклатуры</v-card-title>
      <div class="list-count">{{ visibleRange }} из {{ totalItems }}</div>
      <v-card-text class="catalog-filters">
        <v-text-field
          :model-value="query.search.value"
          density="compact"
          hide-details
          label="Поиск"
          prepend-inner-icon="mdi-magnify"
          @update:model-value="setSearch(String($event))"
        />
        <v-select
          :model-value="query.category.value"
          :items="categoryFilterOptions"
          density="compact"
          hide-details
          label="Категория"
          @update:model-value="setCategory($event)"
        />
        <v-select
          v-if="isUnifiedPage"
          :model-value="itemTypeFilter"
          :items="itemTypeOptions"
          density="compact"
          hide-details
          label="Тип"
          @update:model-value="setItemType($event)"
        />
        <v-select
          :model-value="query.ordering.value"
          :items="sortOptions"
          density="compact"
          hide-details
          label="Сортировка"
          @update:model-value="setOrdering(String($event))"
        />
        <v-checkbox
          :model-value="query.nonzeroOnly.value"
          density="compact"
          hide-details
          label="Только ненулевые"
          @update:model-value="setNonzeroOnly(Boolean($event))"
        />
        <v-checkbox
          :model-value="query.belowMinimumOnly.value"
          density="compact"
          hide-details
          label="Ниже минимума"
          @update:model-value="setBelowMinimumOnly(Boolean($event))"
        />
        <v-checkbox
          :model-value="producedInMicroelectronicsOnly"
          density="compact"
          hide-details
          label="Производит микроэлектроника"
          @update:model-value="setProducedInMicroelectronicsOnly(Boolean($event))"
        />
      </v-card-text>
      <v-table density="compact">
        <thead>
          <tr>
            <th>SKU</th>
            <th>Название</th>
            <th>Тип</th>
            <th>Категория</th>
            <th>Ед.</th>
            <th class="text-right">На руках</th>
            <th class="text-right">Резерв</th>
            <th class="text-right">Доступно</th>
            <th class="text-right">Минимум</th>
            <th class="text-right">Цена</th>
            <th class="table-actions text-right" aria-label="Действия"></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in items"
            :key="item.item"
            class="clickable-row"
            :class="{ 'below-minimum-row': itemBelowMinimum(item) }"
            @click="editItem(item)"
          >
            <td>{{ item.item_sku }}</td>
            <td>
              <div class="item-name-cell">
                <span>{{ item.item_name }}</span>
                <v-chip v-if="itemBelowMinimum(item)" color="warning" size="x-small" variant="tonal">
                  Ниже минимума
                </v-chip>
              </div>
            </td>
            <td>{{ itemTypeLabel(item.item_type) }}</td>
            <td>{{ item.category_name }}</td>
            <td>{{ item.base_unit_symbol }}</td>
            <td class="text-right">{{ formatQuantity(item.quantity_on_hand) }}</td>
            <td class="text-right">{{ formatQuantity(item.quantity_reserved) }}</td>
            <td class="text-right">{{ formatQuantity(item.quantity_available) }}</td>
            <td class="text-right">{{ formatQuantity(item.minimum_stock_quantity) }}</td>
            <td class="text-right">{{ formatMoney(item.unit_price) }}</td>
            <td class="table-actions text-right" @click.stop>
              <v-menu location="bottom end">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    class="action-menu-button"
                    icon="mdi-dots-horizontal"
                    size="small"
                    variant="text"
                    aria-label="Действия номенклатуры"
                  />
                </template>
                <v-list density="compact">
                  <v-list-item prepend-icon="mdi-pencil-outline" title="Редактировать" @click="openEditDialog(item)" />
                  <v-list-item
                    base-color="error"
                    prepend-icon="mdi-delete-outline"
                    title="Удалить"
                    @click="removeItem(item)"
                  />
                </v-list>
              </v-menu>
            </td>
          </tr>
        </tbody>
      </v-table>
      <v-card-actions class="catalog-pagination">
        <v-select
          :model-value="query.pageSize.value"
          :items="pageSizeOptions"
          density="compact"
          hide-details
          label="Строк"
          max-width="110"
          @update:model-value="setPageSize(Number($event))"
        />
        <v-spacer />
        <v-pagination
          :model-value="query.page.value"
          :length="pageCount"
          :total-visible="5"
          density="compact"
          @update:model-value="setPage"
        />
      </v-card-actions>
      <empty-state v-if="!isLoading && items.length === 0" title="Записей пока нет" />
    </v-card>

    <DetailDrawer
      v-if="selectedItem"
      v-model="isDrawerOpen"
      eyebrow="Номенклатура"
      :title="selectedItem.item_name"
      :subtitle="selectedItem.item_sku"
      width="720"
      @close="closeDrawer"
    >
      <template #meta>
        <v-chip size="small" variant="tonal">{{ itemTypeLabel(selectedItem.item_type) }}</v-chip>
        <span>{{ selectedItem.category_name }}</span>
        <span>{{ selectedItem.base_unit_symbol }}</span>
      </template>
      <template #actions>
        <v-btn prepend-icon="mdi-pencil" variant="tonal" @click="openEditDialog(selectedItem)">Редактировать</v-btn>
      </template>
      <template #tabs>
        <v-tabs v-model="drawerTab" density="comfortable">
          <v-tab value="info">Информация</v-tab>
          <v-tab value="stock">Остатки</v-tab>
          <v-tab value="where-used">Состав</v-tab>
          <v-tab value="files">Файлы</v-tab>
          <v-tab value="history">История</v-tab>
        </v-tabs>
      </template>

      <v-window v-model="drawerTab">
          <v-window-item value="info">
            <div class="drawer-info-grid">
              <div>
                <span>SKU</span>
                <strong>{{ selectedItem.item_sku }}</strong>
              </div>
              <div>
                <span>Название</span>
                <strong>{{ selectedItem.item_name }}</strong>
              </div>
              <div>
                <span>Тип</span>
                <strong>{{ itemTypeLabel(selectedItem.item_type) }}</strong>
              </div>
              <div>
                <span>Категория</span>
                <strong>{{ selectedItem.category_name }}</strong>
              </div>
              <div>
                <span>Базовая единица</span>
                <strong>{{ selectedItem.base_unit_symbol }}</strong>
              </div>
              <div>
                <span>Закупочная цена</span>
                <strong>{{ formatMoney(selectedItem.purchase_price) }}</strong>
              </div>
              <div>
                <span>Минимальный остаток</span>
                <strong>{{ formatQuantity(selectedItem.minimum_stock_quantity) }}</strong>
              </div>
              <div>
                <span>Минимальная партия</span>
                <strong>{{ formatQuantity(selectedItem.minimum_production_quantity) }}</strong>
              </div>
            </div>
            <div class="drawer-info-field drawer-info-field--wide">
              <span>Заметки</span>
              <p>{{ selectedItem.notes || "-" }}</p>
            </div>
            <div class="drawer-danger-zone">
              <div>
                <span>Удаление</span>
                <p>Удаляет позицию номенклатуры. Связанные документы могут запретить удаление.</p>
              </div>
              <v-btn color="error" prepend-icon="mdi-delete-outline" variant="tonal" @click="removeItem(selectedItem)">
                Удалить позицию
              </v-btn>
            </div>
          </v-window-item>

          <v-window-item value="stock">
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

          <v-window-item value="where-used">
            <v-progress-linear v-if="isWhereUsedLoading" indeterminate color="primary" />
            <v-table v-else density="compact">
              <thead>
                <tr>
                  <th>Изделие</th>
                  <th>Версия</th>
                  <th class="text-right">В составе</th>
                  <th class="text-right">На руках</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in whereUsedRows" :key="row.id">
                  <td>{{ row.product_name }}</td>
                  <td>{{ row.specification_version }}</td>
                  <td class="text-right">{{ formatQuantity(row.quantity) }} {{ row.unit_symbol || "" }}</td>
                  <td class="text-right">{{ formatQuantity(row.product_quantity_on_hand) }} {{ row.product_unit_symbol || "" }}</td>
                </tr>
              </tbody>
            </v-table>
            <empty-state v-if="!isWhereUsedLoading && whereUsedRows.length === 0" title="В составе изделий не используется" />
          </v-window-item>

          <v-window-item value="files">
            <div class="detail-block item-files-section">
              <span>Файлы номенклатуры</span>
              <v-progress-linear v-if="isFilesLoading" indeterminate color="primary" />
              <FileAttachmentList
                v-else
                :deleting-ids="deletingFileIds"
                empty-text="Файлов по этой номенклатуре пока нет."
                :files="itemFiles"
                @delete="deleteSelectedItemFile"
              />
              <v-file-input v-model="selectedFiles" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы номенклатуры" />
              <v-btn
                variant="tonal"
                prepend-icon="mdi-upload-outline"
                :disabled="!selectedFiles.length"
                :loading="isUploadingFiles"
                @click="submitItemFiles"
              >
                Загрузить
              </v-btn>
            </div>
          </v-window-item>

          <v-window-item value="history">
            <div class="item-history-tab">
              <v-progress-linear v-if="isMovementsLoading" indeterminate color="primary" />
              <InventoryMovementHistoryList v-else :rows="movements" :show-item="false" />
              <v-alert v-if="!isMovementsLoading && movements.length === 0" type="info" variant="tonal">
                Движений пока нет.
              </v-alert>
            </div>
          </v-window-item>
      </v-window>
    </DetailDrawer>

    <v-dialog v-model="editDialog" max-width="720">
      <v-card>
        <v-card-title>{{ editDialogTitle }}</v-card-title>
        <v-form @submit.prevent="saveItem">
          <v-card-text class="edit-form">
            <v-text-field v-model="form.sku" label="SKU" required />
            <v-text-field v-model="form.name" label="Название" required />
            <v-select
              v-if="isUnifiedPage"
              v-model="form.item_type"
              :items="formItemTypeOptions"
              label="Тип"
              required
            />
            <v-select v-model="form.category" :items="categoryOptions" label="Категория" required />
            <v-select v-model="form.base_unit" :items="unitOptions" label="Базовая единица" required />
            <v-text-field
              v-model="form.purchase_price"
              label="Закупочная цена"
              min="0"
              step="0.001"
              type="number"
              @focus="selectInputText"
            />
            <v-text-field
              v-model="form.minimum_stock_quantity"
              label="Минимальный остаток"
              min="0"
              step="0.001"
              type="number"
              @focus="selectInputText"
            />
            <v-text-field
              v-model="form.minimum_production_quantity"
              label="Минимальная партия производства"
              min="0"
              step="0.001"
              type="number"
              @focus="selectInputText"
            />
            <v-checkbox
              v-model="form.produced_in_microelectronics"
              :disabled="form.item_type === 'material'"
              hide-details
              label="Производится в микроэлектронике"
            />
            <v-textarea v-model="form.notes" label="Заметки" rows="4" />
          </v-card-text>
          <v-card-actions>
            <v-spacer />
            <v-btn variant="text" @click="editDialog = false">Отмена</v-btn>
            <v-btn color="primary" type="submit" :loading="isSaving">Сохранить</v-btn>
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.toolbar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
}

.catalog-kpi-strip {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(5, minmax(130px, 1fr));
  margin-bottom: 16px;
}

.list-count {
  color: var(--erp-text-muted);
  font-size: 13px;
  font-weight: 500;
  padding: 0 16px 10px;
}

.catalog-filters,
.catalog-pagination {
  align-items: center;
  display: flex;
  gap: 12px;
}

.catalog-filters {
  flex-wrap: wrap;
}

.catalog-filters > * {
  flex: 1 1 180px;
  min-width: 180px;
}

.catalog-pagination {
  border-top: 1px solid var(--erp-border-ui);
}

.item-name-cell {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.below-minimum-row {
  background: var(--erp-warning-soft);
}

.below-minimum-row:hover {
  background: var(--erp-warning-muted);
}

:deep(.item-drawer) {
  background: var(--erp-surface);
  display: flex;
  flex-direction: column;
  min-height: 100%;
}

:deep(.item-drawer__header) {
  align-items: flex-start;
  border-bottom: 1px solid var(--erp-border-ui);
  display: flex;
  gap: 16px;
  justify-content: space-between;
  padding: 18px 20px;
}

:deep(.drawer-header-actions) {
  align-items: center;
  display: flex;
  gap: 8px;
}

:deep(.item-drawer__eyebrow) {
  color: var(--erp-text-muted);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

:deep(.item-drawer__header h2) {
  color: var(--erp-text-strong);
  font-size: 20px;
  line-height: 1.25;
  margin: 4px 0 8px;
}

:deep(.item-drawer__meta) {
  align-items: center;
  color: var(--erp-text-muted);
  display: flex;
  flex-wrap: wrap;
  font-size: 13px;
  gap: 8px;
}

:deep(.item-drawer__content) {
  padding: 18px 20px 28px;
}

:deep(.detail-block) {
  background: var(--erp-surface-muted);
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  padding: 12px;
}

:deep(.detail-block span) {
  color: var(--erp-text-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  margin-bottom: 4px;
}

:deep(.detail-block p) {
  color: var(--erp-text-strong);
  font-size: 14px;
  margin: 0;
}

:deep(.detail-block) {
  margin-top: 12px;
}

:deep(.action-form),
:deep(.edit-form) {
  display: grid;
  gap: 12px;
  padding-top: 12px;
}

:deep(.item-files-section) {
  display: grid;
  gap: 12px;
}

@media (max-width: 1100px) {
  .catalog-kpi-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .catalog-kpi-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .catalog-pagination,
  .toolbar-actions {
    justify-content: center;
  }

  .catalog-pagination {
    flex-wrap: wrap;
  }

  :deep(.item-drawer__header),
  :deep(.drawer-header-actions) {
    align-items: stretch;
    flex-direction: column;
  }

}
</style>
