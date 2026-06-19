import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "ChatsView.vue")
const view = readFileSync(viewPath, "utf8")
const routerPath = join(process.cwd(), "src", "router", "index.ts")
const router = readFileSync(routerPath, "utf8")
const navPath = join(process.cwd(), "src", "layouts", "dispatcherNav.ts")
const nav = readFileSync(navPath, "utf8")
const layoutPath = join(process.cwd(), "src", "layouts", "WorkspaceLayout.vue")
const layout = readFileSync(layoutPath, "utf8")

describe("ChatsView", () => {
  it("uses messaging APIs for rooms, direct chats, groups, messages, and read state", () => {
    expect(view).toContain("listRoomsPage")
    expect(view).toContain("createDirectRoom")
    expect(view).toContain("createGroupRoom")
    expect(view).toContain("listRoomMessages")
    expect(view).toContain("createRoomMessage")
    expect(view).toContain("markRoomRead")
  })

  it("reads messages from the paginated response", () => {
    expect(view).toContain("page.results")
  })

  it("sends messages with Ctrl+Enter and leaves Enter for new lines", () => {
    expect(view).toContain("function handleComposeKeydown")
    expect(view).toContain("event.ctrlKey")
    expect(view).toContain('event.key === "Enter"')
    expect(view).toContain("event.preventDefault()")
    expect(view).toContain("void submitMessage()")
    expect(view).toContain("@keydown=\"handleComposeKeydown\"")
    expect(view).not.toContain("@keydown.enter.prevent")
  })

  it("polls while a room is open and displays unread counts", () => {
    expect(view).toContain("window.setInterval")
    expect(view).toContain("window.clearInterval")
    expect(view).toContain("room.unread_count")
    expect(view).toContain("chat-room--unread")
  })

  it("adds chats routes and navigation", () => {
    expect(router).toContain("ChatsView")
    expect(router).toContain("dispatcher-chats")
    expect(router).toContain("employee-chats")
    expect(nav).toContain("/employee/chats")
    expect(nav).toContain("mdi-message-text-outline")
    expect(layout).toContain("allNavItems")
    expect(layout).toContain("isChatNavItem")
  })

  it("allows object discussions for production orders", () => {
    const messagingApiPath = join(process.cwd(), "src", "api", "messaging.ts")
    const messagingApi = readFileSync(messagingApiPath, "utf8")

    expect(messagingApi).toContain('"production_order"')
  })

  it("shows aggregate unread chat count in the workspace navigation", () => {
    expect(layout).toContain("listRoomsPage")
    expect(layout).toContain("chatUnreadCount")
    expect(layout).toContain("room.unread_count")
    expect(layout).toContain("isChatNavItem")
    expect(layout).toContain("<v-badge")
  })

  it("opens the selected chat above the list on tablet screens", () => {
    expect(view).toContain("function closeSelectedRoom")
    expect(view).toContain(":class=\"{ 'chat-window--open': selectedRoom }\"")
    expect(view).toContain("chat-window__close")
    expect(view).toContain("@media (max-width: 900px)")
    expect(view).toContain(".chat-window--open")
    expect(view).toContain("position: fixed")
  })

  it("keeps the composer visible while chat lists and messages scroll", () => {
    expect(view).toContain(".chats-page {\n  box-sizing: border-box;\n  display: grid;")
    expect(view).toContain("grid-template-rows: auto minmax(0, 1fr);")
    expect(view).toContain("height: calc(100vh - 108px)")
    expect(view).toContain(".chats-layout {\n  display: grid;\n  gap: 14px;\n  grid-template-columns: 320px minmax(0, 1fr);\n  min-height: 0")
    expect(view).toContain(".chat-room-list {\n  align-content: start;\n  overflow: auto")
    expect(view).toContain(".chat-window {\n  display: grid;\n  grid-template-rows: auto minmax(0, 1fr) auto;\n  min-height: 0")
    expect(view).toContain(".chat-window__messages {\n  align-content: start;\n  display: grid;\n  gap: 10px;\n  min-height: 0;\n  overflow: auto")
  })

  it("keeps chat room cards compact in tall sidebars", () => {
    expect(view).toContain(".chat-room-list {\n  align-content: start;\n  overflow: auto")
    expect(view).toContain(".chat-room {\n  align-self: start;")
  })

  it("separates all, group, personal, and task chats with compact filters", () => {
    expect(view).toContain("activeRoomCategory")
    expect(view).toContain("filteredRooms")
    expect(view).toContain("room.room_type === \"direct\"")
    expect(view).toContain("room.room_type === \"group\"")
    expect(view).toContain("isTaskRoom")
    expect(view).toContain("room.target?.type?.endsWith(\"_task\")")
    expect(view).toContain("Все")
    expect(view).toContain("Групповые")
    expect(view).toContain("Личные")
    expect(view).toContain("Чаты задач")
  })

  it("shows participant display names in the chat header", () => {
    expect(view).toContain("participantNames")
    expect(view).toContain("selectedRoom.value.participants.map")
    expect(view).toContain("userDisplayNameFromFields(participant.full_name, participant.username")
    expect(view).not.toContain("selectedRoom.participants.length")
  })

  it("allows adding users to production task chats with an @ action", () => {
    expect(view).toContain("addRoomParticipant")
    expect(view).toContain("canAddTaskParticipant")
    expect(view).toContain("taskParticipantUserId")
    expect(view).toContain("addTaskRoomParticipant")
    expect(view).toContain("mdi-at")
  })
})
