import { describe, expect, it } from "vitest"

import { hasRequiredRole, preferredHomePath } from "./roles"

describe("preferredHomePath", () => {
  it("sends dispatchers to the dispatcher workspace", () => {
    expect(preferredHomePath("dispatcher")).toBe("/dispatcher")
  })

  it("prefers the dispatcher workspace for multi-role dispatchers", () => {
    expect(preferredHomePath(["employee", "dispatcher"])).toBe("/dispatcher")
  })

  it("sends employees to the employee workspace", () => {
    expect(preferredHomePath("employee")).toBe("/employee")
  })

  it("sends purchaser-only users to purchases", () => {
    expect(preferredHomePath(["purchaser"])).toBe("/employee/purchases")
  })

  it("sends logistics-only users to logistics", () => {
    expect(preferredHomePath(["logistics"])).toBe("/employee/logistics")
  })

  it("sends sales-only users to repairs", () => {
    expect(preferredHomePath("sales")).toBe("/employee/repairs")
  })

  it("falls back to login for unknown or missing roles", () => {
    expect(preferredHomePath("")).toBe("/login")
    expect(preferredHomePath("superuser")).toBe("/login")
  })
})

describe("hasRequiredRole", () => {
  it("allows a user when any assigned role matches the route requirement", () => {
    expect(hasRequiredRole(["employee", "dispatcher"], "dispatcher")).toBe(true)
  })

  it("keeps legacy single-role checks working", () => {
    expect(hasRequiredRole("dispatcher", "dispatcher")).toBe(true)
  })

  it("rejects users without the required role", () => {
    expect(hasRequiredRole(["employee"], "dispatcher")).toBe(false)
  })

  it("allows a user when a route accepts any of several roles", () => {
    expect(hasRequiredRole(["purchaser"], ["employee", "purchaser"])).toBe(true)
  })

  it("allows sales users on sales routes", () => {
    expect(hasRequiredRole(["sales"], "sales")).toBe(true)
  })

  it("allows multi-role users when sales is one accepted route role", () => {
    expect(hasRequiredRole(["employee", "sales"], ["employee", "sales"])).toBe(true)
  })
})
