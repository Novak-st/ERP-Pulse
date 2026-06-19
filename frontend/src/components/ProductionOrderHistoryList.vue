<script setup lang="ts">
import { computed } from "vue"

import type { InventoryMovement } from "@/api/inventory"
import type { MicroelectronicsWipMovement, MicroelectronicsMovementStage } from "@/api/production"
import { formatQuantity } from "@/utils/formatters"
import { formatHistoryDateTime } from "@/utils/history"
import { movementCommentLabel, movementDocument, movementQuantityLabel, movementTypeLabel } from "@/utils/inventoryHistory"
import { userDisplayNameFromFields } from "@/utils/users"

const props = defineProps<{
  inventoryMovements: InventoryMovement[]
  wipMovements: MicroelectronicsWipMovement[]
}>()

type HistoryRow =
  | { kind: "inventory"; id: string; createdAt: string; row: InventoryMovement }
  | { kind: "wip"; id: string; createdAt: string; row: MicroelectronicsWipMovement }

const microelectronicsStageLabels: Record<MicroelectronicsMovementStage, string> = {
  plan: "План",
  smt: "SMT",
  manual_assembly: "Ручная сборка",
  flashing: "Прошивка",
  qc: "ОТК",
  ready_for_stock: "Готово к приходу",
  rework: "Доработка",
  scrap: "Брак",
  stock: "ОСН",
}

const historyRows = computed<HistoryRow[]>(() =>
  [
    ...props.inventoryMovements.map((row) => ({
      kind: "inventory" as const,
      id: `inventory-${row.id}`,
      createdAt: row.created_at,
      row,
    })),
    ...props.wipMovements.map((row) => ({
      kind: "wip" as const,
      id: `wip-${row.id}`,
      createdAt: row.created_at,
      row,
    })),
  ].sort((left, right) => {
    const byDate = new Date(right.createdAt).getTime() - new Date(left.createdAt).getTime()
    if (byDate !== 0) return byDate
    return right.id.localeCompare(left.id)
  }),
)

function stageLabel(stage: MicroelectronicsMovementStage) {
  return microelectronicsStageLabels[stage] ?? stage
}

function wipComment(row: MicroelectronicsWipMovement) {
  return row.comment || row.defect_reason
}

function wipAssigneeLabels(row: MicroelectronicsWipMovement) {
  const labels = row.assignees.map((assignee) => userDisplayNameFromFields(assignee.full_name, assignee.username))

  return labels.length ? labels : ["Не назначен"]
}
</script>

<template>
  <div class="production-order-history-list">
    <article v-for="entry in historyRows" :key="entry.id" class="production-order-history-row">
      <div class="production-order-history-row__marker" />
      <div class="production-order-history-row__body">
        <template v-if="entry.kind === 'inventory'">
          <div class="production-order-history-row__main">
            <div>
              <strong>{{ movementTypeLabel(entry.row.movement_type) }}</strong>
              <p>{{ entry.row.item_name }}</p>
              <p v-if="entry.row.production_order_line_no">Строка {{ entry.row.production_order_line_no }}</p>
            </div>
            <div class="production-order-history-row__quantity">
              <strong>{{ movementQuantityLabel(entry.row) }}</strong>
              <span>
                {{ entry.row.quantity_before ? formatQuantity(entry.row.quantity_before) : "-" }}
                ->
                {{ entry.row.quantity_after ? formatQuantity(entry.row.quantity_after) : "-" }}
              </span>
            </div>
          </div>

          <div class="production-order-history-row__meta">
            <span>{{ formatHistoryDateTime(entry.row.created_at) }}</span>
            <span>{{ entry.row.warehouse_code }}</span>
            <span>{{ movementDocument(entry.row) }}</span>
            <span>{{ userDisplayNameFromFields(entry.row.created_by_full_name, entry.row.created_by_username) }}</span>
          </div>

          <p v-if="entry.row.comment" class="production-order-history-row__comment">
            {{ movementCommentLabel(entry.row.comment) }}
          </p>
        </template>

        <template v-else>
          <div class="production-order-history-row__main">
            <div>
              <strong>Переход этапа: {{ stageLabel(entry.row.source_stage) }} -> {{ stageLabel(entry.row.target_stage) }}</strong>
              <p>{{ entry.row.item_name }}</p>
              <p>Ответственные: {{ wipAssigneeLabels(entry.row).join(", ") }}</p>
            </div>
            <div class="production-order-history-row__quantity">
              <strong>{{ formatQuantity(entry.row.quantity) }}</strong>
              <span>между статусами</span>
            </div>
          </div>

          <div class="production-order-history-row__meta">
            <span>{{ formatHistoryDateTime(entry.row.created_at) }}</span>
            <span>Микроэлектроника</span>
            <span>{{ userDisplayNameFromFields(entry.row.actor_full_name, entry.row.actor_username) }}</span>
          </div>

          <p v-if="wipComment(entry.row)" class="production-order-history-row__comment">
            {{ wipComment(entry.row) }}
          </p>
        </template>
      </div>
    </article>
  </div>
</template>

<style scoped>
.production-order-history-list {
  display: grid;
  gap: 10px;
}

.production-order-history-row {
  display: grid;
  gap: 10px;
  grid-template-columns: 14px minmax(0, 1fr);
}

.production-order-history-row__marker {
  background: var(--erp-muted);
  border: 3px solid var(--erp-surface-hover);
  border-radius: 999px;
  height: 14px;
  margin-top: 5px;
  width: 14px;
}

.production-order-history-row__body {
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  display: grid;
  gap: 8px;
  padding: 10px 12px;
}

.production-order-history-row__main {
  align-items: flex-start;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.production-order-history-row__main strong {
  color: var(--erp-foreground);
}

.production-order-history-row__main p,
.production-order-history-row__comment {
  color: var(--erp-text-secondary);
  margin: 2px 0 0;
}

.production-order-history-row__quantity {
  display: grid;
  flex: 0 0 auto;
  justify-items: end;
  text-align: right;
}

.production-order-history-row__quantity span,
.production-order-history-row__meta {
  color: var(--erp-muted);
  font-size: 12px;
}

.production-order-history-row__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
}
</style>
