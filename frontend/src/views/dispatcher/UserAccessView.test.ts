import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const view = readFileSync(join(process.cwd(), "src", "views", "dispatcher", "UserAccessView.vue"), "utf8")
const api = readFileSync(join(process.cwd(), "src", "api", "userAccess.ts"), "utf8")

describe("user access management view", () => {
  it("loads access groups and user assignments from the access API", () => {
    expect(api).toContain('"/auth/access-groups/"')
    expect(api).toContain('"/auth/user-access/"')
    expect(api).toContain("updateUserAccessGroups")
    expect(view).toContain("listAccessGroups")
    expect(view).toContain("listUserAccessUsers")
  })

  it("uses full name display helper and gates edits behind users_access actions", () => {
    expect(view).toContain("userDisplayName")
    expect(view).toContain('canActInModule(auth.moduleAccess, "users_access")')
    expect(view).toContain(":disabled=\"isReadOnly\"")
  })

  it("edits both user group assignment and module rules", () => {
    expect(view).toContain("selectedUserGroupIds")
    expect(view).toContain("rulesDraft")
    expect(view).toContain("view_scope")
    expect(view).toContain("action_scope")
    expect(view).toContain("can_delete")
  })
})
