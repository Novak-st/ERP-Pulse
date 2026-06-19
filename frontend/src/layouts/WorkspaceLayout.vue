<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { useTheme } from "vuetify"

import { listRoomsPage } from "@/api/messaging"
import pulseLogoUrl from "@/assets/brand/pulse_logo_no_fon.png"
import AppToasts from "@/components/AppToasts.vue"
import { allNavItems } from "@/layouts/dispatcherNav"
import { canViewModule } from "@/router/access"
import { hasRequiredRole, hasRole } from "@/router/roles"
import { useAuthStore } from "@/stores/auth"

type WorkspaceTheme = "light" | "dark"

const THEME_STORAGE_KEY = "erp_pulse_theme"
const auth = useAuthStore()
const router = useRouter()
const vuetifyTheme = useTheme()
const chatUnreadCount = ref(0)
const isNavRail = ref(localStorage.getItem("erp_pulse_nav_rail") === "true")
const workspaceTheme = ref<WorkspaceTheme>(localStorage.getItem(THEME_STORAGE_KEY) === "dark" ? "dark" : "light")
let chatUnreadTimer: number | null = null

const userRoles = computed(() => auth.currentUser?.roles ?? auth.currentUser?.role)
const isDispatcher = computed(() => hasRole(userRoles.value, "dispatcher"))
const title = computed(() => (isDispatcher.value ? "Диспетчер" : "Сотрудник"))
const isDarkTheme = computed(() => workspaceTheme.value === "dark")
const themeToggleIcon = computed(() => (isDarkTheme.value ? "mdi-weather-sunny" : "mdi-weather-night"))
const themeToggleTooltip = computed(() => (isDarkTheme.value ? "Светлая тема" : "Темная тема"))
const moduleAccess = computed(() => auth.moduleAccess)
const navItems = computed(() =>
  allNavItems.filter((item) => (
    item.module ? canViewModule(moduleAccess.value, item.module) : hasRequiredRole(userRoles.value, item.role)
  )),
)
const navSections = computed(() => {
  const sections: { title: string; items: typeof navItems.value }[] = []
  navItems.value.forEach((item) => {
    const sectionTitle = item.group ?? "Навигация"
    let section = sections.find((row) => row.title === sectionTitle)
    if (!section) {
      section = { title: sectionTitle, items: [] }
      sections.push(section)
    }
    section.items.push(item)
  })
  return sections
})
const chatUnreadBadgeContent = computed(() => (chatUnreadCount.value > 99 ? "99+" : String(chatUnreadCount.value)))

function logout() {
  auth.logout()
  router.push({ name: "login" })
}

function isChatNavItem(to: string) {
  return to.endsWith("/chats")
}

function isHomeNavItem(to: string) {
  return to === "/dispatcher" || to === "/employee"
}

function toggleNavRail() {
  isNavRail.value = !isNavRail.value
  localStorage.setItem("erp_pulse_nav_rail", String(isNavRail.value))
}

function applyWorkspaceTheme(mode: WorkspaceTheme) {
  workspaceTheme.value = mode
  vuetifyTheme.global.name.value = mode === "dark" ? "erpPulseDark" : "erpPulseLight"
  document.documentElement.dataset.erpTheme = mode
}

function toggleWorkspaceTheme() {
  const nextTheme = isDarkTheme.value ? "light" : "dark"

  applyWorkspaceTheme(nextTheme)
  localStorage.setItem(THEME_STORAGE_KEY, nextTheme)
}

async function loadChatUnreadCount() {
  try {
    const page = await listRoomsPage({ pageSize: 200, ordering: "-updated_at" })
    chatUnreadCount.value = page.results.reduce((total, room) => total + room.unread_count, 0)
  } catch {
    // Keep the last known count on transient API errors.
  }
}

function startChatUnreadPolling() {
  stopChatUnreadPolling()
  chatUnreadTimer = window.setInterval(() => {
    void loadChatUnreadCount()
  }, 5000)
}

function stopChatUnreadPolling() {
  if (chatUnreadTimer !== null) {
    window.clearInterval(chatUnreadTimer)
    chatUnreadTimer = null
  }
}

applyWorkspaceTheme(workspaceTheme.value)

onMounted(() => {
  void loadChatUnreadCount()
  startChatUnreadPolling()
})
onBeforeUnmount(() => {
  stopChatUnreadPolling()
})
watch(
  () => router.currentRoute.value.fullPath,
  () => {
    void loadChatUnreadCount()
  },
)
</script>

<template>
  <div class="workspace-main">
    <v-app-bar color="surface" elevation="0" border>
      <v-app-bar-title>
        <div class="brand">
          <img class="brand-logo" :src="pulseLogoUrl" alt="Pulse ERP" />
        </div>
      </v-app-bar-title>

      <v-spacer />

      <div class="user-box">
        <span>{{ auth.userDisplayName }}</span>
        <v-chip size="small" variant="tonal">{{ title }}</v-chip>
      </div>

      <v-tooltip :text="themeToggleTooltip">
        <template #activator="{ props }">
          <v-btn
            v-bind="props"
            :icon="themeToggleIcon"
            variant="text"
            aria-label="Переключить тему"
            @click="toggleWorkspaceTheme"
          />
        </template>
      </v-tooltip>

      <v-tooltip text="Профиль">
        <template #activator="{ props }">
          <v-btn
            v-bind="props"
            icon="mdi-account-circle-outline"
            variant="text"
            :to="{ name: 'profile' }"
            aria-label="Профиль"
          />
        </template>
      </v-tooltip>

      <v-btn icon="mdi-logout" variant="text" aria-label="Выйти" @click="logout" />
    </v-app-bar>

    <v-navigation-drawer class="desktop-nav" permanent :rail="isNavRail" rail-width="72" :width="isNavRail ? 72 : 238">
      <div class="sidebar" :class="{ 'sidebar--rail': isNavRail }">
        <div class="sidebar-header">
          <v-tooltip :text="isNavRail ? 'Развернуть меню' : 'Свернуть до иконок'" location="end">
            <template #activator="{ props }">
              <v-btn
                v-bind="props"
                class="sidebar-toggle"
                :icon="isNavRail ? 'mdi-chevron-right' : 'mdi-chevron-left'"
                size="small"
                variant="text"
                :aria-label="isNavRail ? 'Развернуть меню' : 'Свернуть меню до иконок'"
                @click="toggleNavRail"
              />
            </template>
          </v-tooltip>
        </div>
        <section v-for="section in navSections" :key="section.title" class="sidebar-section">
          <div class="sidebar-section__title" :aria-hidden="isNavRail">{{ section.title }}</div>
          <v-list density="compact" nav>
            <v-list-item
              v-for="item in section.items"
              :key="item.to"
              :aria-label="item.title"
              :exact="isHomeNavItem(item.to)"
              :prepend-icon="item.icon"
              :title="isNavRail ? undefined : item.title"
              :to="item.to"
            >
              <template v-if="isChatNavItem(item.to) && chatUnreadCount" #append>
                <v-badge
                  color="primary"
                  inline
                  :content="chatUnreadBadgeContent"
                  aria-label="Непрочитанные сообщения"
                />
              </template>
            </v-list-item>
          </v-list>
        </section>
      </div>
    </v-navigation-drawer>

    <nav class="mobile-nav" aria-label="Мобильная навигация">
      <div class="mobile-nav-scroll">
        <v-btn
          v-for="item in navItems"
          :key="item.to"
          :prepend-icon="item.icon"
          :to="item.to"
          class="mobile-nav-item"
          density="comfortable"
          size="small"
          variant="text"
        >
          {{ item.title }}
          <v-badge
            v-if="isChatNavItem(item.to) && chatUnreadCount"
            color="primary"
            inline
            :content="chatUnreadBadgeContent"
            aria-label="Непрочитанные сообщения"
          />
        </v-btn>
      </div>
    </nav>

    <v-main class="workspace-surface">
      <div class="workspace-panel">
        <router-view />
      </div>
    </v-main>

    <app-toasts />
  </div>
</template>

<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
}

.brand-logo {
  display: block;
  width: 148px;
  height: 48px;
  object-fit: contain;
}

.user-box {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--erp-text-nav);
  font-size: 14px;
}

.sidebar {
  padding: 12px 12px;
}

.sidebar-header {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 8px;
}

.sidebar--rail {
  box-sizing: border-box;
  width: 72px;
  padding-inline: 8px;
}

.sidebar--rail .sidebar-header {
  justify-content: center;
}

.desktop-nav {
  transition: width 180ms ease, transform 180ms ease;
}

.sidebar--rail :deep(.v-list-item) {
  align-items: center;
  display: flex;
  justify-content: center;
  margin-inline: 0;
  min-height: 40px;
  padding-inline: 0;
  width: 56px;
}

.desktop-nav :deep(.v-list) {
  background: transparent;
  padding-block: 2px;
}

.desktop-nav :deep(.v-list-item) {
  border-radius: 8px !important;
  margin-block: 3px;
  min-height: 38px;
  padding-inline: 10px 12px;
  transition:
    width 180ms ease,
    padding 180ms ease,
    background-color 160ms ease,
    box-shadow 160ms ease,
    color 160ms ease;
}

.desktop-nav :deep(.v-list-item--active) {
  background: var(--erp-brand) !important;
  color: var(--erp-on-brand) !important;
  box-shadow: var(--erp-shadow-brand);
}

.desktop-nav :deep(.v-list-item--active .v-icon),
.desktop-nav :deep(.v-list-item--active .v-list-item-title) {
  color: var(--erp-on-brand) !important;
  opacity: 1;
}

.desktop-nav .sidebar--rail :deep(.v-list-item) {
  background: transparent !important;
  box-shadow: none;
  padding-inline: 0;
  width: 56px;
}

.sidebar--rail :deep(.v-list-item__prepend) {
  align-items: center;
  align-self: center;
  justify-content: center;
  margin-inline-end: 0;
  min-width: 40px;
  width: 40px;
}

.sidebar--rail :deep(.v-list-item--active .v-list-item__prepend) {
  height: 40px;
  background: var(--erp-brand);
  border-radius: 10px;
  box-shadow: var(--erp-shadow-brand-compact);
}

.sidebar--rail :deep(.v-list-item__content),
.sidebar--rail :deep(.v-list-item__spacer) {
  display: none;
}

.sidebar-section + .sidebar-section {
  margin-top: 12px;
}

.sidebar-section__title {
  color: var(--erp-muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0;
  line-height: 16px;
  overflow: hidden;
  padding: 0 10px 4px;
  transition: opacity 160ms ease, color 160ms ease;
  white-space: nowrap;
}

.sidebar--rail .sidebar-section__title {
  opacity: 0;
  padding-inline: 0;
  visibility: hidden;
}

.mobile-nav {
  background: var(--erp-surface);
  border-bottom: 1px solid var(--erp-border);
  display: none;
  position: sticky;
  top: 64px;
  z-index: 6;
}

.mobile-nav-scroll {
  display: flex;
  gap: 4px;
  overflow-x: auto;
  padding: 8px 10px;
  scrollbar-width: none;
}

.mobile-nav-scroll::-webkit-scrollbar {
  display: none;
}

.mobile-nav-item {
  flex: 0 0 auto;
}

.workspace-surface {
  background: var(--erp-surface-hover);
  border-left: 1px solid var(--erp-border);
}

.workspace-panel {
  box-sizing: border-box;
  min-height: calc(100vh - 64px - 42px);
  margin: 18px 18px 24px;
  background: var(--erp-surface);
  border: 1px solid var(--erp-border);
  border-radius: 8px;
  box-shadow: var(--erp-shadow-panel);
}

@media (max-width: 860px) {
  .desktop-nav {
    display: none;
  }

  .mobile-nav {
    display: block;
  }

  .user-box span {
    display: none;
  }

  .brand-logo {
    width: 118px;
    height: 40px;
  }

  .workspace-surface {
    border-left: 0;
  }

  .workspace-panel {
    min-height: calc(100vh - 64px - 48px);
    margin: 10px;
  }
}
</style>
