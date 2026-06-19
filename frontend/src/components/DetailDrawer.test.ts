import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const component = readFileSync(join(process.cwd(), "src", "components", "DetailDrawer.vue"), "utf8")

describe("DetailDrawer template", () => {
  it("provides the shared right-side object drawer shell", () => {
    expect(component).toContain("<v-navigation-drawer")
    expect(component).toContain('class="app-detail-drawer"')
    expect(component).toContain('location="right"')
    expect(component).toContain("temporary")
    expect(component).toContain(":width=\"width\"")
    expect(component).toContain("app-detail-drawer__header")
    expect(component).toContain("app-detail-drawer__eyebrow")
    expect(component).toContain("{{ title }}")
    expect(component).toContain("{{ subtitle }}")
    expect(component).toContain('<slot name="meta"')
    expect(component).toContain('<slot name="actions"')
    expect(component).toContain('<slot name="tabs"')
    expect(component).toContain("app-detail-drawer__content")
  })

  it("owns the shared drawer tab accent styling", () => {
    expect(component).toContain(".app-detail-drawer__tabs :deep(.v-tabs)")
    expect(component).toContain(".app-detail-drawer__tabs :deep(.v-tab--selected)")
    expect(component).toContain("color: var(--erp-brand-hover)")
    expect(component).toContain(".app-detail-drawer__tabs :deep(.v-tab__slider)")
    expect(component).toContain("background: var(--erp-brand)")
  })
})
