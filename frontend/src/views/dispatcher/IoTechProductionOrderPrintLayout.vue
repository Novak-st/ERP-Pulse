<script setup lang="ts">
import type { ProductionOrder } from "@/api/production"
import { formatProductionPrintQuantity } from "./productionOrderPrint"

defineProps<{
  order: ProductionOrder
  logoUrl: string
  productionOrderDate: string
  customerReadyDate: string
}>()
</script>

<template>
  <section class="production-print-page production-print-page--io-tech">
    <header class="production-print-header">
      <div class="production-print-logo-wrap">
        <img class="production-print-logo" :src="logoUrl" :alt="order.company || 'Логотип компании'" />
      </div>
      <div class="production-print-title">
        <div>Заказ покупателя</div>
        <strong>{{ order.customer_order_number || "-" }}</strong>
      </div>
      <div class="production-print-main-date">{{ customerReadyDate }}</div>
    </header>

    <div class="production-print-divider" />

    <section class="production-print-meta">
      <div>
        <div>Заказ на производство {{ order.number }}<span v-if="productionOrderDate"> от {{ productionOrderDate }}</span></div>
        <div>Ответственный: {{ order.responsible || "-" }}</div>
      </div>
      <div class="production-print-meta-right">
        <div>Заказчик: {{ order.customer_name || "-" }}</div>
        <div>Доставка: {{ order.delivery || "-" }}</div>
      </div>
    </section>

    <table class="production-print-lines">
      <thead>
        <tr>
          <th class="production-print-number-col">№</th>
          <th>Наименование</th>
          <th class="production-print-quantity-col">Кол-во</th>
          <th class="production-print-unit-col">Ед.</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(line, index) in order.lines" :key="line.id">
          <td class="production-print-number-col">{{ index + 1 }}</td>
          <td>{{ line.item_name }}</td>
          <td class="production-print-quantity-col">{{ formatProductionPrintQuantity(line.planned_quantity) }}</td>
          <td class="production-print-unit-col">{{ line.unit_symbol || "-" }}</td>
        </tr>
      </tbody>
    </table>

    <section class="production-print-fields">
      <div class="production-print-field-row">
        <span class="production-print-field-label">Комментарий к заказу:</span>
        <span class="production-print-field-value">{{ order.notes || "" }}</span>
      </div>
      <div class="production-print-field-line" />
      <div class="production-print-field-row production-print-field-row--packaging">
        <span class="production-print-field-label">Отметки об упаковке:</span>
        <span class="production-print-field-value">{{ order.packaging || "" }}</span>
      </div>
    </section>

    <section class="production-print-stamps" aria-label="Отметки МП">
      <div v-for="stampIndex in 3" :key="stampIndex" class="production-print-stamp-box">МП</div>
    </section>

    <section class="production-print-signatures">
      <div v-for="stampIndex in 3" :key="stampIndex" class="production-print-signature-col">
        <div class="production-print-signature-row">
          <strong>кол-во мест:</strong>
          <span>{{ stampIndex === 1 && order.places_count ? order.places_count : "" }}</span>
        </div>
        <div class="production-print-signature-row">
          <strong>дата / время:</strong>
          <span />
        </div>
        <div class="production-print-signature-row">
          <strong>комментарий:</strong>
          <span />
        </div>
      </div>
    </section>
  </section>
</template>

<style scoped>
.production-print-page {
  background: #fff;
  box-sizing: border-box;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.16);
  font-family: Arial, Helvetica, sans-serif;
  margin: 0 auto;
  min-height: 297mm;
  padding: 18mm 12mm;
  width: 210mm;
}

.production-print-header {
  align-items: center;
  display: grid;
  gap: 12mm;
  grid-template-columns: 55mm 1fr 48mm;
}

.production-print-logo-wrap {
  align-items: center;
  display: flex;
  height: 22mm;
  justify-content: flex-start;
}

.production-print-logo {
  max-height: 22mm;
  max-width: 55mm;
  object-fit: contain;
}

.production-print-title {
  font-size: 24px;
  font-weight: 700;
  line-height: 1.1;
  text-align: center;
}

.production-print-title strong {
  display: block;
  font-size: 24px;
}

.production-print-main-date {
  align-items: center;
  background: #000;
  color: #fff;
  display: flex;
  font-size: 32px;
  font-weight: 800;
  height: 22mm;
  justify-content: center;
}

.production-print-divider {
  border-top: 3px solid #111;
  margin: 2mm 0 5mm;
}

.production-print-meta {
  color: #7a7a7a;
  display: grid;
  font-size: 16px;
  gap: 8mm;
  grid-template-columns: 1fr 1fr;
  line-height: 1.45;
  margin-bottom: 8mm;
}

.production-print-meta-right {
  text-align: right;
}

.production-print-lines {
  border-collapse: collapse;
  font-size: 19px;
  line-height: 1.1;
  margin-bottom: 7mm;
  table-layout: fixed;
  width: 100%;
}

.production-print-lines th,
.production-print-lines td {
  border: 1px solid #111;
  padding: 5px 8px;
}

.production-print-lines th {
  font-size: 17px;
  font-weight: 700;
  text-align: center;
}

.production-print-number-col {
  text-align: center;
  width: 18mm;
}

.production-print-quantity-col {
  text-align: center;
  width: 20mm;
}

.production-print-unit-col {
  text-align: center;
  width: 18mm;
}

.production-print-fields {
  font-size: 19px;
  margin: 0 1mm 8mm;
}

.production-print-field-row {
  align-items: baseline;
  display: grid;
  gap: 4mm;
  grid-template-columns: 58mm 1fr;
  margin-bottom: 2mm;
}

.production-print-field-row--packaging {
  margin-top: 5mm;
}

.production-print-field-label {
  font-weight: 500;
}

.production-print-field-value {
  border-bottom: 1px dotted #8a8a8a;
  min-height: 7mm;
  padding-left: 2mm;
}

.production-print-field-line {
  border-bottom: 1px dotted #b7b7b7;
  margin-left: 62mm;
  min-height: 7mm;
}

.production-print-stamps {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin-top: 10mm;
}

.production-print-stamp-box {
  align-items: center;
  border: 1px solid #bdbdbd;
  color: #b7b7b7;
  display: flex;
  font-size: 18px;
  height: 27mm;
  justify-content: center;
}

.production-print-signatures {
  display: grid;
  gap: 2mm;
  grid-template-columns: repeat(3, 1fr);
  margin-top: 6mm;
}

.production-print-signature-col {
  display: grid;
  gap: 5mm;
}

.production-print-signature-row {
  align-items: baseline;
  display: grid;
  gap: 3mm;
  grid-template-columns: auto 1fr;
}

.production-print-signature-row strong {
  font-size: 16px;
}

.production-print-signature-row span {
  border-bottom: 1px dotted #8a8a8a;
  min-height: 6mm;
}

@media print {
  .production-print-page {
    box-shadow: none;
    margin: 0;
    min-height: 297mm;
    padding: 18mm 12mm;
    width: 210mm;
  }
}
</style>
