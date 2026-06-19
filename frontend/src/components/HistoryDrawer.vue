<script setup lang="ts">
import EmptyState from "@/components/EmptyState.vue"

withDefaults(
  defineProps<{
    modelValue: boolean
    title?: string
    subtitle?: string
    loading?: boolean
    empty?: boolean
    emptyTitle?: string
    width?: number
  }>(),
  {
    title: "История",
    subtitle: "",
    loading: false,
    empty: false,
    emptyTitle: "История пока пуста",
    width: 560,
  },
)

const emit = defineEmits<{
  "update:modelValue": [value: boolean]
}>()
</script>

<template>
  <v-navigation-drawer
    class="history-drawer"
    :model-value="modelValue"
    location="right"
    temporary
    :scrim="false"
    :width="width"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="history-drawer__shell">
      <header class="history-drawer__header">
        <div>
          <span class="history-drawer__eyebrow">
            <v-icon icon="mdi-history" size="16" />
            Журнал
          </span>
          <h2>{{ title }}</h2>
          <p v-if="subtitle">{{ subtitle }}</p>
        </div>
        <v-btn icon="mdi-close" variant="text" density="comfortable" @click="emit('update:modelValue', false)" />
      </header>

      <div v-if="$slots.filters" class="history-drawer__filters">
        <slot name="filters" />
      </div>

      <v-progress-linear v-if="loading" indeterminate color="primary" />

      <empty-state v-else-if="empty" :title="emptyTitle" />

      <div v-else class="history-drawer__content">
        <slot />
      </div>
    </div>
  </v-navigation-drawer>
</template>

<style scoped>
.history-drawer {
  max-width: min(560px, 100vw);
  z-index: 2600 !important;
}

.history-drawer__shell {
  display: grid;
  gap: 16px;
  padding: 18px;
}

.history-drawer__header {
  align-items: flex-start;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.history-drawer__eyebrow {
  align-items: center;
  color: var(--erp-muted);
  display: inline-flex;
  font-size: 12px;
  font-weight: 700;
  gap: 6px;
  letter-spacing: 0;
}

.history-drawer__header h2 {
  color: var(--erp-foreground);
  font-size: 20px;
  line-height: 1.2;
  margin: 4px 0;
}

.history-drawer__header p {
  color: var(--erp-muted);
  margin: 0;
}

.history-drawer__filters {
  align-items: center;
  display: flex;
  gap: 10px;
}

.history-drawer__content {
  min-width: 0;
}
</style>
