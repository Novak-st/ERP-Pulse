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
  <section class="production-print-page production-print-page--io-solar">
    <div class="production-print-watermark" aria-hidden="true">ИО СОЛАР</div>

    <header class="production-print-header">
      <div class="production-print-main-date">{{ customerReadyDate }}</div>
      <div class="production-print-title">
        <div>Заказ покупателя</div>
        <strong>{{ order.customer_order_number || "-" }}</strong>
      </div>
      <div class="production-print-logo-wrap">
        <img class="production-print-logo" :src="logoUrl" :alt="order.company || 'Логотип компании'" />
      </div>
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
        <span class="production-print-field-value production-print-field-value--comment">{{ order.notes || "" }}</span>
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
  color: #000;
  font-family: Arial, Helvetica, sans-serif;
  margin: 0 auto;
  min-height: 297mm;
  overflow: hidden;
  padding: 18mm 12mm;
  position: relative;
  width: 210mm;
}

.production-print-watermark {
  bottom: 100mm;
  color: rgba(0, 0, 0, 0.12);
  font-size: 50mm;
  font-weight: 400;
  left: -5mm;
  letter-spacing: 0;
  line-height: 1;
  pointer-events: none;
  position: absolute;
  transform: rotate(-45deg);
  transform-origin: center center;
  white-space: nowrap;
  width: 185mm;
  z-index: 0;
}

.production-print-header,
.production-print-meta,
.production-print-lines,
.production-print-fields,
.production-print-stamps,
.production-print-signatures,
.production-print-divider {
  position: relative;
  z-index: 1;
}

.production-print-header {
  align-items: center;
  display: grid;
  gap: 12mm;
  grid-template-columns: 48mm 1fr 42mm;
}

.production-print-main-date {
  align-items: center;
  background: #000;
  color: #fff;
  display: flex;
  font-size: 26px;
  font-weight: 800;
  height: 17mm;
  justify-content: center;
}

.production-print-title {
  font-size: 22px;
  font-weight: 800;
  line-height: 1.08;
  text-align: center;
}

.production-print-title strong {
  display: block;
  font-size: 22px;
}

.production-print-logo-wrap {
  align-items: center;
  display: flex;
  height: 22mm;
  justify-content: center;
}

.production-print-logo {
  max-height: 22mm;
  max-width: 40mm;
  object-fit: contain;
}

.production-print-divider {
  border-top: 3px solid #111;
  margin: 2mm 0 4mm;
}

.production-print-meta {
  color: #6f7680;
  display: grid;
  font-size: 14px;
  gap: 8mm;
  grid-template-columns: 1fr 1fr;
  line-height: 1.45;
  margin: 0 2mm 6mm;
}

.production-print-meta-right {
  text-align: right;
}

.production-print-lines {
  border-collapse: collapse;
  font-size: 17px;
  line-height: 1.08;
  margin: 0 1mm 7mm;
  table-layout: fixed;
  width: calc(100% - 2mm);
}

.production-print-lines th,
.production-print-lines td {
  border: 1px solid #111;
  padding: 4px 8px;
}

.production-print-lines th {
  font-size: 14px;
  font-weight: 700;
  text-align: center;
}

.production-print-number-col {
  text-align: center;
  width: 10mm;
}

.production-print-quantity-col {
  text-align: center;
  width: 23mm;
}

.production-print-unit-col {
  text-align: center;
  width: 18mm;
}

.production-print-fields {
  font-size: 16px;
  margin: 0 2mm 8mm;
}

.production-print-field-row {
  align-items: baseline;
  display: grid;
  gap: 4mm;
  grid-template-columns: 47mm 1fr;
  margin-bottom: 2mm;
}

.production-print-field-row--packaging {
  margin-top: 5mm;
}

.production-print-field-label {
  font-weight: 500;
}

.production-print-field-value {
  border-bottom: 1px solid #5f6368;
  min-height: 7mm;
  padding-left: 2mm;
}

.production-print-field-value--comment {
  font-style: italic;
  font-weight: 700;
}

.production-print-field-line {
  border-bottom: 1px solid #8a8a8a;
  margin-left: 51mm;
  min-height: 7mm;
}

.production-print-stamps {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin: 9mm 0 0;
}

.production-print-stamp-box {
  align-items: center;
  border: 1px solid #bdbdbd;
  color: #b7b7b7;
  display: flex;
  font-size: 14px;
  height: 27mm;
  justify-content: center;
}

.production-print-signatures {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin-top: 5mm;
}

.production-print-signature-col {
  display: grid;
  gap: 4mm;
}

.production-print-signature-row {
  align-items: baseline;
  display: grid;
  gap: 3mm;
  grid-template-columns: auto 1fr;
}

.production-print-signature-row strong {
  font-size: 14px;
}

.production-print-signature-row span {
  border-bottom: 1px solid #8a8a8a;
  min-height: 5mm;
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
