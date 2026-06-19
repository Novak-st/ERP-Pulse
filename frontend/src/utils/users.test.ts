import { describe, expect, it } from "vitest"

import { userDisplayName, userDisplayNameFromFields } from "./users"

describe("user display helpers", () => {
  it("prefers full_name and falls back to username", () => {
    expect(userDisplayName({ full_name: "Иван Петров", username: "ivan.p" })).toBe("Иван Петров")
    expect(userDisplayName({ full_name: "", username: "ivan.p" })).toBe("ivan.p")
    expect(userDisplayName(null)).toBe("-")
  })

  it("formats separate full name and username fields", () => {
    expect(userDisplayNameFromFields("Мария Сидорова", "m.sidorova")).toBe("Мария Сидорова")
    expect(userDisplayNameFromFields("", "m.sidorova")).toBe("m.sidorova")
    expect(userDisplayNameFromFields("", "", "Система")).toBe("Система")
  })
})
