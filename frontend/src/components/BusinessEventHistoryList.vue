<script setup lang="ts">
import type { BusinessHistoryEvent } from "@/utils/history"
import { formatHistoryDateTime } from "@/utils/history"

defineProps<{
  events: BusinessHistoryEvent[]
}>()
</script>

<template>
  <div class="business-event-history-list">
    <article v-for="event in events" :key="event.id" class="business-event-history-row">
      <div class="business-event-history-row__marker" />
      <div class="business-event-history-row__body">
        <div class="business-event-history-row__meta">
          <strong>{{ event.actorName }}</strong>
          <span>{{ formatHistoryDateTime(event.createdAt) }}</span>
        </div>
        <p>{{ event.summary }}</p>
        <small v-if="event.detail">{{ event.detail }}</small>
      </div>
    </article>
  </div>
</template>

<style scoped>
.business-event-history-list {
  display: grid;
  gap: 10px;
}

.business-event-history-row {
  display: grid;
  gap: 10px;
  grid-template-columns: 14px minmax(0, 1fr);
}

.business-event-history-row__marker {
  background: var(--erp-muted);
  border: 3px solid var(--erp-surface-hover);
  border-radius: 999px;
  height: 14px;
  margin-top: 5px;
  width: 14px;
}

.business-event-history-row__body {
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  display: grid;
  gap: 4px;
  padding: 10px 12px;
}

.business-event-history-row__meta {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: space-between;
}

.business-event-history-row__meta strong {
  color: var(--erp-foreground);
}

.business-event-history-row__meta span,
.business-event-history-row small {
  color: var(--erp-muted);
  font-size: 12px;
}

.business-event-history-row p {
  color: var(--erp-foreground);
  margin: 0;
}
</style>
