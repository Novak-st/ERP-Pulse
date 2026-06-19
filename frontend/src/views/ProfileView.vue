<script setup lang="ts">
import { computed, ref, watch } from "vue"

import {
  changePasswordRequest,
  updateCurrentUserRequest,
  type CurrentUser,
} from "@/api/auth"
import { useAuthStore } from "@/stores/auth"
import { useToastStore } from "@/stores/toasts"
import { userDisplayName } from "@/utils/users"

const auth = useAuthStore()
const toasts = useToastStore()

const fullName = ref("")
const username = ref("")
const currentPassword = ref("")
const newPassword = ref("")
const repeatPassword = ref("")
const isSavingProfile = ref(false)
const isChangingPassword = ref(false)
const profileError = ref("")
const passwordError = ref("")

const roleLabels: Record<string, string> = {
  dispatcher: "Диспетчер",
  employee: "Сотрудник",
  purchaser: "Закупки",
  logistics: "Логистика",
  sales: "Продажи",
}

const moduleLabels: Record<string, string> = {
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
  users_access: "Права доступа",
}

const scopeLabels: Record<string, string> = {
  none: "Нет",
  own: "Свои",
  all: "Все",
}

const pageTitle = computed(() => userDisplayName(auth.currentUser, "Профиль"))
const roles = computed(() => auth.currentUser?.roles ?? (auth.currentUser?.role ? [auth.currentUser.role] : []))
const rolesText = computed(() => roles.value.map((role) => roleLabels[role] ?? role).join(", ") || "-")
const accessRows = computed(() =>
  Object.values(auth.moduleAccess)
    .filter((access) => access.view_scope !== "none" || access.action_scope !== "none" || access.can_delete)
    .sort((left, right) =>
      (moduleLabels[left.module] ?? left.module).localeCompare(moduleLabels[right.module] ?? right.module, "ru"),
    ),
)

function applyUser(user: CurrentUser | null) {
  fullName.value = user?.full_name ?? ""
  username.value = user?.username ?? ""
}

function extractError(error: unknown, fallback: string) {
  const responseData = (error as { response?: { data?: Record<string, unknown> } }).response?.data
  if (!responseData) return fallback
  const firstValue = Object.values(responseData)[0]
  if (Array.isArray(firstValue) && firstValue.length > 0) return String(firstValue[0])
  if (typeof firstValue === "string") return firstValue
  return fallback
}

async function saveProfile() {
  isSavingProfile.value = true
  profileError.value = ""
  try {
    const updatedUser = await updateCurrentUserRequest({
      full_name: fullName.value.trim(),
      username: username.value.trim(),
    })
    auth.currentUser = { ...updatedUser, access: auth.moduleAccess }
    toasts.success("Профиль сохранен.")
  } catch (error) {
    profileError.value = extractError(error, "Не удалось сохранить профиль.")
  } finally {
    isSavingProfile.value = false
  }
}

async function changePassword() {
  passwordError.value = ""
  if (newPassword.value !== repeatPassword.value) {
    passwordError.value = "Новый пароль и повтор не совпадают."
    return
  }

  isChangingPassword.value = true
  try {
    await changePasswordRequest({
      current_password: currentPassword.value,
      new_password: newPassword.value,
    })
    currentPassword.value = ""
    newPassword.value = ""
    repeatPassword.value = ""
    toasts.success("Пароль изменен.")
  } catch (error) {
    passwordError.value = extractError(error, "Не удалось изменить пароль.")
  } finally {
    isChangingPassword.value = false
  }
}

watch(
  () => auth.currentUser,
  (user) => applyUser(user),
  { immediate: true },
)
</script>

<template>
  <section class="page-wrap">
    <div class="toolbar-row">
      <div>
        <h1 class="page-title">Профиль</h1>
        <p class="profile-subtitle">{{ pageTitle }}</p>
      </div>
    </div>

    <div class="profile-grid">
      <v-card class="profile-card">
        <v-card-title>Аккаунт</v-card-title>
        <v-card-text>
          <v-alert v-if="profileError" type="error" variant="tonal" density="compact" class="mb-3">
            {{ profileError }}
          </v-alert>

          <v-form class="profile-form" @submit.prevent="saveProfile">
            <v-text-field v-model="fullName" label="ФИО" autocomplete="name" />
            <v-text-field v-model="username" label="Логин" autocomplete="username" />
            <div class="profile-actions">
              <v-btn color="primary" type="submit" prepend-icon="mdi-content-save" :loading="isSavingProfile">
                Сохранить
              </v-btn>
            </div>
          </v-form>
        </v-card-text>
      </v-card>

      <v-card class="profile-card">
        <v-card-title>Пароль</v-card-title>
        <v-card-text>
          <v-alert v-if="passwordError" type="error" variant="tonal" density="compact" class="mb-3">
            {{ passwordError }}
          </v-alert>

          <v-form class="profile-form" @submit.prevent="changePassword">
            <v-text-field
              v-model="currentPassword"
              label="Текущий пароль"
              type="password"
              autocomplete="current-password"
            />
            <v-text-field
              v-model="newPassword"
              label="Новый пароль"
              type="password"
              autocomplete="new-password"
            />
            <v-text-field
              v-model="repeatPassword"
              label="Повтор нового пароля"
              type="password"
              autocomplete="new-password"
            />
            <div class="profile-actions">
              <v-btn color="primary" type="submit" prepend-icon="mdi-lock-reset" :loading="isChangingPassword">
                Изменить пароль
              </v-btn>
            </div>
          </v-form>
        </v-card-text>
      </v-card>
    </div>

    <v-card class="profile-card mt-4">
      <v-card-title>Права доступа</v-card-title>
      <v-card-text>
        <v-text-field :model-value="rolesText" label="Роли" readonly hide-details class="mb-4" />
        <v-table density="compact">
          <thead>
            <tr>
              <th>Модуль</th>
              <th>Просмотр</th>
              <th>Действия</th>
              <th>Удаление</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in accessRows" :key="row.module">
              <td>{{ moduleLabels[row.module] ?? row.module }}</td>
              <td>{{ scopeLabels[row.view_scope] ?? row.view_scope }}</td>
              <td>{{ scopeLabels[row.action_scope] ?? row.action_scope }}</td>
              <td>{{ row.can_delete ? "Да" : "Нет" }}</td>
            </tr>
          </tbody>
        </v-table>
        <div v-if="accessRows.length === 0" class="profile-empty">Активных прав доступа нет.</div>
      </v-card-text>
    </v-card>
  </section>
</template>

<style scoped>
.profile-subtitle {
  color: var(--erp-muted);
  margin: 4px 0 0;
}

.profile-grid {
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.profile-card {
  border: 1px solid var(--erp-border);
  box-shadow: var(--erp-shadow-xs);
}

.profile-form {
  display: grid;
  gap: 10px;
}

.profile-actions {
  display: flex;
  justify-content: flex-end;
}

.profile-empty {
  border: 1px dashed var(--erp-border-strong);
  border-radius: 8px;
  color: var(--erp-muted);
  margin-top: 12px;
  padding: 14px;
  text-align: center;
}

@media (max-width: 860px) {
  .profile-grid {
    grid-template-columns: 1fr;
  }
}
</style>
