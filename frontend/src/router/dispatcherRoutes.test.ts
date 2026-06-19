import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

import { dispatcherNavItems } from "@/layouts/dispatcherNav"
import { preferredHomePath } from "@/router/roles"

const routerSource = readFileSync(join(process.cwd(), "src", "router", "index.ts"), "utf8")
const workspaceLayoutSource = readFileSync(join(process.cwd(), "src", "layouts", "WorkspaceLayout.vue"), "utf8")

describe("dispatcher navigation", () => {
  it("contains catalog, specification, and warehouse work areas", () => {
    const paths = dispatcherNavItems.map((item) => item.to)

    expect(paths).toContain("/dispatcher/nomenclature")
    expect(paths).not.toContain("/dispatcher/materials")
    expect(paths).not.toContain("/dispatcher/products")
    expect(paths).toContain("/dispatcher/specifications")
    expect(paths).toContain("/dispatcher/warehouses")
    expect(paths).toContain("/dispatcher/stock")
    expect(paths).toContain("/dispatcher/receipts")
    expect(paths).toContain("/dispatcher/production")
    expect(paths).toContain("/employee")
    expect(paths).toContain("/employee/logistics")
    expect(paths).not.toContain("/dispatcher/logistics")
    expect(paths).toContain("/dispatcher/users-access")
    expect(paths).toContain("/employee/repairs")
  })

  it("exposes microelectronics routes and dispatcher navigation", () => {
    const productionIndex = dispatcherNavItems.findIndex((item) => item.to === "/dispatcher/production")
    const microelectronicsIndex = dispatcherNavItems.findIndex((item) => item.to === "/dispatcher/microelectronics")
    const microelectronicsItem = dispatcherNavItems[microelectronicsIndex]

    expect(microelectronicsIndex).toBe(productionIndex + 1)
    expect(microelectronicsItem).toMatchObject({
      title: "Микроэлектроника",
      to: "/dispatcher/microelectronics",
      icon: "mdi-memory",
      group: "Операции",
    })
    expect(routerSource).toContain('path: "microelectronics"')
    expect(routerSource).toContain('name: "dispatcher-microelectronics"')
    expect(routerSource).toContain('name: "employee-microelectronics"')
    expect(routerSource).toContain("MicroelectronicsView")
    expect(routerSource).toContain("MicroelectronicsQueueView")
  })

  it("routes sales users to an existing repair requests page", () => {
    const salesHome = preferredHomePath("sales")

    expect(salesHome).toBe("/employee/repairs")
    expect(routerSource).toContain('path: "repairs"')
    expect(routerSource).toContain('name: "employee-repairs"')
    expect(routerSource).toContain('meta: { module: "repairs", role: ["dispatcher", "employee", "sales"] }')
    expect(dispatcherNavItems).toContainEqual(
      expect.objectContaining({ to: "/employee/repairs", module: "repairs", icon: "mdi-tools" }),
    )
  })

  it("exposes microelectronics through shared module navigation", () => {
    expect(dispatcherNavItems).toContainEqual(
      expect.objectContaining({
        title: "Микроэлектроника",
        to: "/dispatcher/microelectronics",
        icon: "mdi-memory",
        module: "microelectronics",
      }),
    )
  })

  it("keeps employee task workspace in shared navigation for employee users", () => {
    expect(dispatcherNavItems).toContainEqual(
      expect.objectContaining({
        title: "Мои задачи",
        to: "/employee",
        icon: "mdi-clipboard-account-outline",
        role: "employee",
      }),
    )
  })

  it("keeps workspace navigation available on phones", () => {
    expect(workspaceLayoutSource).toContain("mobile-nav")
    expect(workspaceLayoutSource).toContain("mobile-nav-scroll")
    expect(workspaceLayoutSource).toContain(".desktop-nav")
    expect(workspaceLayoutSource).toContain("@media (max-width: 860px)")
  })

  it("exposes user access management as a module route", () => {
    expect(dispatcherNavItems).toContainEqual(
      expect.objectContaining({
        to: "/dispatcher/users-access",
        module: "users_access",
        icon: "mdi-account-key-outline",
      }),
    )
    expect(routerSource).toContain('path: "users-access"')
    expect(routerSource).toContain('name: "dispatcher-users-access"')
    expect(routerSource).toContain("UserAccessView")
  })
})
