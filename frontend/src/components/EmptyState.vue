<script setup lang="ts">
defineProps<{
  title: string
  text?: string
  actionLabel?: string
  actionIcon?: string
}>()

defineEmits<{
  action: []
}>()
</script>

<template>
  <div class="empty-state">
    <v-icon icon="mdi-inbox-outline" size="34" />
    <strong>{{ title }}</strong>
    <span v-if="text">{{ text }}</span>
    <v-btn
      v-if="actionLabel"
      :prepend-icon="actionIcon"
      color="primary"
      size="small"
      @click="$emit('action')"
    >
      {{ actionLabel }}
    </v-btn>
  </div>
</template>

<style scoped>
.empty-state {
  display: grid;
  gap: 8px;
  justify-items: center;
  padding: 42px 16px;
  color: var(--erp-muted);
  text-align: center;
}

.empty-state strong {
  color: var(--erp-foreground);
  font-size: 16px;
}
</style>
