import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const componentPath = join(process.cwd(), "src", "components", "ObjectDiscussion.vue")
const component = readFileSync(componentPath, "utf8")

describe("ObjectDiscussion", () => {
  it("uses the shared messaging APIs for object discussions", () => {
    expect(component).toContain("createObjectRoom")
    expect(component).toContain("listRoomMessages")
    expect(component).toContain("createRoomMessage")
    expect(component).toContain("markRoomRead")
  })

  it("polls while mounted and clears polling when inactive", () => {
    expect(component).toContain("window.setInterval")
    expect(component).toContain("window.clearInterval")
    expect(component).toContain("isUnmounted")
    expect(component).toContain("if (!isUnmounted.value && version === loadVersion) startPolling()")
    expect(component).toContain("await loadDiscussion(undefined, { ensurePolling: true })")
  })

  it("accepts typed object target props and reads paginated messages", () => {
    expect(component).toContain("targetType: ChatTargetType")
    expect(component).toContain("targetId: number")
    expect(component).toContain(".results")
  })

  it("sends messages with Ctrl+Enter and leaves Enter for new lines", () => {
    expect(component).toContain("function handleComposeKeydown")
    expect(component).toContain("event.ctrlKey")
    expect(component).toContain('event.key === "Enter"')
    expect(component).toContain("event.preventDefault()")
    expect(component).toContain("void submitMessage()")
    expect(component).toContain("@keydown=\"handleComposeKeydown\"")
    expect(component).not.toContain("@keyup.enter")
    expect(component).not.toContain("@keydown.enter.prevent")
  })

  it("marks rooms read without blocking visible messages", () => {
    expect(component).toContain("async function markCurrentRoomRead")
    expect(component).toContain("catch {")
    expect(component).toContain("messages.value = page.results")
  })
})
