import { existsSync, readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const profilePath = join(process.cwd(), "src", "views", "ProfileView.vue")
const authApiPath = join(process.cwd(), "src", "api", "auth.ts")
const routerPath = join(process.cwd(), "src", "router", "index.ts")
const layoutPath = join(process.cwd(), "src", "layouts", "WorkspaceLayout.vue")

describe("profile account page", () => {
  it("has API methods for updating the current user and changing password", () => {
    const api = readFileSync(authApiPath, "utf8")

    expect(api).toContain("updateCurrentUserRequest")
    expect(api).toContain('http.patch<CurrentUser>("/auth/me/"')
    expect(api).toContain("changePasswordRequest")
    expect(api).toContain('http.post("/auth/me/password/"')
  })

  it("is available from the top app bar without adding a sidebar navigation item", () => {
    const router = readFileSync(routerPath, "utf8")
    const layout = readFileSync(layoutPath, "utf8")

    expect(router).toContain('path: "/profile"')
    expect(router).toContain("ProfileView")
    expect(layout).toContain('icon="mdi-account-circle-outline"')
    expect(layout).toContain(':to="{ name: \'profile\' }"')
    expect(layout).not.toContain('title: "Профиль"')
  })

  it("renders editable account fields, password form, and read-only access information", () => {
    expect(existsSync(profilePath)).toBe(true)
    const view = readFileSync(profilePath, "utf8")

    expect(view).toContain("updateCurrentUserRequest")
    expect(view).toContain("changePasswordRequest")
    expect(view).toContain("fullName")
    expect(view).toContain("username")
    expect(view).toContain("currentPassword")
    expect(view).toContain("newPassword")
    expect(view).toContain("Права доступа")
    expect(view).toContain("auth.moduleAccess")
    expect(view).toContain("readonly")
  })
})
