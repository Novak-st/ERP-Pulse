<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue"

import {
  createWarehouse,
  deleteWarehouse,
  listWarehousesPage,
  updateWarehouse,
  type Warehouse,
  type WarehousePayload,
} from "@/api/warehouses"
import EmptyState from "@/components/EmptyState.vue"

const warehouses = ref<Warehouse[]>([])
const selected = ref<Warehouse | null>(null)
const isLoading = ref(false)
const errorMessage = ref("")
const search = ref("")
const page = ref(1)
const pageSize = ref(25)
const totalWarehouses = ref(0)
const ordering = ref("code")
const form = reactive<WarehousePayload>({ code: "", name: "" })

const pageSizeOptions = [25, 50, 100]
const sortOptions = [
  { title: "Код по возрастанию", value: "code" },
  { title: "Код по убыванию", value: "-code" },
  { title: "Название по возрастанию", value: "name" },
  { title: "Название по убыванию", value: "-name" },
]
const pageCount = computed(() => Math.max(1, Math.ceil(totalWarehouses.value / pageSize.value)))
const visibleRange = computed(() => {
  if (totalWarehouses.value === 0) return "0"
  const start = (page.value - 1) * pageSize.value + 1
  const end = Math.min(page.value * pageSize.value, totalWarehouses.value)
  return `${start}-${end}`
})

function resetForm() {
  selected.value = null
  form.code = ""
  form.name = ""
}

function editWarehouse(warehouse: Warehouse) {
  selected.value = warehouse
  form.code = warehouse.code
  form.name = warehouse.name
}

async function loadData() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const response = await listWarehousesPage({
      page: page.value,
      pageSize: pageSize.value,
      search: search.value,
      ordering: ordering.value,
    })
    warehouses.value = response.results
    totalWarehouses.value = response.count
  } catch {
    errorMessage.value = "Не удалось загрузить склады."
  } finally {
    isLoading.value = false
  }
}

function reloadFromFirstPage() {
  page.value = 1
  loadData()
}

function setPage(value: number) {
  page.value = value
  loadData()
}

function setPageSize(value: number) {
  pageSize.value = value
  reloadFromFirstPage()
}

async function saveWarehouse() {
  if (selected.value) {
    await updateWarehouse(selected.value.id, form)
  } else {
    await createWarehouse(form)
  }
  resetForm()
  await loadData()
}

async function removeWarehouse(warehouse: Warehouse) {
  await deleteWarehouse(warehouse.id)
  resetForm()
  await loadData()
}

onMounted(loadData)
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Склады</h1>
      </div>
      <v-btn color="primary" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadData">
        Обновить
      </v-btn>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
      {{ errorMessage }}
    </v-alert>

    <v-row>
      <v-col cols="12" lg="7">
        <v-card class="dense-table">
          <v-card-title class="list-title">
            <span>Список складов</span>
            <span class="list-count">{{ visibleRange }} из {{ totalWarehouses }}</span>
          </v-card-title>
          <v-card-text class="list-filters">
            <v-text-field v-model="search" density="compact" hide-details label="Поиск" prepend-inner-icon="mdi-magnify" @update:model-value="reloadFromFirstPage" />
            <v-select v-model="ordering" :items="sortOptions" density="compact" hide-details label="Сортировка" @update:model-value="reloadFromFirstPage" />
          </v-card-text>
          <v-table density="compact">
            <thead>
              <tr>
                <th>Код</th>
                <th>Название</th>
                <th class="table-actions text-right" aria-label="Действия"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="warehouse in warehouses" :key="warehouse.id" class="clickable-row" @click="editWarehouse(warehouse)">
                <td>{{ warehouse.code }}</td>
                <td>{{ warehouse.name }}</td>
                <td class="table-actions text-right" @click.stop>
                  <v-menu location="bottom end">
                    <template #activator="{ props }">
                      <v-btn
                        v-bind="props"
                        class="action-menu-button"
                        icon="mdi-dots-horizontal"
                        size="small"
                        variant="text"
                        aria-label="Действия склада"
                      />
                    </template>
                    <v-list density="compact">
                      <v-list-item prepend-icon="mdi-pencil-outline" title="Редактировать" @click="editWarehouse(warehouse)" />
                      <v-list-item
                        base-color="error"
                        prepend-icon="mdi-delete-outline"
                        title="Удалить"
                        @click="removeWarehouse(warehouse)"
                      />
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
          <empty-state v-if="!isLoading && warehouses.length === 0" title="Складов пока нет" />
        </v-card>
      </v-col>

      <v-col cols="12" lg="5">
        <v-card class="dense-table">
          <v-card-title>{{ selected ? "Карточка склада" : "Новый склад" }}</v-card-title>
          <v-card-text>
            <v-form @submit.prevent="saveWarehouse">
              <v-text-field v-model="form.code" label="Код" required />
              <v-text-field v-model="form.name" label="Название" required />
              <div class="d-flex ga-2">
                <v-btn color="primary" prepend-icon="mdi-content-save" type="submit">Сохранить</v-btn>
                <v-btn prepend-icon="mdi-plus" variant="tonal" @click="resetForm">Новый</v-btn>
              </div>
            </v-form>
          </v-card-text>
        </v-card>
      </v-col>
    </v-row>
  </section>
</template>

<style scoped>
.list-title,
.list-filters,
.list-pagination {
  display: flex;
  align-items: center;
  gap: 12px;
}

.list-title {
  justify-content: space-between;
}

.list-count {
  color: var(--erp-text-muted);
  font-size: 13px;
  font-weight: 500;
}

.list-filters {
  flex-wrap: wrap;
}

.list-filters > * {
  min-width: 180px;
  flex: 1 1 180px;
}

.list-pagination {
  border-top: 1px solid var(--erp-border-ui);
}
</style>
