<script setup lang="ts">
import EmptyState from "@/components/EmptyState.vue"

withDefaults(
  defineProps<{
    title: string
    countText?: string
    loading?: boolean
    empty?: boolean
    emptyTitle?: string
    emptyText?: string
    emptyActionLabel?: string
    emptyActionIcon?: string
    skeletonRows?: number
  }>(),
  {
    countText: "",
    loading: false,
    empty: false,
    emptyTitle: "Записей пока нет",
    emptyText: "",
    emptyActionLabel: "",
    emptyActionIcon: "",
    skeletonRows: 8,
  },
)

defineEmits<{
  emptyAction: []
}>()
</script>

<template>
  <v-card class="dense-table data-table-shell">
    <v-card-title class="data-table-shell__title">
      <div>
        <span>{{ title }}</span>
        <small v-if="countText">{{ countText }}</small>
      </div>
      <div v-if="$slots.filters" class="data-table-shell__filters">
        <slot name="filters" />
      </div>
    </v-card-title>

    <slot name="tabs" />

    <div v-if="loading" class="table-skeleton">
      <div v-for="row in skeletonRows" :key="row" class="table-skeleton__row" />
    </div>
    <slot v-else />

    <slot name="pagination" />

    <slot v-if="!loading && empty" name="empty">
      <empty-state
        :title="emptyTitle"
        :text="emptyText"
        :action-label="emptyActionLabel"
        :action-icon="emptyActionIcon"
        @action="$emit('emptyAction')"
      />
    </slot>
  </v-card>
</template>

<style scoped>
.data-table-shell__title {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
}

.data-table-shell__title small {
  color: var(--erp-muted);
  display: block;
  font-size: 12px;
  font-weight: 500;
  margin-top: 3px;
}

.data-table-shell__filters {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: flex-end;
}
</style>
