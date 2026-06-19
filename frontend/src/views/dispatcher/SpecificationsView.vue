<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue"
import { useRoute } from "vue-router"

import {
  copySpecification,
  createSpecification,
  createSpecificationLine,
  deleteSpecification,
  deleteSpecificationFile,
  deleteSpecificationLine,
  listSpecificationFiles,
  listSpecificationsPage,
  updateSpecification,
  updateSpecificationLine,
  uploadSpecificationFiles,
  type Specification,
  type SpecificationLine,
  type SpecificationLinePayload,
  type SpecificationPayload,
} from "@/api/bom"
import { listItemsPage, type Item } from "@/api/catalog"
import {
  createRoutingStep,
  deleteRoutingStep,
  listOperations,
  listRoutingSteps,
  updateRoutingStep,
  type Operation,
  type RoutingStep,
  type RoutingStepPayload,
} from "@/api/operations"
import type { FileAttachment } from "@/api/purchasing"
import BusinessEventHistoryList from "@/components/BusinessEventHistoryList.vue"
import DetailDrawer from "@/components/DetailDrawer.vue"
import EmptyState from "@/components/EmptyState.vue"
import FileAttachmentList from "@/components/FileAttachmentList.vue"
import { emptyNumberToNull, numberOrNull, numberOrZero, selectInputText } from "@/utils/formInputs"
import { formatQuantity } from "@/utils/formatters"
import type { BusinessHistoryEvent } from "@/utils/history"
import { applyComponentDefaults, nextLineNo, specificationCode } from "./specificationFormState"

type DetailDrawerTab = "info" | "composition" | "files" | "history"

interface SpecificationDraftLine {
  component: number
  quantity: string
  unit: number
  component_type: string
  note: string
}

interface RoutingStepDraft {
  operation: number
  planned_minutes: number | null
}

const route = useRoute()
const specifications = ref<Specification[]>([])
const products = ref<Item[]>([])
const components = ref<Item[]>([])
const operations = ref<Operation[]>([])
const routingSteps = ref<RoutingStep[]>([])
const specificationFiles = ref<FileAttachment[]>([])
const selected = ref<Specification | null>(null)
const isDetailDrawerOpen = ref(false)
const detailDrawerTab = ref<DetailDrawerTab>("info")
const isSpecificationDialogOpen = ref(false)
const isEditingSpecification = ref(false)
const editingSpecificationId = ref<number | null>(null)
const isLoading = ref(false)
const isSaving = ref(false)
const isCopyingId = ref<number | null>(null)
const deletingFileIds = ref<number[]>([])
const specificationUploadFiles = ref<File[]>([])
const errorMessage = ref("")
const search = ref("")
const activeFilter = ref<boolean | null>(null)
const page = ref(1)
const pageSize = ref(25)
const totalSpecifications = ref(0)
const ordering = ref("product__name")
const lineQuantityDrafts = ref<Record<number, string>>({})
const stepMinutesDrafts = ref<Record<number, string>>({})
const appliedRoutePrefill = ref(false)

const specForm = reactive<SpecificationPayload>({
  code: "",
  product: 0,
  version: "v1",
  is_active: true,
  effective_from: null,
  effective_to: null,
})
const createLines = ref<SpecificationDraftLine[]>([emptyDraftLine()])
const createRoutingSteps = ref<RoutingStepDraft[]>([emptyDraftRoutingStep()])

const lineForm = reactive<SpecificationLinePayload>({
  specification: 0,
  line_no: 10,
  component: 0,
  quantity: "1.000",
  unit: 0,
  component_type: "material",
  note: "",
})
const routingStepForm = reactive<RoutingStepPayload>({
  specification: 0,
  step_no: 10,
  operation: 0,
  planned_minutes: null,
  is_active: true,
})

const activeOptions = [
  { title: "Все", value: null },
  { title: "Активные", value: true },
  { title: "Неактивные", value: false },
]
const sortOptions = [
  { title: "Название по возрастанию", value: "product__name" },
  { title: "Название по убыванию", value: "-product__name" },
  { title: "SKU по возрастанию", value: "product__sku" },
  { title: "SKU по убыванию", value: "-product__sku" },
  { title: "Версия по возрастанию", value: "version" },
  { title: "Версия по убыванию", value: "-version" },
]
const pageSizeOptions = [25, 50, 100]

const selectedProduct = computed(() => products.value.find((item) => item.id === specForm.product))
const selectedComponent = computed(() => components.value.find((item) => item.id === lineForm.component))
const pageCount = computed(() => Math.max(1, Math.ceil(totalSpecifications.value / pageSize.value)))
const visibleRange = computed(() => {
  if (totalSpecifications.value === 0) return "0"
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, totalSpecifications.value)
  return `${start}-${end}`
})
const productOptions = computed(() => products.value.map(toItemOption))
const componentOptions = computed(() => components.value.map(toItemOption))
const operationOptions = computed(() =>
  operations.value.map((operation) => ({
    title: `${operation.code} · ${operation.name}`,
    value: operation.id,
    subtitle: operation.department,
  })),
)
const nextLineLabel = computed(() => nextLineNo(selected.value))
const nextRoutingStepNo = computed(() => {
  if (routingSteps.value.length === 0) return 10
  return Math.max(...routingSteps.value.map((step) => step.step_no)) + 10
})
const specificationDialogTitle = computed(() =>
  isEditingSpecification.value ? "Редактирование спецификации" : "Новая спецификация",
)
const specificationDialogSubmitText = computed(() => (isEditingSpecification.value ? "Сохранить" : "Создать"))
const canSaveSpecificationDialog = computed(() => {
  if (!specForm.product || !specForm.version.trim()) return false
  if (isEditingSpecification.value) return true
  return createLines.value.every((line) => !line.component || Number(line.quantity) > 0)
})
const historyEvents = computed<BusinessHistoryEvent[]>(() => {
  if (!selected.value) return []
  const createdAt = selected.value.created_at ?? selected.value.updated_at ?? ""
  const events: BusinessHistoryEvent[] = [
    {
      id: `${selected.value.id}-created`,
      actorName: "Система",
      createdAt,
      summary: "Спецификация создана",
      detail: selected.value.code,
    },
  ]
  if (selected.value.updated_at && selected.value.updated_at !== createdAt) {
    events.push({
      id: `${selected.value.id}-updated`,
      actorName: "Система",
      createdAt: selected.value.updated_at,
      summary: "Спецификация обновлена",
      detail: selected.value.code,
    })
  }
  return events
})

function emptyDraftLine(): SpecificationDraftLine {
  return {
    component: 0,
    quantity: "1.000",
    unit: 0,
    component_type: "material",
    note: "",
  }
}

function emptyDraftRoutingStep(): RoutingStepDraft {
  return {
    operation: 0,
    planned_minutes: null,
  }
}

function toItemOption(item: Item) {
  return {
    title: `${item.name} · ${item.sku}`,
    value: item.id,
    subtitle: item.base_unit_symbol,
  }
}

function addUniqueItem(collection: Item[], item: Item) {
  if (!collection.some((row) => row.id === item.id)) collection.push(item)
}

function addSpecProductOption(specification: Specification) {
  if (products.value.some((item) => item.id === specification.product)) return
  products.value.push({
    id: specification.product,
    sku: specification.product_sku,
    name: specification.product_name,
    item_type: "product",
    produced_in_microelectronics: false,
    purchase_price: "0.00",
    minimum_stock_quantity: "0.000",
    minimum_production_quantity: "0.000",
    notes: "",
    category: 0,
    category_name: "",
    base_unit: 0,
    base_unit_symbol: "",
  })
}

function resetLineForm() {
  lineForm.specification = selected.value?.id ?? 0
  lineForm.line_no = nextLineNo(selected.value)
  lineForm.component = 0
  lineForm.quantity = "1.000"
  lineForm.unit = 0
  lineForm.component_type = "material"
  lineForm.note = ""
}

function resetRoutingStepForm() {
  routingStepForm.specification = selected.value?.id ?? 0
  routingStepForm.step_no = nextRoutingStepNo.value
  routingStepForm.operation = 0
  routingStepForm.planned_minutes = null
  routingStepForm.is_active = true
}

function fillSpecForm(specification: Specification) {
  addSpecProductOption(specification)
  specForm.code = specification.code
  specForm.product = specification.product
  specForm.version = specification.version
  specForm.is_active = specification.is_active
  specForm.effective_from = specification.effective_from
  specForm.effective_to = specification.effective_to
}

function resetSpecForm() {
  specForm.code = ""
  specForm.product = 0
  specForm.version = "v1"
  specForm.is_active = true
  specForm.effective_from = null
  specForm.effective_to = null
  createLines.value = [emptyDraftLine()]
  createRoutingSteps.value = [emptyDraftRoutingStep()]
}

async function searchProducts(value = "") {
  const current = selectedProduct.value
  const productRows = await listItemsPage({
    pageSize: 50,
    search: value,
    ordering: "name",
  })
  products.value = productRows.results.filter((item) => item.item_type !== "material")
  if (current) addUniqueItem(products.value, current)
  if (selected.value) addSpecProductOption(selected.value)
}

async function searchComponents(value = "") {
  const current = selectedComponent.value
  const componentRows = await listItemsPage({
    pageSize: 50,
    search: value,
    ordering: "name",
  })
  components.value = componentRows.results
  if (current) addUniqueItem(components.value, current)
}

async function loadData() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const [specRows, productRows, componentRows, operationRows] = await Promise.all([
      listSpecificationsPage({
        page: page.value,
        pageSize: pageSize.value,
        search: search.value,
        isActive: activeFilter.value,
        ordering: ordering.value,
      }),
      listItemsPage({ pageSize: 50, ordering: "name" }),
      listItemsPage({ pageSize: 50, ordering: "name" }),
      listOperations(),
    ])
    specifications.value = specRows.results
    totalSpecifications.value = specRows.count
    products.value = productRows.results.filter((item) => item.item_type !== "material")
    components.value = componentRows.results
    operations.value = operationRows
    specifications.value.forEach(addSpecProductOption)
    applyRoutePrefill()

    if (selected.value) {
      const refreshed = specifications.value.find((specification) => specification.id === selected.value?.id)
      if (refreshed) await setSelectedSpecification(refreshed)
    }
  } catch {
    errorMessage.value = "Не удалось загрузить спецификации."
  } finally {
    isLoading.value = false
  }
}

async function setSelectedSpecification(specification: Specification) {
  selected.value = specification
  fillSpecForm(specification)
  lineQuantityDrafts.value = {}
  stepMinutesDrafts.value = {}
  resetLineForm()
  await Promise.all([loadRoutingSteps(specification.id), loadSpecificationFiles(specification.id)])
}

async function selectSpecification(specification: Specification) {
  detailDrawerTab.value = "info"
  specificationUploadFiles.value = []
  deletingFileIds.value = []
  isDetailDrawerOpen.value = true
  await setSelectedSpecification(specification)
}

function closeDetailDrawer() {
  isDetailDrawerOpen.value = false
  selected.value = null
  detailDrawerTab.value = "info"
  routingSteps.value = []
  specificationFiles.value = []
  specificationUploadFiles.value = []
  deletingFileIds.value = []
}

async function loadRoutingSteps(specificationId: number) {
  routingSteps.value = await listRoutingSteps(specificationId)
  resetRoutingStepForm()
}

async function loadSpecificationFiles(specificationId: number) {
  specificationFiles.value = await listSpecificationFiles(specificationId)
}

function applyRoutePrefill() {
  const productId = Number(route.query.product)
  if (appliedRoutePrefill.value || route.query.mode !== "create" || !productId) return
  appliedRoutePrefill.value = true
  if (!products.value.some((item) => item.id === productId)) {
    products.value.push({
      id: productId,
      sku: String(route.query.productSku || ""),
      name: String(route.query.productName || "Новая номенклатура"),
      item_type: String(route.query.productType || "product") as Item["item_type"],
      produced_in_microelectronics: false,
      purchase_price: "0.00",
      minimum_stock_quantity: "0.000",
      minimum_production_quantity: "0.000",
      notes: "",
      category: 0,
      category_name: "",
      base_unit: 0,
      base_unit_symbol: "",
    })
  }
  openNewSpecification()
  specForm.product = productId
}

function reloadFromFirstPage() {
  page.value = 1
  void loadData()
}

function setPage(value: number) {
  page.value = value
  void loadData()
}

function setPageSize(value: number) {
  pageSize.value = value
  reloadFromFirstPage()
}

function openNewSpecification() {
  isEditingSpecification.value = false
  editingSpecificationId.value = null
  resetSpecForm()
  isSpecificationDialogOpen.value = true
}

function openEditDialog(specification: Specification) {
  isEditingSpecification.value = true
  editingSpecificationId.value = specification.id
  fillSpecForm(specification)
  createLines.value = []
  createRoutingSteps.value = []
  isSpecificationDialogOpen.value = true
}

function closeSpecificationDialog() {
  if (isSaving.value) return
  isSpecificationDialogOpen.value = false
  isEditingSpecification.value = false
  editingSpecificationId.value = null
  resetSpecForm()
}

function addCreateLine() {
  createLines.value.push(emptyDraftLine())
}

function removeCreateLine(index: number) {
  if (createLines.value.length === 1) return
  createLines.value.splice(index, 1)
}

function addCreateRoutingStep() {
  createRoutingSteps.value.push(emptyDraftRoutingStep())
}

function removeCreateRoutingStep(index: number) {
  if (createRoutingSteps.value.length === 1) return
  createRoutingSteps.value.splice(index, 1)
}

function selectCreateComponent(line: SpecificationDraftLine, componentId: number) {
  line.component = componentId
  const component = components.value.find((item) => item.id === componentId)
  if (!component) {
    line.unit = 0
    line.component_type = "material"
    return
  }
  applyComponentDefaults(line as SpecificationLinePayload, component)
}

function selectedDraftLineComponent(line: SpecificationDraftLine) {
  return components.value.find((item) => item.id === line.component)
}

function buildSpecificationPayload() {
  return {
    ...specForm,
    code: editingSpecificationId.value ? specForm.code : specificationCode(selectedProduct.value, specForm.version),
  }
}

async function submitSpecificationDialog() {
  if (!canSaveSpecificationDialog.value) return
  isSaving.value = true
  try {
    const payload = buildSpecificationPayload()
    const saved =
      isEditingSpecification.value && editingSpecificationId.value
        ? await updateSpecification(editingSpecificationId.value, payload)
        : await createSpecification(payload)

    if (!isEditingSpecification.value) {
      await Promise.all([
        ...createLines.value
          .filter((line) => line.component)
          .map((line, index) =>
            createSpecificationLine({
              specification: saved.id,
              line_no: (index + 1) * 10,
              component: line.component,
              quantity: line.quantity,
              unit: line.unit,
              component_type: line.component_type,
              note: line.note,
            }),
          ),
        ...createRoutingSteps.value
          .filter((step) => step.operation)
          .map((step, index) =>
            createRoutingStep({
              specification: saved.id,
              step_no: (index + 1) * 10,
              operation: step.operation,
              planned_minutes: numberOrNull(step.planned_minutes),
              is_active: true,
            }),
          ),
      ])
    }

    isSpecificationDialogOpen.value = false
    isEditingSpecification.value = false
    editingSpecificationId.value = null
    resetSpecForm()
    await loadData()
    const refreshed = specifications.value.find((specification) => specification.id === saved.id) ?? saved
    await selectSpecification(refreshed)
  } catch {
    errorMessage.value = isEditingSpecification.value
      ? "Не удалось сохранить спецификацию."
      : "Не удалось создать спецификацию."
  } finally {
    isSaving.value = false
  }
}

async function removeSpecification(specification: Specification) {
  await deleteSpecification(specification.id)
  if (selected.value?.id === specification.id) closeDetailDrawer()
  await loadData()
}

async function copySpec(specification: Specification) {
  isCopyingId.value = specification.id
  try {
    const copied = await copySpecification(specification.id)
    await loadData()
    await selectSpecification(copied)
  } catch {
    errorMessage.value = "Не удалось скопировать спецификацию."
  } finally {
    isCopyingId.value = null
  }
}

function selectComponent(componentId: number) {
  lineForm.component = componentId
  const component = components.value.find((item) => item.id === componentId)
  if (!component) {
    lineForm.unit = 0
    lineForm.component_type = "material"
    return
  }
  applyComponentDefaults(lineForm, component)
}

async function addLine() {
  if (!selected.value || !lineForm.component) return
  lineForm.line_no = nextLineNo(selected.value)
  await createSpecificationLine({ ...lineForm, specification: selected.value.id })
  resetLineForm()
  await loadData()
}

function editableQuantityValue(value: string | number | null | undefined) {
  return formatQuantity(value, "").replace(",", ".")
}

function lineQuantityValue(line: SpecificationLine) {
  return lineQuantityDrafts.value[line.id] ?? editableQuantityValue(line.quantity)
}

function areQuantityValuesEqual(nextValue: string, currentValue: string) {
  return Number(nextValue) === Number(currentValue)
}

function setLineQuantityDraft(line: SpecificationLine, value: unknown) {
  lineQuantityDrafts.value = {
    ...lineQuantityDrafts.value,
    [line.id]: String(value ?? ""),
  }
}

async function saveLineQuantity(line: SpecificationLine) {
  const quantity = lineQuantityValue(line).trim()
  if (!quantity || areQuantityValuesEqual(quantity, line.quantity)) return

  await updateSpecificationLine(line.id, {
    specification: line.specification,
    line_no: line.line_no,
    component: line.component,
    quantity,
    unit: line.unit,
    component_type: line.component_type,
    note: line.note,
  })

  const { [line.id]: _saved, ...rest } = lineQuantityDrafts.value
  lineQuantityDrafts.value = rest
  await loadData()
}

async function removeLine(line: SpecificationLine) {
  await deleteSpecificationLine(line.id)
  await loadData()
}

async function addRoutingStep() {
  if (!selected.value || !routingStepForm.operation) return
  await createRoutingStep({
    ...routingStepForm,
    specification: selected.value.id,
    planned_minutes: numberOrNull(routingStepForm.planned_minutes),
  })
  await loadRoutingSteps(selected.value.id)
}

function stepMinutesValue(step: RoutingStep) {
  return stepMinutesDrafts.value[step.id] ?? step.planned_minutes ?? ""
}

function setStepMinutesDraft(step: RoutingStep, value: unknown) {
  stepMinutesDrafts.value = {
    ...stepMinutesDrafts.value,
    [step.id]: String(value ?? ""),
  }
}

async function saveStepMinutes(step: RoutingStep) {
  const planned_minutes = numberOrNull(stepMinutesValue(step))
  if (planned_minutes === step.planned_minutes) return

  await updateRoutingStep(step.id, {
    specification: step.specification,
    step_no: step.step_no,
    operation: step.operation,
    planned_minutes,
    is_active: step.is_active,
  })

  const { [step.id]: _saved, ...rest } = stepMinutesDrafts.value
  stepMinutesDrafts.value = rest
  if (selected.value) await loadRoutingSteps(selected.value.id)
}

async function removeRoutingStep(step: RoutingStep) {
  await deleteRoutingStep(step.id)
  if (selected.value) await loadRoutingSteps(selected.value.id)
}

async function submitSpecificationFiles() {
  if (!selected.value || !specificationUploadFiles.value.length) return
  await uploadSpecificationFiles(selected.value.id, specificationUploadFiles.value)
  specificationUploadFiles.value = []
  await loadSpecificationFiles(selected.value.id)
}

async function deleteSelectedSpecificationFile(file: FileAttachment) {
  if (!selected.value) return
  deletingFileIds.value = [...deletingFileIds.value, file.id]
  try {
    await deleteSpecificationFile(selected.value.id, file.id)
    await loadSpecificationFiles(selected.value.id)
  } finally {
    deletingFileIds.value = deletingFileIds.value.filter((id) => id !== file.id)
  }
}

function formatDate(value: string | null) {
  if (!value) return "-"
  return new Date(value).toLocaleDateString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
  })
}

onMounted(loadData)
</script>

<template>
  <section class="page-wrap specifications-page">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Спецификации продуктов</h1>
      </div>
      <div class="toolbar-actions">
        <v-btn color="primary" prepend-icon="mdi-plus" @click="openNewSpecification">
          Новая спецификация
        </v-btn>
        <v-btn prepend-icon="mdi-refresh" variant="tonal" :loading="isLoading" @click="loadData">
          Обновить
        </v-btn>
      </div>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
      {{ errorMessage }}
    </v-alert>

    <v-card class="dense-table">
      <v-card-title class="list-title">
        <span>Список спецификаций</span>
        <span class="list-count">{{ visibleRange }} из {{ totalSpecifications }}</span>
      </v-card-title>
      <v-card-text class="list-filters">
        <v-text-field
          v-model="search"
          density="compact"
          hide-details
          label="Поиск"
          prepend-inner-icon="mdi-magnify"
          @update:model-value="reloadFromFirstPage"
        />
        <v-select
          v-model="activeFilter"
          :items="activeOptions"
          density="compact"
          hide-details
          label="Активность"
          @update:model-value="reloadFromFirstPage"
        />
        <v-select
          v-model="ordering"
          :items="sortOptions"
          density="compact"
          hide-details
          label="Сортировка"
          @update:model-value="reloadFromFirstPage"
        />
      </v-card-text>

      <v-table density="compact">
        <thead>
          <tr>
            <th class="sku-col">SKU</th>
            <th>Название продукта</th>
            <th>Название спецификации</th>
            <th class="version-col">Версия</th>
            <th class="active-col">Активность</th>
            <th class="composition-state-col">Состав</th>
            <th class="table-actions actions-col text-right" aria-label="Действия"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="specification in specifications" :key="specification.id" class="clickable-row" @click="selectSpecification(specification)">
            <td class="sku-col">{{ specification.product_sku }}</td>
            <td>{{ specification.product_name }}</td>
            <td>{{ specification.code }}</td>
            <td class="version-col">{{ specification.version }}</td>
            <td class="active-col">
              <v-chip :color="specification.is_active ? 'success' : 'grey'" size="small" variant="tonal">
                {{ specification.is_active ? "Активна" : "Неактивна" }}
              </v-chip>
            </td>
            <td class="composition-state-col">
              <v-chip :color="specification.has_materials ? 'success' : 'error'" size="small" variant="tonal">
                {{ specification.has_materials ? "Есть материал" : "Пустая" }}
              </v-chip>
            </td>
            <td class="table-actions actions-col text-right" @click.stop>
              <v-menu location="bottom end">
                <template #activator="{ props }">
                  <v-btn
                    v-bind="props"
                    class="action-menu-button"
                    icon="mdi-dots-horizontal"
                    size="small"
                    variant="text"
                    aria-label="Действия спецификации"
                  />
                </template>
                <v-list density="compact">
                  <v-list-item prepend-icon="mdi-pencil-outline" title="Редактировать" @click="openEditDialog(specification)" />
                  <v-list-item
                    prepend-icon="mdi-content-copy"
                    title="Копировать"
                    :disabled="isCopyingId === specification.id"
                    @click="copySpec(specification)"
                  />
                  <v-list-item
                    base-color="error"
                    prepend-icon="mdi-delete-outline"
                    title="Удалить"
                    @click="removeSpecification(specification)"
                  />
                </v-list>
              </v-menu>
            </td>
          </tr>
        </tbody>
      </v-table>

      <v-card-actions class="list-pagination">
        <v-select
          :model-value="pageSize"
          :items="pageSizeOptions"
          density="compact"
          hide-details
          label="Строк"
          max-width="110"
          @update:model-value="setPageSize(Number($event))"
        />
        <v-spacer />
        <v-pagination :model-value="page" :length="pageCount" :total-visible="5" density="compact" @update:model-value="setPage" />
      </v-card-actions>
      <empty-state v-if="!isLoading && specifications.length === 0" title="Спецификаций пока нет" />
    </v-card>

    <DetailDrawer
      v-if="selected"
      v-model="isDetailDrawerOpen"
      eyebrow="Спецификация"
      :title="selected.product_name"
      :subtitle="selected.code"
      width="920"
      @close="closeDetailDrawer"
    >
      <template #meta>
        <v-chip size="small" variant="tonal">{{ selected.product_sku }}</v-chip>
        <v-chip size="small" variant="tonal">Версия {{ selected.version }}</v-chip>
        <v-chip :color="selected.is_active ? 'success' : 'grey'" size="small" variant="tonal">
          {{ selected.is_active ? "Активна" : "Неактивна" }}
        </v-chip>
        <v-chip :color="selected.has_materials ? 'success' : 'error'" size="small" variant="tonal">
          {{ selected.has_materials ? "Есть материал" : "Пустая" }}
        </v-chip>
      </template>
      <template #actions>
        <v-btn prepend-icon="mdi-pencil" variant="tonal" @click="openEditDialog(selected)">
          Редактировать
        </v-btn>
      </template>
      <template #tabs>
        <v-tabs v-model="detailDrawerTab" density="compact">
          <v-tab value="info">Информация</v-tab>
          <v-tab value="composition">Состав</v-tab>
          <v-tab value="files">Файлы</v-tab>
          <v-tab value="history">История</v-tab>
        </v-tabs>
      </template>

      <v-window v-model="detailDrawerTab" class="specification-detail-window">
        <v-window-item value="info">
          <div class="drawer-info-grid">
            <div>
              <span>SKU</span>
              <strong>{{ selected.product_sku }}</strong>
            </div>
            <div>
              <span>Продукт</span>
              <strong>{{ selected.product_name }}</strong>
            </div>
            <div>
              <span>Спецификация</span>
              <strong>{{ selected.code }}</strong>
            </div>
            <div>
              <span>Версия</span>
              <strong>{{ selected.version }}</strong>
            </div>
            <div>
              <span>Дата начала</span>
              <strong>{{ formatDate(selected.effective_from) }}</strong>
            </div>
            <div>
              <span>Дата окончания</span>
              <strong>{{ formatDate(selected.effective_to) }}</strong>
            </div>
          </div>
          <div class="drawer-danger-zone">
            <div>
              <span>Удаление</span>
              <p>Удаляет спецификацию вместе со строками состава, маршрутом и файлами.</p>
            </div>
            <v-btn color="error" prepend-icon="mdi-delete-outline" variant="tonal" @click="removeSpecification(selected)">
              Удалить спецификацию
            </v-btn>
          </div>
        </v-window-item>

        <v-window-item value="composition">
          <div class="composition-tab">
            <section class="panel-section">
              <div class="section-title-row">
                <h3>Строки состава</h3>
                <span>Следующая строка: {{ nextLineLabel }}</span>
              </div>
              <div class="add-line-grid composition-add-grid">
                <v-autocomplete
                  :model-value="emptyNumberToNull(lineForm.component)"
                  :items="componentOptions"
                  density="compact"
                  label="Компонент"
                  clearable
                  hide-details
                  @update:model-value="selectComponent(numberOrZero($event))"
                  @update:search="searchComponents"
                />
                <v-text-field v-model="lineForm.quantity" density="compact" label="Кол-во" hide-details @focus="selectInputText" />
                <v-text-field :model-value="selectedComponent?.base_unit_symbol || ''" density="compact" label="Ед." readonly hide-details />
                <v-btn color="primary" prepend-icon="mdi-plus" :disabled="!lineForm.component" @click="addLine">
                  Добавить
                </v-btn>
              </div>
              <v-table class="composition-lines-table" density="compact">
                <colgroup>
                  <col class="line-no-col" />
                  <col class="component-col" />
                  <col class="quantity-col" />
                  <col class="unit-col" />
                  <col class="actions-col" />
                </colgroup>
                <thead>
                  <tr>
                    <th class="line-no-col">№</th>
                    <th>Компонент</th>
                    <th class="text-right quantity-col">Кол-во</th>
                    <th class="unit-col">Ед.</th>
                    <th class="table-actions text-right actions-col" aria-label="Действия"></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="line in selected.lines" :key="line.id">
                    <td>{{ line.line_no }}</td>
                    <td>
                      <span class="one-line" :title="`${line.component_name} · ${line.component_sku}`">
                        {{ line.component_name }} · {{ line.component_sku }}
                      </span>
                    </td>
                    <td class="text-right">
                      <v-text-field
                        :model-value="lineQuantityValue(line)"
                        density="compact"
                        hide-details
                        type="number"
                        step="0.001"
                        class="line-quantity-input"
                        @focus="selectInputText"
                        @update:model-value="setLineQuantityDraft(line, $event)"
                        @blur="saveLineQuantity(line)"
                        @keydown.enter="saveLineQuantity(line)"
                      />
                    </td>
                    <td>{{ line.unit_symbol }}</td>
                    <td class="table-actions text-right">
                      <v-btn icon="mdi-delete-outline" size="small" variant="text" color="error" aria-label="Удалить строку состава" @click="removeLine(line)" />
                    </td>
                  </tr>
                </tbody>
              </v-table>
              <empty-state v-if="selected.lines.length === 0" title="Строк состава пока нет" />
            </section>

            <section class="panel-section">
              <div class="section-title-row">
                <h3>Операции маршрута</h3>
                <span>Следующий шаг: {{ nextRoutingStepNo }}</span>
              </div>
              <div class="add-line-grid routing-add-grid">
                <v-autocomplete
                  :model-value="emptyNumberToNull(routingStepForm.operation)"
                  :items="operationOptions"
                  density="compact"
                  label="Операция"
                  clearable
                  hide-details
                  @update:model-value="routingStepForm.operation = numberOrZero($event)"
                />
                <v-text-field
                  :model-value="routingStepForm.planned_minutes ?? ''"
                  density="compact"
                  label="Минуты"
                  type="number"
                  min="0"
                  hide-details
                  @focus="selectInputText"
                  @update:model-value="routingStepForm.planned_minutes = numberOrNull($event)"
                />
                <v-btn color="primary" prepend-icon="mdi-plus" :disabled="!routingStepForm.operation" @click="addRoutingStep">
                  Добавить
                </v-btn>
              </div>
              <v-table class="routing-steps-table" density="compact">
                <colgroup>
                  <col class="line-no-col" />
                  <col class="operation-col" />
                  <col class="department-col" />
                  <col class="quantity-col" />
                  <col class="actions-col" />
                </colgroup>
                <thead>
                  <tr>
                    <th class="line-no-col">№</th>
                    <th>Операция</th>
                    <th>Участок</th>
                    <th class="text-right quantity-col">Минуты</th>
                    <th class="table-actions text-right actions-col" aria-label="Действия"></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="step in routingSteps" :key="step.id">
                    <td>{{ step.step_no }}</td>
                    <td>
                      <span class="one-line" :title="`${step.operation_name} · ${step.operation_code}`">
                        {{ step.operation_name }} · {{ step.operation_code }}
                      </span>
                    </td>
                    <td>{{ step.department || "-" }}</td>
                    <td class="text-right">
                      <v-text-field
                        :model-value="stepMinutesValue(step)"
                        density="compact"
                        hide-details
                        type="number"
                        min="0"
                        class="line-quantity-input"
                        @focus="selectInputText"
                        @update:model-value="setStepMinutesDraft(step, $event)"
                        @blur="saveStepMinutes(step)"
                        @keydown.enter="saveStepMinutes(step)"
                      />
                    </td>
                    <td class="table-actions text-right">
                      <v-btn icon="mdi-delete-outline" size="small" variant="text" color="error" aria-label="Удалить операцию маршрута" @click="removeRoutingStep(step)" />
                    </td>
                  </tr>
                </tbody>
              </v-table>
              <empty-state v-if="routingSteps.length === 0" title="Операций пока нет" />
            </section>
          </div>
        </v-window-item>

        <v-window-item value="files">
          <div class="panel-section files-section">
            <h3>Файлы спецификации</h3>
            <FileAttachmentList
              :deleting-ids="deletingFileIds"
              empty-text="Файлы к спецификации не прикреплены."
              :files="specificationFiles"
              @delete="deleteSelectedSpecificationFile"
            />
            <v-file-input v-model="specificationUploadFiles" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы спецификации" />
            <v-btn variant="tonal" prepend-icon="mdi-upload-outline" :disabled="!specificationUploadFiles.length" @click="submitSpecificationFiles">
              Загрузить
            </v-btn>
          </div>
        </v-window-item>

        <v-window-item value="history">
          <div class="history-tab">
            <BusinessEventHistoryList v-if="historyEvents.length" :events="historyEvents" />
            <v-alert v-else type="info" variant="tonal">История пока пуста.</v-alert>
          </div>
        </v-window-item>
      </v-window>
    </DetailDrawer>

    <v-dialog v-model="isSpecificationDialogOpen" max-width="1040">
      <v-card>
        <v-card-title>{{ specificationDialogTitle }}</v-card-title>
        <v-card-text>
          <v-row>
            <v-col cols="12" md="7">
              <v-autocomplete
                :model-value="emptyNumberToNull(specForm.product)"
                :items="productOptions"
                label="Продукт"
                required
                clearable
                @update:model-value="specForm.product = numberOrZero($event)"
                @update:search="searchProducts"
              />
            </v-col>
            <v-col cols="12" md="3">
              <v-text-field v-model="specForm.version" label="Версия" required />
            </v-col>
            <v-col cols="12" md="2">
              <v-switch v-model="specForm.is_active" color="primary" label="Активна" hide-details />
            </v-col>
            <v-col cols="12" md="6">
              <v-text-field v-model="specForm.effective_from" label="Дата начала" type="date" clearable />
            </v-col>
            <v-col cols="12" md="6">
              <v-text-field v-model="specForm.effective_to" label="Дата окончания" type="date" clearable />
            </v-col>
          </v-row>

          <template v-if="!isEditingSpecification">
            <div class="dialog-section-title">Строки состава</div>
            <div class="dialog-lines">
              <div v-for="(line, index) in createLines" :key="index" class="dialog-line-row composition-dialog-row">
                <v-autocomplete
                  :model-value="emptyNumberToNull(line.component)"
                  :items="componentOptions"
                  density="compact"
                  hide-details
                  label="Компонент"
                  clearable
                  @update:model-value="selectCreateComponent(line, numberOrZero($event))"
                  @update:search="searchComponents"
                />
                <v-text-field v-model="line.quantity" density="compact" hide-details label="Кол-во" @focus="selectInputText" />
                <v-text-field :model-value="selectedDraftLineComponent(line)?.base_unit_symbol || ''" density="compact" hide-details label="Ед." readonly />
                <v-text-field v-model="line.note" density="compact" hide-details label="Примечание" />
                <v-btn icon="mdi-delete-outline" variant="text" :disabled="createLines.length === 1" @click="removeCreateLine(index)" />
              </div>
            </div>
            <v-btn variant="tonal" prepend-icon="mdi-plus" class="mt-3" @click="addCreateLine">
              Добавить строку
            </v-btn>

            <div class="dialog-section-title mt-5">Операции маршрута</div>
            <div class="dialog-lines">
              <div v-for="(step, index) in createRoutingSteps" :key="index" class="dialog-line-row routing-dialog-row">
                <v-autocomplete
                  :model-value="emptyNumberToNull(step.operation)"
                  :items="operationOptions"
                  density="compact"
                  hide-details
                  label="Операция"
                  clearable
                  @update:model-value="step.operation = numberOrZero($event)"
                />
                <v-text-field
                  :model-value="step.planned_minutes ?? ''"
                  density="compact"
                  hide-details
                  label="Минуты"
                  type="number"
                  min="0"
                  @focus="selectInputText"
                  @update:model-value="step.planned_minutes = numberOrNull($event)"
                />
                <v-btn icon="mdi-delete-outline" variant="text" :disabled="createRoutingSteps.length === 1" @click="removeCreateRoutingStep(index)" />
              </div>
            </div>
            <v-btn variant="tonal" prepend-icon="mdi-plus" class="mt-3" @click="addCreateRoutingStep">
              Добавить операцию
            </v-btn>
          </template>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="closeSpecificationDialog">Отмена</v-btn>
          <v-btn color="primary" :loading="isSaving" :disabled="!canSaveSpecificationDialog" @click="submitSpecificationDialog">
            {{ specificationDialogSubmitText }}
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.toolbar-actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.list-title {
  align-items: center;
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.list-count {
  color: var(--erp-muted);
  font-size: 13px;
  font-weight: 500;
}

.list-filters,
.list-pagination {
  align-items: center;
  display: flex;
  gap: 12px;
}

.list-filters {
  flex-wrap: wrap;
}

.list-filters > * {
  flex: 1 1 180px;
  min-width: 180px;
}

.list-pagination {
  border-top: 1px solid var(--erp-border);
}

.sku-col {
  width: 140px;
}

.version-col {
  width: 92px;
}

.active-col {
  width: 126px;
}

.composition-state-col {
  width: 126px;
}

.actions-col {
  width: 48px;
}

.specification-detail-window,
.composition-tab,
.files-section,
.history-tab {
  min-width: 0;
}

.composition-tab {
  display: grid;
  gap: 18px;
}

.panel-section {
  border-top: 1px solid var(--erp-border);
  display: grid;
  gap: 12px;
  padding-top: 14px;
}

.specification-detail-window .panel-section:first-child {
  border-top: 0;
  padding-top: 0;
}

.panel-section h3,
.dialog-section-title {
  color: var(--erp-text-soft);
  font-size: 14px;
  font-weight: 700;
  margin: 0;
}

.section-title-row {
  align-items: center;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.section-title-row span {
  color: var(--erp-muted);
  font-size: 12px;
}

.add-line-grid {
  align-items: center;
  display: grid;
  gap: 8px;
  min-width: 0;
}

.add-line-grid > * {
  min-width: 0;
}

.composition-add-grid {
  grid-template-columns: minmax(0, 1fr) 96px 72px auto;
}

.routing-add-grid {
  grid-template-columns: minmax(0, 1fr) 104px auto;
}

.one-line {
  display: block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.line-no-col {
  width: 48px;
}

.component-col,
.operation-col {
  width: auto;
}

.department-col {
  width: 112px;
}

.quantity-col {
  width: 90px;
}

.unit-col {
  width: 52px;
}

.composition-lines-table,
.routing-steps-table {
  min-width: 0;
}

.composition-lines-table :deep(.v-table__wrapper),
.routing-steps-table :deep(.v-table__wrapper) {
  overflow-x: hidden;
}

.composition-lines-table :deep(table),
.routing-steps-table :deep(table) {
  min-width: 0;
  table-layout: fixed;
  width: 100%;
}

.composition-lines-table :deep(th),
.composition-lines-table :deep(td),
.routing-steps-table :deep(th),
.routing-steps-table :deep(td) {
  overflow: hidden;
  padding-left: 6px !important;
  padding-right: 6px !important;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.line-quantity-input {
  margin-left: auto;
  max-width: 70px;
  min-width: 0;
  width: 70px;
}

.line-quantity-input :deep(input) {
  min-width: 0;
  padding-left: 6px;
  padding-right: 6px;
  text-align: right;
}

.files-section {
  border-top: 0;
  padding-top: 0;
}

.dialog-section-title {
  margin-top: 12px;
}

.dialog-lines {
  display: grid;
  gap: 8px;
  margin-top: 8px;
}

.dialog-line-row {
  align-items: center;
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  display: grid;
  gap: 8px;
  padding: 10px;
}

.composition-dialog-row {
  grid-template-columns: minmax(220px, 1fr) 110px 90px minmax(160px, 0.8fr) 40px;
}

.routing-dialog-row {
  grid-template-columns: minmax(260px, 1fr) 130px 40px;
}

@media (max-width: 780px) {
  .composition-add-grid {
    grid-template-columns: minmax(0, 1fr) 88px 64px;
  }

  .composition-add-grid .v-btn {
    grid-column: 1 / -1;
    justify-self: start;
  }

  .routing-add-grid {
    grid-template-columns: minmax(0, 1fr) 96px;
  }

  .routing-add-grid .v-btn {
    grid-column: 1 / -1;
    justify-self: start;
  }
}

@media (max-width: 900px) {
  .composition-dialog-row,
  .routing-dialog-row {
    grid-template-columns: 1fr;
  }

  .section-title-row,
  .list-title,
  .list-filters,
  .list-pagination {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
