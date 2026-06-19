<script setup lang="ts">
import { computed } from "vue"

const props = defineProps<{
  value: string
}>()

const statusMap: Record<string, { label: string; color: string }> = {
  new: { label: "\u041d\u043e\u0432\u044b\u0439", color: "error" },
  in_work: { label: "\u0412 \u0440\u0430\u0431\u043e\u0442\u0435", color: "info" },
  ready: { label: "\u0413\u043e\u0442\u043e\u0432\u043e", color: "success" },
  partially_shipped: { label: "\u0427\u0430\u0441\u0442\u0438\u0447\u043d\u043e \u043e\u0442\u0433\u0440\u0443\u0436\u0435\u043d\u043e", color: "secondary" },
  shipped: { label: "\u041e\u0442\u0433\u0440\u0443\u0436\u0435\u043d\u043e", color: "grey" },
  assigned: { label: "\u041d\u0430\u0437\u043d\u0430\u0447\u0435\u043d\u043e", color: "error" },
  in_progress: { label: "\u0412\u044b\u043f\u043e\u043b\u043d\u044f\u0435\u0442\u0441\u044f", color: "info" },
  paused: { label: "\u041f\u0430\u0443\u0437\u0430", color: "warning" },
  partially_ready: { label: "\u0427\u0430\u0441\u0442\u0438\u0447\u043d\u043e \u0433\u043e\u0442\u043e\u0432\u043e", color: "warning" },
  done: { label: "\u0413\u043e\u0442\u043e\u0432\u043e", color: "success" },
  cancelled: { label: "\u041e\u0442\u043c\u0435\u043d\u0435\u043d\u043e", color: "error" },
}

const status = computed(() => statusMap[props.value] ?? { label: props.value || "\u041d\u0435\u0442 \u0441\u0442\u0430\u0442\u0443\u0441\u0430", color: "info" })
</script>

<template>
  <v-chip :color="status.color" density="comfortable" size="small" variant="tonal">
    {{ status.label }}
  </v-chip>
</template>
