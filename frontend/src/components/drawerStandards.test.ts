import { existsSync, readFileSync, readdirSync, statSync } from "node:fs"
import { join, relative } from "node:path"

import { describe, expect, it } from "vitest"

const projectRoot = join(process.cwd(), "..")
const srcRoot = join(process.cwd(), "src")

function vueFiles(dir: string): string[] {
  return readdirSync(dir)
    .flatMap((entry) => {
      const path = join(dir, entry)
      const stat = statSync(path)
      if (stat.isDirectory()) return vueFiles(path)
      return path.endsWith(".vue") ? [path] : []
    })
}

function source(path: string) {
  return readFileSync(path, "utf8")
}

function projectPath(path: string) {
  return relative(process.cwd(), path).replace(/\\/g, "/")
}

describe("drawer standards guardrails", () => {
  it("keeps object detail drawers on the shared DetailDrawer shell", () => {
    const allowedRawDrawerFiles = [
      "src/components/DetailDrawer.vue",
      "src/components/HistoryDrawer.vue",
      "src/layouts/WorkspaceLayout.vue",
      "src/views/dispatcher/ProductionOrderDetailView.vue",
      "src/views/employee/MicroelectronicsQueueView.vue",
      "src/views/employee/MyTasksView.vue",
    ]

    const filesWithRawDrawers = vueFiles(srcRoot)
      .filter((path) => source(path).includes("<v-navigation-drawer"))
      .map(projectPath)
      .sort()

    expect(filesWithRawDrawers).toEqual(allowedRawDrawerFiles.sort())
  })

  it("keeps drawer tab visuals owned by DetailDrawer", () => {
    const allowedTabSkinFile = "src/components/DetailDrawer.vue"
    const forbiddenTabSkins = [
      /request-detail-tabs/,
      /\.v-tab--selected/,
      /\.v-tab__slider/,
      /:deep\(\.v-tabs(?:\s|[).#:])/,
      /:deep\(\.v-tab(?:\s|[).#:])/,
    ]

    const filesWithLocalTabSkins = vueFiles(srcRoot)
      .filter((path) => projectPath(path) !== allowedTabSkinFile)
      .filter((path) => forbiddenTabSkins.some((pattern) => pattern.test(source(path))))
      .map(projectPath)

    expect(filesWithLocalTabSkins).toEqual([])
  })

  it("documents the automated drawer guardrail for future work", () => {
    const agentsPath = join(projectRoot, "AGENTS.md")

    expect(existsSync(agentsPath)).toBe(true)
    expect(source(agentsPath)).toContain("frontend/src/components/drawerStandards.test.ts")
  })
})
