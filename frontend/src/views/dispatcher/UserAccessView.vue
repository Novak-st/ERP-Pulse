<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue"

import {
  createAccessGroup,
  listAccessGroups,
  listUserAccessUsers,
  updateAccessGroup,
  updateUserAccessGroups,
  type AccessGroup,
  type AccessGroupRule,
  type UserAccessUser,
} from "@/api/userAccess"
import { canActInModule } from "@/router/access"
import { useAuthStore } from "@/stores/auth"
import { userDisplayName } from "@/utils/users"

const auth = useAuthStore()

const groups = ref<AccessGroup[]>([])
const users = ref<UserAccessUser[]>([])
const selectedGroupId = ref<number | null>(null)
const selectedUserId = ref<number | null>(null)
const selectedUserGroupIds = ref<number[]>([])
const rulesDraft = ref<AccessGroupRule[]>([])
const userSearch = ref("")
const isLoading = ref(false)
const isSavingUser = ref(false)
const isSavingGroup = ref(false)
const errorMessage = ref("")
const successMessage = ref("")

const groupForm = reactive({
  name: "",
  code: "",
  description: "",
  is_active: true,
})

const scopeOptions = [
  { title: "Нет", value: "none" },
  { title: "Свои", value: "own" },
  { title: "Все", value: "all" },
]

const moduleTitles: Record<string, string> = {
  production: "Производство",
  microelectronics: "Микроэлектроника",
  purchases: "Закупки",
  logistics: "Логистика",
  repairs: "Ремонт",
  inventory: "Остатки",
  catalog: "Номенклатура",
  specifications: "Спецификации",
  warehouses: "Склады",
  receipts: "Приемки",
  chats: "Чаты",
  users_access: "Права",
}

const selectedGroup = computed(() => groups.value.find((group) => group.id === selectedGroupId.value) ?? null)
const selectedUser = computed(() => users.value.find((user) => user.id === selectedUserId.value) ?? null)
const isReadOnly = computed(() => !canActInModule(auth.moduleAccess, "users_access"))
const activeGroups = computed(() => groups.value.filter((group) => group.is_active))
const filteredUsers = computed(() => {
  const needle = userSearch.value.trim().toLowerCase()
  if (!needle) return users.value
  return users.value.filter((user) => {
    const label = `${userDisplayName(user)} ${user.username} ${user.roles.join(" ")}`.toLowerCase()
    return label.includes(needle)
  })
})

function moduleTitle(module: string, fallback = "") {
  return moduleTitles[module] ?? fallback ?? module
}

function copyGroupToForm(group: AccessGroup | null) {
  if (!group) {
    groupForm.name = ""
    groupForm.code = ""
    groupForm.description = ""
    groupForm.is_active = true
    rulesDraft.value = []
    return
  }
  groupForm.name = group.name
  groupForm.code = group.code
  groupForm.description = group.description
  groupForm.is_active = group.is_active
  rulesDraft.value = group.rules
    .map((rule) => ({ ...rule }))
    .sort((left, right) => left.module.localeCompare(right.module))
}

function selectUser(user: UserAccessUser) {
  selectedUserId.value = user.id
  selectedUserGroupIds.value = [...user.access_group_ids]
}

function newGroup() {
  selectedGroupId.value = null
  copyGroupToForm(null)
}

function groupPayload() {
  return {
    name: groupForm.name,
    code: groupForm.code,
    description: groupForm.description,
    is_active: groupForm.is_active,
    rules: rulesDraft.value.map((rule) => ({
      module: rule.module,
      view_scope: rule.view_scope,
      action_scope: rule.action_scope,
      can_delete: rule.can_delete,
    })),
  }
}

async function loadData() {
  isLoading.value = true
  errorMessage.value = ""
  try {
    const [loadedGroups, loadedUsers] = await Promise.all([
      listAccessGroups(),
      listUserAccessUsers(),
    ])
    groups.value = loadedGroups
    users.value = loadedUsers
    if (!selectedGroupId.value && loadedGroups.length > 0) selectedGroupId.value = loadedGroups[0].id
    if (!selectedUserId.value && loadedUsers.length > 0) selectUser(loadedUsers[0])
    copyGroupToForm(selectedGroup.value)
  } catch {
    errorMessage.value = "Не удалось загрузить настройки доступа."
  } finally {
    isLoading.value = false
  }
}

async function saveUserGroups() {
  if (!selectedUser.value) return
  isSavingUser.value = true
  errorMessage.value = ""
  successMessage.value = ""
  try {
    const updatedUser = await updateUserAccessGroups(selectedUser.value.id, selectedUserGroupIds.value)
    const index = users.value.findIndex((user) => user.id === updatedUser.id)
    if (index >= 0) users.value[index] = updatedUser
    selectedUserGroupIds.value = [...updatedUser.access_group_ids]
    successMessage.value = "Группы пользователя сохранены."
  } catch {
    errorMessage.value = "Не удалось сохранить группы пользователя."
  } finally {
    isSavingUser.value = false
  }
}

async function saveGroup() {
  if (!groupForm.name.trim() || !groupForm.code.trim()) return
  isSavingGroup.value = true
  errorMessage.value = ""
  successMessage.value = ""
  try {
    const savedGroup = selectedGroup.value
      ? await updateAccessGroup(selectedGroup.value.id, groupPayload())
      : await createAccessGroup(groupPayload())
    const index = groups.value.findIndex((group) => group.id === savedGroup.id)
    if (index >= 0) groups.value[index] = savedGroup
    else groups.value.push(savedGroup)
    groups.value.sort((left, right) => left.name.localeCompare(right.name))
    selectedGroupId.value = savedGroup.id
    copyGroupToForm(savedGroup)
    successMessage.value = "Группа доступа сохранена."
  } catch {
    errorMessage.value = "Не удалось сохранить группу доступа."
  } finally {
    isSavingGroup.value = false
  }
}

watch(selectedGroup, copyGroupToForm)

onMounted(loadData)
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Управление доступом</h1>
      </div>
      <v-btn color="primary" prepend-icon="mdi-refresh" :loading="isLoading" @click="loadData">
        Обновить
      </v-btn>
    </div>

    <v-alert v-if="isReadOnly" type="info" variant="tonal" density="compact" class="mb-4">
      У вас доступ только на просмотр. Изменение групп и правил недоступно.
    </v-alert>
    <v-alert v-if="errorMessage" type="error" variant="tonal" density="compact" class="mb-4">
      {{ errorMessage }}
    </v-alert>
    <v-alert v-if="successMessage" type="success" variant="tonal" density="compact" class="mb-4">
      {{ successMessage }}
    </v-alert>

    <v-row>
      <v-col cols="12" lg="4">
        <v-card class="dense-table access-panel">
          <v-card-title class="panel-title">
            <span>Пользователи</span>
            <span class="panel-count">{{ filteredUsers.length }}</span>
          </v-card-title>
          <v-card-text>
            <v-text-field
              v-model="userSearch"
              density="compact"
              hide-details
              label="Поиск"
              prepend-inner-icon="mdi-magnify"
            />
          </v-card-text>
          <v-table density="compact">
            <tbody>
              <tr
                v-for="user in filteredUsers"
                :key="user.id"
                class="clickable-row"
                :class="{ selected: user.id === selectedUserId }"
                @click="selectUser(user)"
              >
                <td>
                  <div class="user-name">{{ userDisplayName(user) }}</div>
                  <div class="muted">{{ user.roles.join(", ") }}</div>
                </td>
                <td class="text-right">
                  <v-chip size="small" variant="tonal">{{ user.access_group_ids.length }}</v-chip>
                </td>
              </tr>
            </tbody>
          </v-table>
        </v-card>
      </v-col>

      <v-col cols="12" lg="3">
        <v-card class="dense-table access-panel">
          <v-card-title class="panel-title">
            <span>Группы пользователя</span>
          </v-card-title>
          <v-card-text v-if="selectedUser">
            <div class="selected-heading">{{ userDisplayName(selectedUser) }}</div>
            <v-checkbox
              v-for="group in activeGroups"
              :key="group.id"
              v-model="selectedUserGroupIds"
              :value="group.id"
              :disabled="isReadOnly"
              density="compact"
              hide-details
              :label="group.name"
            />
            <v-btn
              block
              class="mt-4"
              color="primary"
              prepend-icon="mdi-content-save"
              :disabled="isReadOnly"
              :loading="isSavingUser"
              @click="saveUserGroups"
            >
              Сохранить пользователя
            </v-btn>
          </v-card-text>
        </v-card>
      </v-col>

      <v-col cols="12" lg="5">
        <v-card class="dense-table access-panel">
          <v-card-title class="panel-title">
            <span>Группа доступа</span>
            <v-btn size="small" variant="tonal" prepend-icon="mdi-plus" :disabled="isReadOnly" @click="newGroup">
              Новая
            </v-btn>
          </v-card-title>
          <v-card-text>
            <v-select
              v-model="selectedGroupId"
              :items="groups"
              item-title="name"
              item-value="id"
              density="compact"
              label="Выбранная группа"
            />
            <v-row>
              <v-col cols="12" md="7">
                <v-text-field v-model="groupForm.name" :disabled="isReadOnly" label="Название" density="compact" />
              </v-col>
              <v-col cols="12" md="5">
                <v-text-field v-model="groupForm.code" :disabled="isReadOnly" label="Код" density="compact" />
              </v-col>
              <v-col cols="12">
                <v-textarea v-model="groupForm.description" :disabled="isReadOnly" label="Описание" rows="2" density="compact" />
              </v-col>
              <v-col cols="12">
                <v-switch v-model="groupForm.is_active" :disabled="isReadOnly" color="primary" label="Активна" hide-details />
              </v-col>
            </v-row>
          </v-card-text>
          <v-table density="compact" class="rules-table">
            <thead>
              <tr>
                <th>Окно</th>
                <th>Чтение</th>
                <th>Действия</th>
                <th>Удаление</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="rule in rulesDraft" :key="rule.module">
                <td>{{ moduleTitle(rule.module, rule.module_label) }}</td>
                <td>
                  <v-select
                    v-model="rule.view_scope"
                    :items="scopeOptions"
                    :disabled="isReadOnly"
                    density="compact"
                    hide-details
                  />
                </td>
                <td>
                  <v-select
                    v-model="rule.action_scope"
                    :items="scopeOptions"
                    :disabled="isReadOnly"
                    density="compact"
                    hide-details
                  />
                </td>
                <td>
                  <v-checkbox v-model="rule.can_delete" :disabled="isReadOnly" density="compact" hide-details />
                </td>
              </tr>
            </tbody>
          </v-table>
          <v-card-actions>
            <v-spacer />
            <v-btn
              color="primary"
              prepend-icon="mdi-content-save"
              :disabled="isReadOnly || !groupForm.name || !groupForm.code"
              :loading="isSavingGroup"
              @click="saveGroup"
            >
              Сохранить группу
            </v-btn>
          </v-card-actions>
        </v-card>
      </v-col>
    </v-row>
  </section>
</template>

<style scoped>
.access-panel {
  height: 100%;
}

.panel-title {
  align-items: center;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.panel-count,
.muted {
  color: var(--erp-text-muted);
  font-size: 13px;
}

.selected-heading,
.user-name {
  font-weight: 600;
}

.selected-heading {
  margin-bottom: 10px;
}

.clickable-row.selected {
  background: var(--erp-info-muted);
}

.rules-table :deep(td),
.rules-table :deep(th) {
  min-width: 92px;
  vertical-align: middle;
}

.rules-table :deep(td:first-child),
.rules-table :deep(th:first-child) {
  min-width: 150px;
}
</style>
