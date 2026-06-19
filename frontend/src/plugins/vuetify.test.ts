import { readdirSync, readFileSync, statSync } from "node:fs"
import { join, relative } from "node:path"

import { describe, expect, it } from "vitest"

const srcPath = join(process.cwd(), "src")

function vueFiles(path: string): string[] {
  return readdirSync(path).flatMap((entry) => {
    const entryPath = join(path, entry)
    const stats = statSync(entryPath)

    if (stats.isDirectory()) return vueFiles(entryPath)

    return entryPath.endsWith(".vue") ? [entryPath] : []
  })
}

describe("Vuetify drawer defaults", () => {
  it("keeps temporary drawers dismissible with a scrim by default", () => {
    const vuetifyPlugin = readFileSync(join(srcPath, "plugins", "vuetify.ts"), "utf8")
    const drawersWithoutScrim = vueFiles(srcPath)
      .filter((filePath) => readFileSync(filePath, "utf8").includes(":scrim=\"false\""))
      .map((filePath) => relative(srcPath, filePath))

    expect(vuetifyPlugin).toContain("VNavigationDrawer")
    expect(vuetifyPlugin).toContain("scrim: true")
    expect(drawersWithoutScrim).toEqual([])
  })

  it("registers a dark ERP Pulse theme without replacing the light default", () => {
    const vuetifyPlugin = readFileSync(join(srcPath, "plugins", "vuetify.ts"), "utf8")

    expect(vuetifyPlugin).toContain('defaultTheme: "erpPulseLight"')
    expect(vuetifyPlugin).toContain("erpPulseDark")
    expect(vuetifyPlugin).toContain("dark: true")
    expect(vuetifyPlugin).toContain('background: "#1e1e1e"')
    expect(vuetifyPlugin).toContain('surface: "#262626"')
  })
})
