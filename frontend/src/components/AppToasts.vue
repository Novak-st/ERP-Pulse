<script setup lang="ts">
import { useToastStore } from "@/stores/toasts"

const toasts = useToastStore()
</script>

<template>
  <div class="app-toasts" aria-live="polite">
    <v-alert
      v-for="toast in toasts.items"
      :key="toast.id"
      :type="toast.type"
      border="start"
      class="app-toast"
      closable
      density="compact"
      variant="tonal"
      @click:close="toasts.dismiss(toast.id)"
    >
      {{ toast.message }}
    </v-alert>
  </div>
</template>

<style scoped>
.app-toasts {
  bottom: 20px;
  display: grid;
  gap: 10px;
  max-width: min(420px, calc(100vw - 32px));
  position: fixed;
  right: 20px;
  width: 420px;
  z-index: 3000;
}

.app-toast {
  background: var(--erp-surface) !important;
  box-shadow: var(--erp-shadow-toast);
}

@media (max-width: 720px) {
  .app-toasts {
    bottom: 12px;
    left: 12px;
    max-width: none;
    right: 12px;
    width: auto;
  }
}
</style>
