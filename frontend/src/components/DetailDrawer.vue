<script setup lang="ts">
withDefaults(defineProps<{
  modelValue: boolean
  eyebrow: string
  title: string
  subtitle?: string
  width?: number | string
  loading?: boolean
  closeLabel?: string
}>(), {
  subtitle: "",
  width: 720,
  loading: false,
  closeLabel: "Закрыть",
})

const emit = defineEmits<{
  "update:modelValue": [value: boolean]
  close: []
}>()

function closeDrawer() {
  emit("update:modelValue", false)
  emit("close")
}
</script>

<template>
  <v-navigation-drawer
    class="app-detail-drawer"
    :model-value="modelValue"
    location="right"
    temporary
    :width="width"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="app-detail-drawer__shell">
      <header class="app-detail-drawer__header">
        <div class="app-detail-drawer__identity">
          <span class="app-detail-drawer__eyebrow">{{ eyebrow }}</span>
          <h2>{{ title }}</h2>
          <p v-if="subtitle" class="app-detail-drawer__subtitle">{{ subtitle }}</p>
          <div v-if="$slots.meta" class="app-detail-drawer__meta">
            <slot name="meta" />
          </div>
        </div>

        <div class="app-detail-drawer__actions">
          <slot name="actions" />
          <v-btn icon="mdi-close" variant="text" :aria-label="closeLabel" @click="closeDrawer" />
        </div>
      </header>

      <v-progress-linear v-if="loading" indeterminate color="primary" />

      <div v-if="$slots.tabs" class="app-detail-drawer__tabs">
        <slot name="tabs" />
      </div>

      <main class="app-detail-drawer__content">
        <slot />
      </main>
    </div>
  </v-navigation-drawer>
</template>

<style scoped>
.app-detail-drawer {
  max-width: 100vw;
}

.app-detail-drawer__shell {
  display: grid;
  grid-template-rows: auto auto auto minmax(0, 1fr);
  min-height: 100%;
}

.app-detail-drawer__header {
  align-items: flex-start;
  border-bottom: 1px solid var(--erp-border);
  display: flex;
  gap: 16px;
  justify-content: space-between;
  padding: 18px 20px 14px;
}

.app-detail-drawer__identity {
  min-width: 0;
}

.app-detail-drawer__eyebrow {
  color: var(--erp-muted);
  display: block;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  text-transform: uppercase;
}

.app-detail-drawer__header h2 {
  color: var(--erp-foreground);
  font-size: 22px;
  line-height: 1.2;
  margin: 4px 0 3px;
  overflow-wrap: anywhere;
}

.app-detail-drawer__subtitle {
  color: var(--erp-muted);
  font-size: 13px;
  margin: 0 0 8px;
}

.app-detail-drawer__meta {
  align-items: center;
  color: var(--erp-muted);
  display: flex;
  flex-wrap: wrap;
  font-size: 13px;
  gap: 6px;
}

.app-detail-drawer__actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: flex-end;
}

.app-detail-drawer__tabs {
  border-bottom: 1px solid var(--erp-border);
  min-width: 0;
}

.app-detail-drawer__tabs :deep(.v-tabs) {
  border-bottom: 0;
  color: var(--erp-muted);
}

.app-detail-drawer__tabs :deep(.v-slide-group__content) {
  gap: 6px;
}

.app-detail-drawer__tabs :deep(.v-tab) {
  border-radius: 0;
  color: var(--erp-muted);
  font-weight: 700;
  min-height: 36px;
  padding: 0 14px;
}

.app-detail-drawer__tabs :deep(.v-tab:hover) {
  color: var(--erp-brand-hover);
}

.app-detail-drawer__tabs :deep(.v-tab--selected) {
  color: var(--erp-brand-hover);
}

.app-detail-drawer__tabs :deep(.v-tab__slider) {
  background: var(--erp-brand);
  border-radius: 999px 999px 0 0;
  height: 3px;
}

.app-detail-drawer__content {
  min-height: 0;
  min-width: 0;
  overflow-y: auto;
  padding: 16px 20px 22px;
}

@media (max-width: 760px) {
  .app-detail-drawer__header,
  .app-detail-drawer__actions {
    align-items: stretch;
    flex-direction: column;
  }

  .app-detail-drawer__actions {
    justify-content: flex-start;
  }
}
</style>
