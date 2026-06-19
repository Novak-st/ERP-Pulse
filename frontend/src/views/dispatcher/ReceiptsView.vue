<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue"

import { listItems, type Item } from "@/api/catalog"
import { createStockReceipt } from "@/api/inventory"
import { listWarehouses, type Warehouse } from "@/api/warehouses"
import { selectInputText } from "@/utils/formInputs"

const materials = ref<Item[]>([])
const warehouses = ref<Warehouse[]>([])
const message = ref("")
const isLoading = ref(false)
const form = reactive({ warehouse: 0, item: 0, quantity: "1.000" })

const materialOptions = computed(() =>
  materials.value.map((item) => ({ title: `${item.sku} · ${item.name}`, value: item.id })),
)
const warehouseOptions = computed(() =>
  warehouses.value.map((warehouse) => ({ title: `${warehouse.code} · ${warehouse.name}`, value: warehouse.id })),
)

async function loadData() {
  const [materialRows, warehouseRows] = await Promise.all([listItems("material"), listWarehouses()])
  materials.value = materialRows
  warehouses.value = warehouseRows
  form.item = materials.value[0]?.id ?? 0
  form.warehouse = warehouses.value[0]?.id ?? 0
}

async function submitReceipt() {
  isLoading.value = true
  message.value = ""
  try {
    await createStockReceipt(form)
    message.value = "Приход зафиксирован."
    form.quantity = "1.000"
  } finally {
    isLoading.value = false
  }
}

onMounted(loadData)
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Приход материалов</h1>
      </div>
    </div>

    <v-alert v-if="message" type="success" variant="tonal" density="compact" class="mb-4">{{ message }}</v-alert>
    <v-card class="dense-table">
      <v-card-title>Документ прихода</v-card-title>
      <v-card-text>
        <v-form @submit.prevent="submitReceipt">
          <v-row>
            <v-col cols="12" md="4"><v-select v-model="form.warehouse" :items="warehouseOptions" label="Склад" /></v-col>
            <v-col cols="12" md="5"><v-select v-model="form.item" :items="materialOptions" label="Материал" /></v-col>
            <v-col cols="12" md="3"><v-text-field v-model="form.quantity" label="Количество" @focus="selectInputText" /></v-col>
          </v-row>
          <v-btn color="primary" prepend-icon="mdi-tray-arrow-down" :loading="isLoading" type="submit">
            Оприходовать
          </v-btn>
        </v-form>
      </v-card-text>
    </v-card>
  </section>
</template>
