<script setup lang="ts">
import { computed, onMounted, ref } from "vue"
import { useRoute, useRouter } from "vue-router"

import { getProductionOrder, type ProductionOrder } from "@/api/production"
import IoSolarProductionOrderPrintLayout from "./IoSolarProductionOrderPrintLayout.vue"
import IoTechProductionOrderPrintLayout from "./IoTechProductionOrderPrintLayout.vue"
import {
  formatProductionPrintDate,
  formatProductionPrintMainDate,
  productionPrintCompanyKey,
  productionPrintLogoForCompany,
} from "./productionOrderPrint"

const route = useRoute()
const router = useRouter()
const orderId = computed(() => Number(route.params.id))
const order = ref<ProductionOrder | null>(null)
const isLoading = ref(false)
const errorMessage = ref("")

const orderLogoUrl = computed(() => (order.value ? productionPrintLogoForCompany(order.value.company) : ""))
const productionOrderDate = computed(() => formatProductionPrintDate(order.value?.created_at ?? null))
const customerReadyDate = computed(() => formatProductionPrintMainDate(order.value?.planned_finish_at ?? null))
const printLayoutComponent = computed(() => {
  if (!order.value) return IoTechProductionOrderPrintLayout
  return productionPrintCompanyKey(order.value.company) === "io-solar"
    ? IoSolarProductionOrderPrintLayout
    : IoTechProductionOrderPrintLayout
})

async function loadOrder() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    order.value = await getProductionOrder(orderId.value)
    document.title = `Заказ на производство ${order.value.number}`
  } catch {
    errorMessage.value = "Не удалось загрузить заказ на производство."
  } finally {
    isLoading.value = false
  }
}

function printPage() {
  window.print()
}

onMounted(loadOrder)
</script>

<template>
  <main class="production-print-shell">
    <div class="production-print-actions">
      <v-btn variant="text" prepend-icon="mdi-arrow-left" @click="router.push(`/dispatcher/production/${orderId}`)">
        К заказу
      </v-btn>
      <v-btn color="primary" prepend-icon="mdi-printer-outline" :disabled="!order" @click="printPage">
        Печать
      </v-btn>
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="production-print-alert">
      {{ errorMessage }}
    </v-alert>
    <v-progress-linear v-if="isLoading" indeterminate class="production-print-progress" />

    <component
      :is="printLayoutComponent"
      v-if="order"
      :order="order"
      :logo-url="orderLogoUrl"
      :production-order-date="productionOrderDate"
      :customer-ready-date="customerReadyDate"
    />
  </main>
</template>

<style scoped>
.production-print-shell {
  background: #f2f4f7;
  color: #101828;
  min-height: 100vh;
  padding: 24px;
}

.production-print-actions {
  align-items: center;
  display: flex;
  gap: 8px;
  justify-content: center;
  margin: 0 auto 16px;
  max-width: 210mm;
}

.production-print-alert,
.production-print-progress {
  margin: 0 auto 16px;
  max-width: 210mm;
}

@media print {
  @page {
    margin: 0;
    size: A4 portrait;
  }

  .production-print-shell {
    background: #fff;
    min-height: auto;
    padding: 0;
  }

  .production-print-actions,
  .production-print-alert,
  .production-print-progress {
    display: none;
  }
}
</style>
