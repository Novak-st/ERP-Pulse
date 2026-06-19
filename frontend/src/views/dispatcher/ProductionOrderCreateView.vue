<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"

import { listSpecificationsPage, type Specification } from "@/api/bom"
import { listItemsPage, type Item } from "@/api/catalog"
import {
  createProductionOrderWithLines,
  getProductionOrder,
  listMicroelectronicsTags,
  type MicroelectronicsTag,
  type ProductionOrderLinePayload,
  type ProductionOrderWithLinesPayload,
  updateProductionOrderWithLines,
} from "@/api/production"
import { listWarehouses, type Warehouse } from "@/api/warehouses"
import EmptyState from "@/components/EmptyState.vue"
import { canDeleteInModule } from "@/router/access"
import { useAuthStore } from "@/stores/auth"
import { emptyNumberToNull, selectInputText } from "@/utils/formInputs"
import { formatMoney, formatQuantity } from "@/utils/formatters"
import {
  applyProductionLineDefaults,
  canAddProductionLine,
  defaultOrderNumber,
  mergeUniqueById,
  nextProductionLineNo,
  normalizeOptionalId,
  profitabilityPercent,
  specificationUnitCost,
} from "./productionOrderFormState"

type DraftLine = Omit<ProductionOrderLinePayload, "order"> & {
  unit_cost?: string
}

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const orderId = computed(() => (route.params.id ? Number(route.params.id) : null))
const isEditMode = computed(() => Boolean(orderId.value))
const isMicroelectronicsCreateRoute = computed(() =>
  route.query.area === "microelectronics" || route.meta.productionArea === "microelectronics",
)
const microelectronicsOrderDefaults = {
  production_type: "to_stock",
  production_area: "microelectronics",
} as const
const products = ref<Item[]>([])
const specifications = ref<Specification[]>([])
const warehouses = ref<Warehouse[]>([])
const microelectronicsTags = ref<MicroelectronicsTag[]>([])
const draftLines = ref<DraftLine[]>([])
const isLoading = ref(false)
const isSaving = ref(false)
const errorMessage = ref("")

const orderForm = reactive<Omit<ProductionOrderWithLinesPayload, "lines">>({
  number: "",
  customer_order_number: "",
  customer_name: "",
  company: "",
  delivery: "",
  responsible: "",
  packaging: "",
  status: "new",
  production_type: isMicroelectronicsCreateRoute.value ? microelectronicsOrderDefaults.production_type : "to_order",
  production_area: isMicroelectronicsCreateRoute.value ? microelectronicsOrderDefaults.production_area : "general",
  pcb_revision: "",
  firmware_version: "",
  defect_notes: "",
  microelectronics_tags: [],
  planned_start_at: null,
  planned_finish_at: null,
  notes: "",
})
const lineForm = reactive<ProductionOrderLinePayload>({
  order: 0,
  line_no: 10,
  item: 0,
  specification: null,
  warehouse: 0,
  planned_quantity: "1.000",
  sale_price: "0.000",
  unit: null,
  status: "new",
  notes: "",
})

const productOptions = computed(() => products.value.map(toItemOption))
const specificationOptions = computed(() =>
  specifications.value
    .filter((specification) => !lineForm.item || specification.product === lineForm.item)
    .map((specification) => ({
      title: `${specification.product_name} · ${specification.version}`,
      value: specification.id,
      subtitle: specification.code,
    })),
)
const warehouseOptions = computed(() =>
  warehouses.value.map((warehouse) => ({ title: `${warehouse.code} · ${warehouse.name}`, value: warehouse.id })),
)
const microelectronicsTagOptions = computed(() =>
  microelectronicsTags.value.map((tag) => ({ title: tag.name, value: tag.id })),
)
const mainWarehouse = computed(() =>
  warehouses.value.find((warehouse) => ["ОСН", "MAIN"].includes(warehouse.code.toUpperCase())) ?? warehouses.value[0],
)
const productionTypeOptions = [
  { title: "Под заказ", value: "to_order" },
  { title: "На склад", value: "to_stock" },
]
const companyOptions = ["ИО Технолоджи", "ИО Солар"]
const deliveryOptions = ["ТК Деловые Линии", "Самовывоз"]
const selectedProduct = computed(() => products.value.find((item) => item.id === lineForm.item))
const selectedSpecification = computed(() => specifications.value.find((specification) => specification.id === lineForm.specification))
const isMaterialLine = computed(() => selectedProduct.value?.item_type === "material")
const canAddLine = computed(() => canAddProductionLine(lineForm, selectedProduct.value))
const isMicroelectronicsOrder = computed(() => orderForm.production_area === "microelectronics")
const productListParams = computed(() =>
  isMicroelectronicsCreateRoute.value || isMicroelectronicsOrder.value
    ? { producedInMicroelectronics: true }
    : {},
)
const backRoute = computed(() => (isMicroelectronicsOrder.value ? "/dispatcher/microelectronics" : "/dispatcher/production"))
const showMicroelectronicsCreateMetadata = computed(() => isMicroelectronicsOrder.value && isEditMode.value)
const microelectronicsNumberDisplay = computed(() => (isEditMode.value ? orderForm.number : "Автоматически"))
const pageTitle = computed(() => (isEditMode.value ? "Редактирование производственного заказа" : "Новый производственный заказ"))
const saveLabel = computed(() => (isEditMode.value ? "Сохранить заказ" : "Создать заказ"))
const canDeleteProductionLines = computed(() =>
  !isEditMode.value || canDeleteInModule(auth.moduleAccess, "production"),
)

function toItemOption(item: Item) {
  return {
    title: item.name,
    value: item.id,
    subtitle: item.base_unit_symbol,
  }
}

function addUniqueProduct(item: Item | undefined) {
  if (item && !products.value.some((row) => row.id === item.id)) products.value.push(item)
}

function selectedDraftProducts() {
  const draftProductIds = new Set(draftLines.value.map((line) => line.item))
  return products.value.filter((item) => draftProductIds.has(item.id) || item.id === selectedProduct.value?.id)
}

function selectedDraftSpecifications() {
  const draftSpecificationIds = new Set(draftLines.value.map((line) => line.specification).filter(Boolean))
  return specifications.value.filter(
    (specification) =>
      draftSpecificationIds.has(specification.id) || specification.id === selectedSpecification.value?.id,
  )
}

function toDateTimeInput(value: string | null) {
  return value ? value.slice(0, 16) : null
}

function resetLineForm() {
  lineForm.line_no = nextProductionLineNo(draftLines.value)
  lineForm.item = 0
  lineForm.specification = null
  lineForm.warehouse = mainWarehouse.value?.id ?? 0
  lineForm.planned_quantity = "1.000"
  lineForm.sale_price = "0.000"
  lineForm.unit = null
  lineForm.status = "new"
  lineForm.notes = ""
}

async function searchProducts(value = "") {
  const preservedProducts = selectedDraftProducts()
  const response = await listItemsPage({
    pageSize: 50,
    search: value,
    ordering: "name",
    ...productListParams.value,
  })
  products.value = mergeUniqueById(response.results, preservedProducts)
}

async function searchSpecifications(value = "") {
  const preservedSpecifications = selectedDraftSpecifications()
  const response = await listSpecificationsPage({
    pageSize: 50,
    search: value,
    product: lineForm.item || undefined,
    isActive: true,
    ordering: "product__name",
  })
  specifications.value = mergeUniqueById(response.results, preservedSpecifications)
}

async function loadInitialData() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const [productRows, specificationRows, warehouseRows, tagRows, existingOrder] = await Promise.all([
      listItemsPage({ pageSize: 50, ordering: "name", ...productListParams.value }),
      listSpecificationsPage({ pageSize: 50, isActive: true, ordering: "product__name" }),
      listWarehouses(),
      listMicroelectronicsTags(),
      orderId.value ? getProductionOrder(orderId.value) : Promise.resolve(null),
    ])
    products.value = productRows.results
    specifications.value = specificationRows.results
    warehouses.value = warehouseRows
    microelectronicsTags.value = tagRows
    if (existingOrder) {
      orderForm.number = existingOrder.number
      orderForm.customer_order_number = existingOrder.customer_order_number
      orderForm.customer_name = existingOrder.customer_name
      orderForm.company = existingOrder.company
      orderForm.delivery = existingOrder.delivery
      orderForm.responsible = existingOrder.responsible
      orderForm.packaging = existingOrder.packaging
      orderForm.status = existingOrder.status
      orderForm.production_type = existingOrder.production_type
      orderForm.production_area = existingOrder.production_area
      orderForm.pcb_revision = existingOrder.pcb_revision
      orderForm.firmware_version = existingOrder.firmware_version
      orderForm.defect_notes = existingOrder.defect_notes
      orderForm.microelectronics_tags = [...existingOrder.microelectronics_tags]
      orderForm.planned_start_at = toDateTimeInput(existingOrder.planned_start_at)
      orderForm.planned_finish_at = toDateTimeInput(existingOrder.planned_finish_at)
      orderForm.notes = existingOrder.notes
      existingOrder.lines.forEach((line) => {
        addUniqueProduct({
          id: line.item,
          sku: line.item_sku,
          name: line.item_name,
          item_type: line.specification ? "product" : "material",
          produced_in_microelectronics: false,
          purchase_price: "0.00",
          minimum_stock_quantity: "0.000",
          minimum_production_quantity: "0.000",
          notes: "",
          category: 0,
          category_name: "",
          base_unit: line.unit ?? 0,
          base_unit_symbol: line.unit_symbol,
        })
      })
      draftLines.value = existingOrder.lines.map((line) => ({
        line_no: line.line_no,
        item: line.item,
        specification: line.specification,
        warehouse: line.warehouse,
        planned_quantity: line.planned_quantity,
        sale_price: line.sale_price,
        unit_cost: line.unit_cost,
        unit: line.unit,
        status: line.status,
        notes: line.notes,
      }))
      resetLineForm()
    } else {
      orderForm.number = defaultOrderNumber(0)
      resetLineForm()
    }
  } catch {
    errorMessage.value = "Не удалось загрузить данные заказа."
  } finally {
    isLoading.value = false
  }
}

function selectProduct(value: unknown) {
  const productId = normalizeOptionalId(value)
  lineForm.item = productId
  if (!productId) {
    lineForm.specification = null
    lineForm.unit = null
    return
  }
  applyProductionLineDefaults(lineForm, selectedProduct.value, specifications.value)
}

function addLine() {
  if (!canAddLine.value) return
  draftLines.value.push({
    line_no: lineForm.line_no,
    item: lineForm.item,
    specification: lineForm.specification,
    warehouse: isMicroelectronicsOrder.value ? (mainWarehouse.value?.id ?? lineForm.warehouse) : lineForm.warehouse,
    planned_quantity: lineForm.planned_quantity,
    sale_price: isMicroelectronicsOrder.value ? "0.000" : lineForm.sale_price,
    unit: lineForm.unit,
    status: lineForm.status,
    notes: lineForm.notes,
  })
  resetLineForm()
}

function removeLine(index: number) {
  if (!canDeleteProductionLines.value) return
  draftLines.value.splice(index, 1)
  resetLineForm()
}

function specificationForDraftLine(line: DraftLine) {
  return specifications.value.find((specification) => specification.id === line.specification)
}

function unitCostForDraftLine(line: DraftLine) {
  return line.unit_cost ? Number(line.unit_cost) : specificationUnitCost(specificationForDraftLine(line))
}

function profitabilityForDraftLine(line: DraftLine) {
  return profitabilityPercent(line.sale_price, unitCostForDraftLine(line))
}

function formatProfitability(value: number | null) {
  return value === null ? "-" : `${formatQuantity(value)} %`
}

function toLinePayload(line: DraftLine) {
  const { unit_cost, ...payload } = line
  if (!isMicroelectronicsOrder.value) return payload
  return {
    ...payload,
    warehouse: mainWarehouse.value?.id ?? payload.warehouse,
    sale_price: "0.000",
  }
}

async function saveOrder() {
  if (draftLines.value.length === 0) {
    errorMessage.value = "Добавьте хотя бы одну строку продукции."
    return
  }
  isSaving.value = true
  errorMessage.value = ""
  try {
    if (orderForm.production_type === "to_stock") {
      orderForm.customer_order_number = ""
      orderForm.customer_name = ""
    }
    if (isMicroelectronicsOrder.value) {
      orderForm.number = isEditMode.value ? orderForm.number : ""
      orderForm.production_type = "to_stock"
      orderForm.customer_order_number = ""
      orderForm.customer_name = ""
      if (!isEditMode.value) {
        orderForm.firmware_version = ""
        orderForm.defect_notes = ""
      }
    }
    const payload = {
      ...orderForm,
      lines: draftLines.value.map(toLinePayload),
    }
    const saved = orderId.value
      ? await updateProductionOrderWithLines(orderId.value, payload)
      : await createProductionOrderWithLines(payload)
    if (saved.production_area === "microelectronics") {
      router.push({ name: "dispatcher-microelectronics" })
      return
    }
    router.push(`/dispatcher/production/${saved.id}`)
  } catch {
    errorMessage.value = "Не удалось сохранить производственный заказ."
  } finally {
    isSaving.value = false
  }
}

watch(
  () => lineForm.item,
  async (itemId) => {
    if (!itemId) return
    await searchSpecifications("")
    applyProductionLineDefaults(lineForm, selectedProduct.value, specifications.value)
  },
)

onMounted(loadInitialData)
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <v-btn variant="text" prepend-icon="mdi-arrow-left" class="mb-1" @click="router.push(backRoute)">
          К списку
        </v-btn>
        <h1 class="page-title">{{ pageTitle }}</h1>
      </div>
      <v-btn color="primary" prepend-icon="mdi-content-save" :loading="isSaving" @click="saveOrder">
        {{ saveLabel }}
      </v-btn>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4" closable @click:close="errorMessage = ''">
      {{ errorMessage }}
    </v-alert>

    <v-card class="dense-table mb-4">
      <v-card-title>Шапка заказа</v-card-title>
      <v-card-text>
        <div
          v-if="!isMicroelectronicsOrder && orderForm.production_type === 'to_order'"
          class="production-order-header production-order-header--to-order"
        >
          <div class="order-header-grid order-header-grid--five">
            <div class="order-header-field production-type-field">
              <v-select v-model="orderForm.production_type" :items="productionTypeOptions" label="Тип производства" hide-details />
            </div>
            <div class="order-header-field">
              <v-select v-model="orderForm.company" :items="companyOptions" label="Компания" clearable hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.number" label="Номер" hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.customer_order_number" label="Заказ клиента" hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.customer_name" label="Клиент" hide-details />
            </div>
          </div>
          <div class="order-header-grid order-header-grid--five">
            <div class="order-header-field">
              <v-text-field v-model="orderForm.planned_start_at" label="План старт" type="datetime-local" hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.planned_finish_at" label="План финиш" type="datetime-local" hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.responsible" label="Ответственный" hide-details />
            </div>
            <div class="order-header-field">
              <v-select v-model="orderForm.delivery" :items="deliveryOptions" label="Доставка" clearable hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.packaging" label="Упаковка" hide-details />
            </div>
          </div>
          <div class="order-header-field">
            <v-textarea v-model="orderForm.notes" label="Заметки" rows="1" auto-grow hide-details />
          </div>
        </div>

        <div
          v-else-if="!isMicroelectronicsOrder"
          class="production-order-header production-order-header--to-stock-general"
        >
          <div class="order-header-grid order-header-grid--three">
            <div class="order-header-field production-type-field">
              <v-select v-model="orderForm.production_type" :items="productionTypeOptions" label="Тип производства" hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.number" label="Номер" hide-details />
            </div>
            <div class="order-header-field">
              <v-textarea v-model="orderForm.notes" label="Заметки" rows="1" auto-grow hide-details />
            </div>
          </div>
        </div>

        <div v-else class="production-order-header production-order-header--microelectronics">
          <div class="order-header-grid order-header-grid--five">
            <div class="order-header-field production-type-field">
              <v-select v-model="orderForm.production_type" :items="productionTypeOptions" label="Тип производства" disabled hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field :model-value="microelectronicsNumberDisplay" label="Номер" readonly hide-details />
            </div>
            <div class="order-header-field">
              <v-text-field v-model="orderForm.pcb_revision" label="Ревизия платы" hide-details />
            </div>
            <div class="order-header-field">
              <v-select v-model="orderForm.microelectronics_tags" :items="microelectronicsTagOptions" label="Теги" chips multiple hide-details />
            </div>
            <div class="order-header-field">
              <v-textarea v-model="orderForm.notes" label="Заметки" rows="1" auto-grow hide-details />
            </div>
          </div>
          <div v-if="showMicroelectronicsCreateMetadata" class="order-header-grid order-header-grid--two">
            <div class="order-header-field">
              <v-text-field v-model="orderForm.firmware_version" label="Версия прошивки" hide-details />
            </div>
            <div class="order-header-field">
              <v-textarea v-model="orderForm.defect_notes" label="Заметки по дефектам" rows="1" auto-grow hide-details />
            </div>
          </div>
        </div>
      </v-card-text>
    </v-card>

    <v-card class="dense-table">
      <v-card-title>Строки продукции</v-card-title>
      <v-card-text>
        <v-row align="center">
          <v-col cols="12" md="3">
            <v-autocomplete
              :model-value="emptyNumberToNull(lineForm.item)"
              :items="productOptions"
              label="Продукт"
              clearable
              hide-details
              @update:model-value="selectProduct"
              @update:search="searchProducts"
            />
          </v-col>
          <v-col cols="12" md="2">
            <v-autocomplete
              v-model="lineForm.specification"
              :items="specificationOptions"
              label="Спецификация"
              clearable
              hide-details
              :disabled="isMaterialLine"
              @update:search="searchSpecifications"
            />
          </v-col>
          <v-col v-if="!isMicroelectronicsOrder" cols="12" md="2"><v-select v-model="lineForm.warehouse" :items="warehouseOptions" label="Склад выпуска" hide-details /></v-col>
          <v-col cols="6" md="1"><v-text-field v-model="lineForm.planned_quantity" label="План" hide-details @focus="selectInputText" /></v-col>
          <v-col v-if="!isMicroelectronicsOrder" cols="6" md="1"><v-text-field v-model="lineForm.sale_price" label="Цена" type="number" min="0" step="0.001" hide-details @focus="selectInputText" /></v-col>
          <v-col cols="6" md="1"><v-text-field :model-value="selectedProduct?.base_unit_symbol || ''" label="Ед." readonly hide-details /></v-col>
          <v-col cols="12" md="1">
            <v-btn color="primary" icon="mdi-plus" :disabled="!canAddLine" :loading="isLoading" @click="addLine" />
          </v-col>
        </v-row>
        <v-alert v-if="lineForm.item && !isMaterialLine && !selectedSpecification" type="warning" variant="tonal" density="compact" class="mt-3">
          Для выбранного продукта нужна активная спецификация.
        </v-alert>
      </v-card-text>

      <v-table density="compact">
        <thead>
          <tr>
            <th>№</th>
            <th>Продукт</th>
            <th>Спецификация</th>
            <th v-if="!isMicroelectronicsOrder">Склад</th>
            <th class="text-right">План</th>
            <th v-if="!isMicroelectronicsOrder" class="text-right">Себестоимость</th>
            <th v-if="!isMicroelectronicsOrder" class="text-right">Цена</th>
            <th v-if="!isMicroelectronicsOrder" class="text-right">Рентабельность</th>
            <th>Ед.</th>
            <th class="table-actions text-right" aria-label="Действия"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(line, index) in draftLines" :key="`${line.line_no}-${line.item}`">
            <td>{{ line.line_no }}</td>
            <td>{{ products.find((item) => item.id === line.item)?.name }}</td>
            <td>{{ specifications.find((specification) => specification.id === line.specification)?.version }}</td>
            <td v-if="!isMicroelectronicsOrder">{{ warehouses.find((warehouse) => warehouse.id === line.warehouse)?.code }}</td>
            <td class="text-right">{{ formatQuantity(line.planned_quantity) }}</td>
            <td v-if="!isMicroelectronicsOrder" class="text-right">{{ formatMoney(unitCostForDraftLine(line)) }}</td>
            <td v-if="!isMicroelectronicsOrder" class="text-right">{{ formatMoney(line.sale_price) }}</td>
            <td v-if="!isMicroelectronicsOrder" class="text-right">{{ formatProfitability(profitabilityForDraftLine(line)) }}</td>
            <td>{{ products.find((item) => item.id === line.item)?.base_unit_symbol }}</td>
            <td class="table-actions text-right">
              <v-btn v-if="canDeleteProductionLines" icon="mdi-delete" size="small" color="error" variant="text" @click="removeLine(index)" />
            </td>
          </tr>
        </tbody>
      </v-table>
      <empty-state v-if="draftLines.length === 0" title="Строк пока нет" text="Добавьте продукцию, которую нужно произвести." />
    </v-card>
  </section>
</template>

<style scoped>
.production-order-header {
  display: grid;
  gap: 12px;
  width: 100%;
}

.order-header-grid {
  display: grid;
  gap: 12px;
  width: 100%;
}

.order-header-grid--five {
  grid-template-columns: repeat(5, minmax(0, 1fr));
}

.order-header-grid--three {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.order-header-grid--two {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.order-header-field {
  min-width: 0;
  width: 100%;
}

.production-type-field :deep(.v-field) {
  border: 1px solid rgba(var(--v-theme-primary), 0.32);
  background: rgba(var(--v-theme-primary), 0.08);
}

@media (max-width: 1279px) {
  .order-header-grid--five {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 959px) {
  .order-header-grid,
  .order-header-grid--five,
  .order-header-grid--three,
  .order-header-grid--two {
    grid-template-columns: 1fr;
  }
}
</style>
