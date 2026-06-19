<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { listUsers, type Employee } from "@/api/accounts"
import {
  addRoomParticipant,
  createDirectRoom,
  createGroupRoom,
  createRoomMessage,
  listRoomMessages,
  listRoomsPage,
  markRoomRead,
  type ChatMessage,
  type ChatRoom,
} from "@/api/messaging"
import EmptyState from "@/components/EmptyState.vue"
import PageHeader from "@/components/PageHeader.vue"
import { userDisplayName, userDisplayNameFromFields } from "@/utils/users"

type ChatRoomCategory = "all" | "group" | "direct" | "task"

const rooms = ref<ChatRoom[]>([])
const users = ref<Employee[]>([])
const selectedRoom = ref<ChatRoom | null>(null)
const messages = ref<ChatMessage[]>([])
const search = ref("")
const body = ref("")
const files = ref<File[]>([])
const errorMessage = ref("")
const isLoadingRooms = ref(false)
const isLoadingMessages = ref(false)
const isSending = ref(false)
const isGroupOpen = ref(false)
const directUserId = ref<number | null>(null)
const groupTitle = ref("")
const groupParticipants = ref<number[]>([])
const activeRoomCategory = ref<ChatRoomCategory>("all")
const taskParticipantUserId = ref<number | null>(null)
const isTaskParticipantOpen = ref(false)
const isAddingTaskParticipant = ref(false)
const isUnmounted = ref(false)
let refreshTimer: number | null = null
let loadVersion = 0

const canSend = computed(() => Boolean(body.value.trim() || files.value.length))
const userOptions = computed(() =>
  users.value.map((user) => ({
    title: userDisplayName(user),
    value: user.id,
  })),
)
const taskParticipantOptions = computed(() => {
  const existingUserIds = new Set(selectedRoom.value?.participants.map((participant) => participant.user) ?? [])
  return users.value
    .filter((user) => !existingUserIds.has(user.id))
    .map((user) => ({
      title: userDisplayName(user),
      value: user.id,
    }))
})
const filteredRooms = computed(() => rooms.value.filter((room) => roomMatchesCategory(room, activeRoomCategory.value)))
const chatRoomCategories = computed(() => [
  { value: "all" as const, label: "Все", unreadCount: unreadCountForCategory("all") },
  { value: "group" as const, label: "Групповые", unreadCount: unreadCountForCategory("group") },
  { value: "direct" as const, label: "Личные", unreadCount: unreadCountForCategory("direct") },
  { value: "task" as const, label: "Чаты задач", unreadCount: unreadCountForCategory("task") },
])
const participantNames = computed(() => {
  if (!selectedRoom.value) return ""
  return selectedRoom.value.participants.map((participant) => userDisplayNameFromFields(participant.full_name, participant.username)).join(", ")
})
const canAddTaskParticipant = computed(() => Boolean(selectedRoom.value && canManageTaskParticipants(selectedRoom.value)))

function isTaskRoom(room: ChatRoom) {
  return room.room_type === "object" && Boolean(room.target?.type?.endsWith("_task"))
}

function canManageTaskParticipants(room: ChatRoom) {
  return room.room_type === "object" && room.target?.type === "production_task"
}

function roomMatchesCategory(room: ChatRoom, category: ChatRoomCategory) {
  if (category === "direct") return room.room_type === "direct"
  if (category === "group") return room.room_type === "group"
  if (category === "task") return isTaskRoom(room)
  return true
}

function unreadCountForCategory(category: ChatRoomCategory) {
  return rooms.value
    .filter((room) => roomMatchesCategory(room, category))
    .reduce((total, room) => total + room.unread_count, 0)
}

function setRoomCategory(category: ChatRoomCategory) {
  activeRoomCategory.value = category
  if (selectedRoom.value && !roomMatchesCategory(selectedRoom.value, category)) closeSelectedRoom()
}

function mergeActivatorProps(...props: Array<Record<string, unknown>>) {
  return Object.assign({}, ...props)
}

async function loadRooms() {
  isLoadingRooms.value = true
  errorMessage.value = ""
  try {
    const page = await listRoomsPage({
      pageSize: 200,
      search: search.value,
      ordering: "-updated_at",
    })
    if (isUnmounted.value) return
    rooms.value = page.results
    if (selectedRoom.value) {
      const currentRoom = page.results.find((room) => room.id === selectedRoom.value?.id)
      if (currentRoom) selectedRoom.value = currentRoom
    }
  } catch {
    if (!isUnmounted.value) errorMessage.value = "Не удалось загрузить чаты."
  } finally {
    if (!isUnmounted.value) isLoadingRooms.value = false
  }
}

async function loadUsers() {
  users.value = await listUsers()
}

async function markSelectedRead(room: ChatRoom, version: number) {
  try {
    const readRoom = await markRoomRead(room.id)
    if (version === loadVersion && !isUnmounted.value) selectedRoom.value = readRoom
    await loadRooms()
  } catch {
    if (version === loadVersion && !isUnmounted.value) {
      errorMessage.value = "Сообщения загружены, но не удалось отметить чат прочитанным."
    }
  }
}

async function loadMessages(version = ++loadVersion) {
  const currentRoom = selectedRoom.value
  if (!currentRoom) return
  isLoadingMessages.value = true
  errorMessage.value = ""
  try {
    const page = await listRoomMessages(currentRoom.id, { pageSize: 200 })
    if (version !== loadVersion || isUnmounted.value) return
    messages.value = page.results
    await markSelectedRead(currentRoom, version)
  } catch {
    if (version === loadVersion && !isUnmounted.value) errorMessage.value = "Не удалось загрузить сообщения."
  } finally {
    if (version === loadVersion && !isUnmounted.value) isLoadingMessages.value = false
  }
}

async function selectRoom(room: ChatRoom) {
  selectedRoom.value = room
  messages.value = []
  body.value = ""
  files.value = []
  taskParticipantUserId.value = null
  isTaskParticipantOpen.value = false
  const version = ++loadVersion
  await loadMessages(version)
  if (version === loadVersion && !isUnmounted.value) startPolling()
}

function closeSelectedRoom() {
  selectedRoom.value = null
  messages.value = []
  body.value = ""
  files.value = []
  taskParticipantUserId.value = null
  isTaskParticipantOpen.value = false
  loadVersion += 1
  stopPolling()
}

async function refreshOpenRoom() {
  if (!selectedRoom.value) {
    await loadRooms()
    return
  }
  const version = loadVersion
  try {
    await loadMessages(version)
    await loadRooms()
  } catch {
    if (version === loadVersion && !isUnmounted.value) errorMessage.value = "Не удалось обновить чат."
  }
}

async function openDirectRoom() {
  if (!directUserId.value) return
  errorMessage.value = ""
  try {
    const room = await createDirectRoom(directUserId.value)
    directUserId.value = null
    await loadRooms()
    await selectRoom(room)
  } catch {
    errorMessage.value = "Не удалось создать личный чат."
  }
}

async function submitGroup() {
  if (!groupTitle.value.trim()) return
  errorMessage.value = ""
  try {
    const room = await createGroupRoom({
      title: groupTitle.value.trim(),
      participants: groupParticipants.value,
    })
    groupTitle.value = ""
    groupParticipants.value = []
    isGroupOpen.value = false
    await loadRooms()
    await selectRoom(room)
  } catch {
    errorMessage.value = "Не удалось создать групповой чат."
  }
}

async function submitMessage() {
  if (!selectedRoom.value || !canSend.value) return
  isSending.value = true
  errorMessage.value = ""
  try {
    await createRoomMessage(selectedRoom.value.id, body.value.trim(), files.value)
    body.value = ""
    files.value = []
    await loadMessages()
  } catch {
    errorMessage.value = "Не удалось отправить сообщение."
  } finally {
    isSending.value = false
  }
}

async function addTaskRoomParticipant() {
  if (!selectedRoom.value || !canAddTaskParticipant.value || !taskParticipantUserId.value) return
  isAddingTaskParticipant.value = true
  errorMessage.value = ""
  try {
    selectedRoom.value = await addRoomParticipant(selectedRoom.value.id, taskParticipantUserId.value)
    taskParticipantUserId.value = null
    isTaskParticipantOpen.value = false
    await loadRooms()
  } catch {
    errorMessage.value = "Не удалось добавить участника в чат задачи."
  } finally {
    isAddingTaskParticipant.value = false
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
    void refreshOpenRoom()
  }, 5000)
}

function stopPolling() {
  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
    refreshTimer = null
  }
}

onMounted(async () => {
  await Promise.all([loadRooms(), loadUsers()])
})

onBeforeUnmount(() => {
  isUnmounted.value = true
  loadVersion += 1
  stopPolling()
})
</script>

<template>
  <section class="chats-page">
    <PageHeader title="Чаты">
      <template #actions>
        <v-btn icon="mdi-refresh" variant="text" :loading="isLoadingRooms" @click="loadRooms" />
      </template>
    </PageHeader>

    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="chats-alert">
      {{ errorMessage }}
    </v-alert>

    <div class="chats-layout">
      <aside class="chats-sidebar">
        <div class="chats-actions">
          <v-text-field
            v-model="search"
            density="compact"
            hide-details
            label="Поиск"
            prepend-inner-icon="mdi-magnify"
            @keyup.enter="loadRooms"
          />
          <div class="chat-category-tabs" role="tablist" aria-label="Фильтр чатов">
            <button
              v-for="category in chatRoomCategories"
              :key="category.value"
              class="chat-category-tab"
              :class="{ 'chat-category-tab--active': activeRoomCategory === category.value }"
              type="button"
              @click="setRoomCategory(category.value)"
            >
              <span>{{ category.label }}</span>
              <span v-if="category.unreadCount" class="chat-category-badge">{{ category.unreadCount }}</span>
            </button>
          </div>
          <v-select
            v-model="directUserId"
            :items="userOptions"
            clearable
            density="compact"
            hide-details
            label="Личный чат"
            @update:model-value="openDirectRoom"
          />
          <v-btn prepend-icon="mdi-account-group-outline" variant="tonal" @click="isGroupOpen = true">
            Группа
          </v-btn>
        </div>

        <div v-if="filteredRooms.length" class="chat-room-list">
          <button
            v-for="room in filteredRooms"
            :key="room.id"
            class="chat-room"
            :class="{ 'chat-room--active': selectedRoom?.id === room.id, 'chat-room--unread': room.unread_count > 0 }"
            type="button"
            @click="selectRoom(room)"
          >
            <span>{{ room.display_title }}</span>
            <v-chip v-if="room.unread_count" size="x-small" color="primary">{{ room.unread_count }}</v-chip>
            <small>{{ room.last_message?.body || "Пока нет сообщений" }}</small>
          </button>
        </div>
        <EmptyState v-else title="Чаты не найдены" text="В этой категории пока нет диалогов." />
      </aside>

      <main class="chat-window" :class="{ 'chat-window--open': selectedRoom }">
        <template v-if="selectedRoom">
          <div class="chat-window__header">
            <div class="chat-window__title">
              <h2>{{ selectedRoom.display_title }}</h2>
              <p>{{ participantNames }}</p>
            </div>
            <div class="chat-window__header-actions">
              <v-menu v-if="canAddTaskParticipant" v-model="isTaskParticipantOpen" :close-on-content-click="false" location="bottom end">
                <template #activator="{ props: menuProps }">
                  <v-tooltip text="Добавить участника" location="bottom">
                    <template #activator="{ props: tooltipProps }">
                      <v-btn
                        v-bind="mergeActivatorProps(menuProps, tooltipProps)"
                        icon="mdi-at"
                        variant="text"
                        aria-label="Добавить участника"
                      />
                    </template>
                  </v-tooltip>
                </template>
                <div class="task-participant-menu">
                  <v-select
                    v-model="taskParticipantUserId"
                    :items="taskParticipantOptions"
                    density="compact"
                    hide-details
                    label="Пользователь"
                  />
                  <v-btn
                    color="primary"
                    :disabled="!taskParticipantUserId"
                    :loading="isAddingTaskParticipant"
                    @click="addTaskRoomParticipant"
                  >
                    Добавить
                  </v-btn>
                </div>
              </v-menu>
              <v-btn icon="mdi-refresh" variant="text" :loading="isLoadingMessages" @click="refreshOpenRoom" />
              <v-btn class="chat-window__close" icon="mdi-close" variant="text" aria-label="Закрыть чат" @click="closeSelectedRoom" />
            </div>
          </div>

          <div class="chat-window__messages">
            <article v-for="message in messages" :key="message.id" class="chat-message">
              <div class="chat-message__meta">
                <strong>{{ userDisplayNameFromFields(message.author_full_name, message.author_username) }}</strong>
                <span>{{ new Date(message.created_at).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit" }) }}</span>
              </div>
              <p v-if="message.body">{{ message.body }}</p>
              <div v-if="message.attachments.length" class="chat-message__files">
                <a v-for="file in message.attachments" :key="file.id" :href="file.file_url" target="_blank" rel="noreferrer">
                  <v-icon icon="mdi-paperclip" size="14" />
                  <span>{{ file.original_name }}</span>
                </a>
              </div>
            </article>
            <p v-if="!messages.length && !isLoadingMessages" class="chat-window__empty">
              Пока нет сообщений.
            </p>
          </div>

          <div class="chat-compose">
            <v-textarea
              v-model="body"
              density="compact"
              rows="2"
              label="Сообщение"
              @keydown="handleComposeKeydown"
            />
            <v-file-input v-model="files" density="compact" multiple prepend-icon="mdi-paperclip" label="Файлы" />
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
        </template>

        <EmptyState
          v-else
          title="Выберите чат"
          text="Откройте уже созданный диалог или начните новый."
        />
      </main>
    </div>

    <v-dialog v-model="isGroupOpen" max-width="560">
      <v-card>
        <v-card-title>Новая группа</v-card-title>
        <v-card-text class="group-form">
          <v-text-field v-model="groupTitle" label="Название" />
          <v-select v-model="groupParticipants" :items="userOptions" multiple chips label="Участники" />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="isGroupOpen = false">Отмена</v-btn>
          <v-btn color="primary" :disabled="!groupTitle.trim()" @click="submitGroup">Создать</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </section>
</template>

<style scoped>
.chats-page {
  box-sizing: border-box;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  height: calc(100vh - 108px);
  margin: 0 auto;
  max-width: 1440px;
  min-height: 0;
  padding: 24px 18px 36px;
  width: 100%;
}

.chats-alert {
  margin-bottom: 12px;
}

.chats-layout {
  display: grid;
  gap: 14px;
  grid-template-columns: 320px minmax(0, 1fr);
  min-height: 0;
}

.chats-sidebar,
.chat-window {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
}

.chats-sidebar {
  align-content: start;
  display: grid;
  gap: 10px;
  grid-template-rows: auto minmax(0, 1fr);
  min-height: 0;
  padding: 12px;
}

.chats-actions,
.chat-room-list,
.group-form {
  display: grid;
  gap: 8px;
}

.chat-category-tabs {
  align-items: center;
  display: flex;
  gap: 16px;
  min-width: 0;
  overflow-x: auto;
  padding: 2px 0 4px;
}

.chat-category-tab {
  align-items: center;
  background: transparent;
  border: 0;
  color: var(--erp-text-muted);
  cursor: pointer;
  display: inline-flex;
  flex: 0 0 auto;
  font: inherit;
  font-size: 13px;
  gap: 4px;
  min-height: 24px;
  padding: 0;
  white-space: nowrap;
}

.chat-category-tab:hover,
.chat-category-tab--active {
  color: var(--erp-text-strong);
  font-weight: 700;
}

.chat-category-badge {
  align-items: center;
  background: var(--erp-danger-border-strong);
  border-radius: 999px;
  color: var(--erp-on-brand);
  display: inline-flex;
  font-size: 11px;
  font-weight: 700;
  height: 18px;
  justify-content: center;
  min-width: 18px;
  padding: 0 5px;
}

.chat-room-list {
  align-content: start;
  overflow: auto;
}

.chat-room {
  align-self: start;
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  color: var(--erp-text-strong);
  cursor: pointer;
  display: grid;
  gap: 3px;
  grid-template-columns: minmax(0, 1fr) auto;
  padding: 10px;
  text-align: left;
}

.chat-room:hover {
  background: var(--erp-surface-subtle);
}

.chat-room span,
.chat-room small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-room small {
  color: var(--erp-text-muted);
  font-size: 12px;
  grid-column: 1 / -1;
}

.chat-room--active {
  border-color: var(--erp-info);
  box-shadow: var(--erp-shadow-focus-info);
}

.chat-room--unread {
  background: var(--erp-info-soft);
  border-color: var(--erp-info-border);
  font-weight: 700;
}

.chat-window {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  min-height: 0;
  min-width: 0;
}

.chat-window__header {
  align-items: center;
  border-bottom: 1px solid var(--erp-border-muted);
  display: flex;
  gap: 12px;
  justify-content: space-between;
  padding: 14px;
}

.chat-window__header-actions {
  align-items: center;
  display: flex;
  gap: 4px;
}

.chat-window__title {
  min-width: 0;
}

.chat-window__close {
  display: none;
}

.chat-window__header h2 {
  font-size: 18px;
  margin: 0;
}

.chat-window__header p {
  color: var(--erp-text-muted);
  font-size: 12px;
  margin: 4px 0 0;
  max-width: 720px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task-participant-menu {
  background: var(--erp-surface);
  border: 1px solid var(--erp-border-ui);
  border-radius: 8px;
  box-shadow: var(--erp-shadow-floating);
  display: grid;
  gap: 8px;
  min-width: 260px;
  padding: 10px;
}

.chat-window__messages {
  align-content: start;
  display: grid;
  gap: 10px;
  min-height: 0;
  overflow: auto;
  padding: 14px;
}

.chat-window__empty {
  color: var(--erp-text-muted);
  font-size: 12px;
  margin: 0;
}

.chat-message {
  border: 1px solid var(--erp-border-muted);
  border-radius: 8px;
  padding: 10px;
}

.chat-message__meta {
  color: var(--erp-text-muted);
  display: flex;
  font-size: 12px;
  gap: 8px;
  justify-content: space-between;
}

.chat-message p {
  color: var(--erp-text-strong);
  font-size: 13px;
  line-height: 1.4;
  margin: 6px 0 0;
  overflow-wrap: anywhere;
}

.chat-message__files {
  display: grid;
  gap: 6px;
  margin-top: 8px;
}

.chat-message__files a {
  align-items: center;
  color: var(--erp-info);
  display: grid;
  font-size: 12px;
  gap: 6px;
  grid-template-columns: auto minmax(0, 1fr);
  text-decoration: none;
}

.chat-message__files span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-compose {
  border-top: 1px solid var(--erp-border-muted);
  display: grid;
  gap: 8px;
  padding: 14px;
}

@media (max-width: 900px) {
  .chats-layout {
    grid-template-columns: 1fr;
  }

  .chat-window {
    display: none;
  }

  .chat-window--open {
    box-shadow: var(--erp-shadow-floating-strong);
    display: grid;
    inset: 116px 10px 12px;
    min-height: 0;
    position: fixed;
    z-index: 20;
  }

  .chat-window__close {
    display: inline-flex;
  }
}
</style>
