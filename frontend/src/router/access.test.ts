import { describe, expect, it } from "vitest"

import {
  canActInModule,
  canDeleteInModule,
  canViewModule,
  isModuleReadOnly,
  moduleActionScope,
  moduleHomePath,
  type EffectiveAccess,
} from "./access"

const access: EffectiveAccess = {
  production: { module: "production", view_scope: "all", action_scope: "none", can_delete: false },
  purchases: { module: "purchases", view_scope: "own", action_scope: "own", can_delete: false },
  logistics: { module: "logistics", view_scope: "none", action_scope: "none", can_delete: false },
}

function visibleModule(module: string): EffectiveAccess {
  return {
    [module]: { module, view_scope: "all", action_scope: "none", can_delete: false },
  }
}

describe("module access helpers", () => {
  it("checks view, action, and delete scopes", () => {
    expect(canViewModule(access, "production")).toBe(true)
    expect(canActInModule(access, "production")).toBe(false)
    expect(canViewModule(access, "purchases")).toBe(true)
    expect(canActInModule(access, "purchases")).toBe(true)
    expect(canViewModule(access, "logistics")).toBe(false)
    expect(canDeleteInModule(access, "purchases")).toBe(false)
    expect(canViewModule(access, "repairs")).toBe(false)
    expect(canActInModule(access, "repairs")).toBe(false)
    expect(canDeleteInModule(access, "repairs")).toBe(false)
  })

  it("returns action scopes and detects read-only module access", () => {
    expect(moduleActionScope(access, "production")).toBe("none")
    expect(moduleActionScope(access, "purchases")).toBe("own")
    expect(moduleActionScope(access, "repairs")).toBe("none")
    expect(moduleActionScope(null, "purchases")).toBe("none")
    expect(isModuleReadOnly(access, "production")).toBe(true)
    expect(isModuleReadOnly(access, "purchases")).toBe(false)
    expect(isModuleReadOnly(access, "logistics")).toBe(false)
    expect(isModuleReadOnly(undefined, "purchases")).toBe(false)
  })

  it("chooses a preferred home from visible modules", () => {
    expect(moduleHomePath(access)).toBe("/dispatcher/production")
    expect(moduleHomePath({ purchases: access.purchases })).toBe("/employee/purchases")
    expect(moduleHomePath({})).toBe("/login")
  })

  it("keeps the employee task workspace as the employee home", () => {
    expect(moduleHomePath(access, "employee")).toBe("/employee")
    expect(moduleHomePath(access, ["dispatcher", "employee"])).toBe("/dispatcher/production")
  })

  it.each([
    ["production", "/dispatcher/production"],
    ["microelectronics", "/dispatcher/microelectronics"],
    ["purchases", "/employee/purchases"],
    ["logistics", "/employee/logistics"],
    ["repairs", "/employee/repairs"],
    ["inventory", "/dispatcher/stock"],
    ["catalog", "/dispatcher/nomenclature"],
    ["specifications", "/dispatcher/specifications"],
    ["warehouses", "/dispatcher/warehouses"],
    ["receipts", "/dispatcher/receipts"],
    ["chats", "/employee/chats"],
    ["users_access", "/dispatcher/users-access"],
  ])("maps visible %s access to an existing home route", (module, path) => {
    expect(moduleHomePath(visibleModule(module))).toBe(path)
  })
})
