<script setup lang="ts">
import type { InventoryMovement } from "@/api/inventory"
import { formatQuantity } from "@/utils/formatters"
import { movementCommentLabel, movementDocument, movementQuantityLabel, movementTypeLabel } from "@/utils/inventoryHistory"
import { formatHistoryDateTime } from "@/utils/history"
import { userDisplayNameFromFields } from "@/utils/users"

withDefaults(
  defineProps<{
    rows: InventoryMovement[]
    showItem?: boolean
    showLine?: boolean
  }>(),
  {
    showItem: true,
    showLine: false,
  },
)
</script>

<template>
  <div class="inventory-movement-history-list">
    <article v-for="row in rows" :key="row.id" class="inventory-movement-history-row">
      <div class="inventory-movement-history-row__main">
        <div>
          <strong>{{ movementTypeLabel(row.movement_type) }}</strong>
          <p v-if="showItem">{{ row.item_name }}</p>
          <p v-if="showLine && row.production_order_line_no">Строка {{ row.production_order_line_no }}</p>
        </div>
        <div class="inventory-movement-history-row__quantity">
          <strong>{{ movementQuantityLabel(row) }}</strong>
          <span>
            {{ row.quantity_before ? formatQuantity(row.quantity_before) : "-" }}
            ->
            {{ row.quantity_after ? formatQuantity(row.quantity_after) : "-" }}
          </span>
        </div>
      </div>

      <div class="inventory-movement-history-row__meta">
        <span>{{ formatHistoryDateTime(row.created_at) }}</span>
        <span>{{ row.warehouse_code }}</span>
        <span>{{ movementDocument(row) }}</span>
        <span>{{ userDisplayNameFromFields(row.created_by_full_name, row.created_by_username) }}</span>
      </div>

      <p v-if="row.comment" class="inventory-movement-history-row__comment">
        {{ movementCommentLabel(row.comment) }}
      </p>
    </article>
  </div>
</template>

<style scoped>
.inventory-movement-history-list {
  display: grid;
  gap: 10px;
}

.inventory-movement-history-row {
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  display: grid;
  gap: 8px;
  padding: 12px;
}

.inventory-movement-history-row__main {
  align-items: flex-start;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.inventory-movement-history-row__main strong {
  color: var(--erp-foreground);
}

.inventory-movement-history-row__main p,
.inventory-movement-history-row__comment {
  color: var(--erp-text-secondary);
  margin: 2px 0 0;
}

.inventory-movement-history-row__quantity {
  display: grid;
  flex: 0 0 auto;
  justify-items: end;
  text-align: right;
}

.inventory-movement-history-row__quantity span,
.inventory-movement-history-row__meta {
  color: var(--erp-muted);
  font-size: 12px;
}

.inventory-movement-history-row__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
}
</style>
