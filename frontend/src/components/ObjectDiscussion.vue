<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue"

import {
  createObjectRoom,
  createRoomMessage,
  listRoomMessages,
  markRoomRead,
  type ChatMessage,
  type ChatRoom,
  type ChatTargetType,
} from "@/api/messaging"
import { userDisplayNameFromFields } from "@/utils/users"

const props = withDefaults(
  defineProps<{
    targetType: ChatTargetType
    targetId: number
    title?: string
  }>(),
  {
    title: "Обсуждение",
  },
)

const room = ref<ChatRoom | null>(null)
const messages = ref<ChatMessage[]>([])
const body = ref("")
const files = ref<File[]>([])
const errorMessage = ref("")
const isLoading = ref(false)
const isSending = ref(false)
const isUnmounted = ref(false)
let refreshTimer: number | null = null
let loadVersion = 0

const canSend = computed(() => Boolean(body.value.trim() || files.value.length))

async function markCurrentRoomRead(currentRoom: ChatRoom, version: number) {
  try {
    const readRoom = await markRoomRead(currentRoom.id)
    if (version === loadVersion && !isUnmounted.value) room.value = readRoom
  } catch {
    if (version === loadVersion && !isUnmounted.value) errorMessage.value = "Сообщения загружены, но не удалось отметить обсуждение прочитанным."
  }
}

async function loadDiscussion(version = ++loadVersion, options: { ensurePolling?: boolean } = {}) {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const currentRoom = await createObjectRoom(props.targetType, props.targetId)
    const page = await listRoomMessages(currentRoom.id, { pageSize: 200 })
    if (version !== loadVersion || isUnmounted.value) return
    room.value = currentRoom
    messages.value = page.results
    await markCurrentRoomRead(currentRoom, version)
    if (options.ensurePolling && version === loadVersion && !isUnmounted.value) startPolling()
  } catch {
    if (version === loadVersion && !isUnmounted.value) {
      errorMessage.value = "Не удалось загрузить обсуждение."
      room.value = null
      messages.value = []
    }
  } finally {
    if (version === loadVersion && !isUnmounted.value) isLoading.value = false
  }
}

async function refreshDiscussion() {
  if (!room.value) {
    await loadDiscussion(undefined, { ensurePolling: true })
    return
  }
  const version = loadVersion
  errorMessage.value = ""
  try {
    const currentRoom = room.value
    const page = await listRoomMessages(currentRoom.id, { pageSize: 200 })
    if (version !== loadVersion || isUnmounted.value) return
    messages.value = page.results
    await markCurrentRoomRead(currentRoom, version)
  } catch {
    if (version === loadVersion && !isUnmounted.value) errorMessage.value = "Не удалось обновить обсуждение."
  }
}

async function submitMessage() {
  if (!room.value || !canSend.value) return
  isSending.value = true
  errorMessage.value = ""
  try {
    await createRoomMessage(room.value.id, body.value.trim(), files.value)
    body.value = ""
    files.value = []
    await refreshDiscussion()
  } catch {
    errorMessage.value = "Не удалось отправить сообщение."
  } finally {
    isSending.value = false
  }
}

function handleComposeKeydown(event: KeyboardEvent) {
  if (event.ctrlKey && event.key === "Enter") {
    event.preventDefault()
    void submitMessage()
  }
}

function startPolling() {
  stopPolling()
  refreshTimer = window.setInterval(() => {
    void refreshDiscussion()
  }, 5000)
}

function stopPolling() {
  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
    refreshTimer = null
  }
}

watch(
  () => [props.targetType, props.targetId] as const,
  async () => {
    stopPolling()
    const version = ++loadVersion
    room.value = null
    messages.value = []
    body.value = ""
    files.value = []
    await loadDiscussion(version)
    if (!isUnmounted.value && version === loadVersion) startPolling()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  isUnmounted.value = true
  loadVersion += 1
  stopPolling()
})
</script>

<template>
  <section class="object-discussion">
    <div class="object-discussion__header">
      <h3>{{ title }}</h3>
      <v-btn icon="mdi-refresh" variant="text" density="comfortable" :loading="isLoading" @click="refreshDiscussion" />
    </div>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact">
      {{ errorMessage }}
    </v-alert>

    <div v-if="messages.length" class="object-discussion__messages">
      <article v-for="message in messages" :key="message.id" class="object-discussion__message">
        <div class="object-discussion__meta">
          <strong>{{ userDisplayNameFromFields(message.author_full_name, message.author_username) }}</strong>
          <span>{{ new Date(message.created_at).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit" }) }}</span>
        </div>
        <p v-if="message.body">{{ message.body }}</p>
        <div v-if="message.attachments.length" class="object-discussion__files">
          <a v-for="file in message.attachments" :key="file.id" :href="file.file_url" target="_blank" rel="noreferrer">
            <v-icon icon="mdi-paperclip" size="14" />
            <span>{{ file.original_name }}</span>
          </a>
        </div>
      </article>
    </div>
    <p v-else class="object-discussion__empty">
      {{ isLoading ? "Загрузка..." : "Пока нет сообщений." }}
    </p>

    <div class="object-discussion__compose">
      <v-textarea
        v-model="body"
        density="compact"
        rows="2"
        label="Сообщение"
        @keydown="handleComposeKeydown"
      />
      <v-file-input v-model="files" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы к сообщению" />
      <v-btn
        color="primary"
        prepend-icon="mdi-send-outline"
        :disabled="!canSend"
        :loading="isSending"
        @click="submitMessage"
      >
        Отправить
      </v-btn>
    </div>
  </section>
</template>

<style scoped>
.object-discussion {
  display: grid;
  gap: 10px;
}

.object-discussion__header {
  align-items: center;
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.object-discussion__header h3 {
  color: var(--erp-text-soft);
  font-size: 14px;
  font-weight: 700;
  margin: 0;
}

.object-discussion__messages {
  display: grid;
  gap: 10px;
}

.object-discussion__message {
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  padding: 9px;
}

.object-discussion__meta {
  color: var(--erp-text-muted);
  display: flex;
  font-size: 12px;
  gap: 8px;
  justify-content: space-between;
}

.object-discussion__message p {
  color: var(--erp-text-strong);
  font-size: 13px;
  line-height: 1.4;
  margin: 6px 0 0;
  overflow-wrap: anywhere;
}

.object-discussion__files {
  display: grid;
  gap: 6px;
  margin-top: 8px;
}

.object-discussion__files a {
  align-items: center;
  color: var(--erp-info);
  display: grid;
  font-size: 12px;
  gap: 6px;
  grid-template-columns: auto minmax(0, 1fr);
  text-decoration: none;
}

.object-discussion__files span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.object-discussion__empty {
  color: var(--erp-text-muted);
  font-size: 12px;
  margin: 0;
}

.object-discussion__compose {
  display: grid;
  gap: 8px;
}
</style>
