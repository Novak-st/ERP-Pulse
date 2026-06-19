<script setup lang="ts">
import type { FileAttachment } from "@/api/purchasing"

withDefaults(defineProps<{
  files: FileAttachment[]
  emptyText?: string
  deletingIds?: number[]
  canDelete?: boolean
}>(), {
  emptyText: "Прикрепленных файлов пока нет.",
  deletingIds: () => [],
  canDelete: true,
})

const emit = defineEmits<{
  delete: [file: FileAttachment]
}>()

function formatFileSize(size: number) {
  if (size < 1024) return `${size} Б`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} КБ`
  return `${(size / 1024 / 1024).toFixed(1)} МБ`
}
</script>

<template>
  <div class="file-attachment-list">
    <div v-if="files.length" class="file-attachment-list__items">
      <div v-for="file in files" :key="file.id" class="file-attachment-list__item">
        <v-icon class="file-attachment-list__icon" icon="mdi-file-document-outline" size="18" />
        <a class="file-attachment-list__link" :href="file.file_url" target="_blank" rel="noreferrer">
          {{ file.original_name }}
        </a>
        <span class="file-attachment-list__size">{{ formatFileSize(file.size) }}</span>
        <v-tooltip v-if="canDelete" text="Удалить файл">
          <template #activator="{ props }">
            <v-btn
              v-bind="props"
              :aria-label="`Удалить файл ${file.original_name}`"
              class="file-attachment-list__delete"
              color="error"
              density="comfortable"
              :disabled="deletingIds.includes(file.id)"
              :icon="deletingIds.includes(file.id) ? 'mdi-loading' : 'mdi-delete-outline'"
              size="small"
              variant="text"
              @click="emit('delete', file)"
            />
          </template>
        </v-tooltip>
      </div>
    </div>
    <p v-else class="file-attachment-list__empty">{{ emptyText }}</p>
  </div>
</template>

<style scoped>
.file-attachment-list {
  display: grid;
  gap: 8px;
  min-width: 0;
}

.file-attachment-list__items {
  display: grid;
  gap: 6px;
}

.file-attachment-list__item {
  align-items: center;
  background: var(--erp-surface-muted);
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  display: grid;
  gap: 8px;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  min-height: 36px;
  padding: 6px 6px 6px 10px;
}

.file-attachment-list__icon {
  color: var(--erp-text-medium);
}

.file-attachment-list__link {
  color: var(--erp-text-soft);
  font-size: 13px;
  font-weight: 600;
  min-width: 0;
  overflow: hidden;
  text-decoration: none;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-attachment-list__link:hover {
  color: var(--erp-link);
}

.file-attachment-list__size {
  color: var(--erp-text-muted);
  font-size: 12px;
  white-space: nowrap;
}

.file-attachment-list__delete {
  justify-self: end;
}

.file-attachment-list__empty {
  color: var(--erp-text-muted);
  font-size: 13px;
  margin: 0;
}

@media (max-width: 560px) {
  .file-attachment-list__item {
    grid-template-columns: auto minmax(0, 1fr) auto;
  }

  .file-attachment-list__size {
    display: none;
  }
}
</style>
