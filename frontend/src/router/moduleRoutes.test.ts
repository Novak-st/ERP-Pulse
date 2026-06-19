import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const routerSource = readFileSync(join(process.cwd(), "src", "router", "index.ts"), "utf8")
const loginSource = readFileSync(join(process.cwd(), "src", "views", "auth", "LoginView.vue"), "utf8")

function routeBlock(routeName: string) {
  const routeStart = routerSource.indexOf(`name: "${routeName}"`)
  expect(routeStart).toBeGreaterThan(-1)

  const routeEnd = routerSource.indexOf("\n      },", routeStart)
  expect(routeEnd).toBeGreaterThan(routeStart)

  return routerSource.slice(routeStart, routeEnd)
}

function expectRouteModule(routeName: string, module: string) {
  expect(routeBlock(routeName)).toContain(`module: "${module}"`)
}

describe("module route metadata", () => {
  it.each([
    ["dispatcher-production", "production"],
    ["dispatcher-dashboard", "production"],
    ["dispatcher-production-new", "production"],
    ["dispatcher-production-edit", "production"],
    ["dispatcher-production-detail", "production"],
    ["dispatcher-microelectronics", "microelectronics"],
    ["employee-microelectronics", "microelectronics"],
    ["dispatcher-purchases", "purchases"],
    ["employee-purchases", "purchases"],
    ["dispatcher-logistics", "logistics"],
    ["employee-logistics", "logistics"],
    ["dispatcher-repairs", "repairs"],
    ["employee-repairs", "repairs"],
    ["dispatcher-stock", "inventory"],
    ["dispatcher-nomenclature", "catalog"],
    ["dispatcher-materials", "catalog"],
    ["dispatcher-products", "catalog"],
    ["dispatcher-specifications", "specifications"],
    ["dispatcher-warehouses", "warehouses"],
    ["dispatcher-receipts", "receipts"],
    ["dispatcher-chats", "chats"],
    ["employee-chats", "chats"],
  ])("marks %s with %s module access", (routeName, module) => {
    expectRouteModule(routeName, module)
  })

  it("checks module access before falling back to legacy role compatibility", () => {
    const moduleGuardIndex = routerSource.indexOf("canViewModule(auth.moduleAccess")
    const modulePassIndex = routerSource.indexOf("if (requiredModule) return true")
    const roleGuardIndex = routerSource.indexOf("if (!hasRequiredRole")

    expect(routerSource).toContain('import { canViewModule, moduleHomePath } from "./access"')
    expect(moduleGuardIndex).toBeGreaterThan(-1)
    expect(modulePassIndex).toBeGreaterThan(moduleGuardIndex)
    expect(roleGuardIndex).toBeGreaterThan(modulePassIndex)
    expect(routerSource).toContain("return moduleHomePath(auth.moduleAccess, auth.currentUser.roles ?? auth.currentUser.role)")
  })

  it("uses module access for home redirects after authentication", () => {
    expect(routerSource).toContain('redirect: "/login"')
    expect(routerSource).toContain("return auth.currentUser ? moduleHomePath(auth.moduleAccess, auth.currentUser.roles ?? auth.currentUser.role) : true")
    expect(loginSource).toContain('import { moduleHomePath } from "@/router/access"')
    expect(loginSource).toContain("router.push(moduleHomePath(auth.moduleAccess, auth.currentUser?.roles ?? auth.currentUser?.role))")
    expect(loginSource).not.toContain("preferredHomePath")
  })
})
