import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const layoutPath = join(process.cwd(), "src", "layouts", "WorkspaceLayout.vue")
const layout = readFileSync(layoutPath, "utf8")

describe("WorkspaceLayout", () => {
  it("lets users collapse the desktop navigation to icons", () => {
    expect(layout).toContain("isNavRail")
    expect(layout).toContain('localStorage.getItem("erp_pulse_nav_rail")')
    expect(layout).toContain('localStorage.setItem("erp_pulse_nav_rail"')
    expect(layout).toContain(':rail="isNavRail"')
    expect(layout).toContain(':width="isNavRail ? 72 : 238"')
    expect(layout).toContain(":title=\"isNavRail ? undefined : item.title\"")
    expect(layout).toContain('class="sidebar-toggle"')
    expect(layout).toContain('@click="toggleNavRail"')
  })

  it("lets users switch between light and dark themes from the app bar", () => {
    expect(layout).toContain('import { useTheme } from "vuetify"')
    expect(layout).toContain('const THEME_STORAGE_KEY = "erp_pulse_theme"')
    expect(layout).toContain("isDarkTheme")
    expect(layout).toContain("applyWorkspaceTheme")
    expect(layout).toContain("toggleWorkspaceTheme")
    expect(layout).toContain('localStorage.getItem(THEME_STORAGE_KEY)')
    expect(layout).toContain('localStorage.setItem(THEME_STORAGE_KEY')
    expect(layout).toContain('document.documentElement.dataset.erpTheme = mode')
    expect(layout).toContain('aria-label="Переключить тему"')
    expect(layout).toContain('@click="toggleWorkspaceTheme"')
  })

  it("keeps rail icons centered and avoids matching home routes on every page", () => {
    expect(layout).toContain("function isHomeNavItem")
    expect(layout).toContain(':exact="isHomeNavItem(item.to)"')
    expect(layout).toContain(':aria-hidden="isNavRail"')
    expect(layout).not.toContain('v-if="!isNavRail" class="sidebar-section__title"')
    expect(layout).toContain(".sidebar--rail :deep(.v-list-item)")
    expect(layout).toContain("width: 56px;")
    expect(layout).not.toContain("margin-inline: auto;")
    expect(layout).toContain("box-sizing: border-box;")
    expect(layout).toContain("width: 72px;")
    expect(layout).toContain("padding-inline: 8px;")
    expect(layout).toContain("margin-inline: 0;")
    expect(layout).toContain(".desktop-nav .sidebar--rail :deep(.v-list-item)")
    expect(layout).toContain("background: transparent !important;")
    expect(layout).toContain("box-shadow: none;")
    expect(layout).toContain(".sidebar--rail :deep(.v-list-item--active .v-list-item__prepend)")
    expect(layout).toContain("height: 40px;")
    expect(layout).toContain("background: var(--erp-brand);")
    expect(layout).toContain(".sidebar--rail :deep(.v-list-item__content)")
    expect(layout).toContain("display: none;")
    expect(layout).toContain(".sidebar--rail .sidebar-section__title")
    expect(layout).toContain("visibility: hidden;")
    expect(layout).toContain("transition: opacity 160ms ease, color 160ms ease;")
  })

  it("frames the workspace and active nav item like a focused work surface", () => {
    expect(layout).toContain('<v-main class="workspace-surface">')
    expect(layout).toContain(".workspace-surface")
    expect(layout).toContain("border-left: 1px solid var(--erp-border);")
    expect(layout).toContain("box-sizing: border-box;")
    expect(layout).toContain("min-height: calc(100vh - 64px - 42px);")
    expect(layout).toContain(".desktop-nav :deep(.v-list-item--active)")
    expect(layout).toContain("box-shadow: var(--erp-shadow-brand);")
    expect(layout).toContain(".desktop-nav :deep(.v-list-item--active .v-icon)")
  })

  it("builds workspace navigation from module access", () => {
    expect(layout).toContain('import { allNavItems } from "@/layouts/dispatcherNav"')
    expect(layout).toContain('import { canViewModule } from "@/router/access"')
    expect(layout).toContain("const moduleAccess = computed(() => auth.moduleAccess)")
    expect(layout).toContain("allNavItems.filter")
    expect(layout).toContain("canViewModule(moduleAccess.value, item.module)")
    expect(layout).not.toContain("isDispatcher.value\n    ? dispatcherNavItems")
    expect(layout).not.toContain(": dispatcherNavItems")
  })
})
