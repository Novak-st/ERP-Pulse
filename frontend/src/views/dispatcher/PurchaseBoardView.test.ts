import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "PurchaseBoardView.vue")
const view = readFileSync(viewPath, "utf8")

describe("PurchaseBoardView purchase line form", () => {
  it("uses searchable item autocomplete and loads a large item page", () => {
    expect(view).toContain("listItemsPage")
    expect(view).toContain("pageSize: 1000")
    expect(view).toContain("emptyNumberToNull")

    const itemModelIndex = view.indexOf(":model-value=\"emptyNumberToNull(line.item)\"")
    expect(itemModelIndex).toBeGreaterThan(-1)
    const controlStart = view.lastIndexOf("<v-autocomplete", itemModelIndex)
    const controlEnd = view.indexOf(">", itemModelIndex)
    const control = view.slice(controlStart, controlEnd)

    expect(controlStart).toBeGreaterThan(-1)
    expect(control).toContain(":items=\"itemOptions\"")
    expect(control).toContain("label=\"Номенклатура\"")
    expect(control).toContain("clearable")
    expect(control).toContain("@update:model-value=\"line.item = Number($event || 0)\"")
  })

  it("reuses the request dialog for editing", () => {
    expect(view).toContain("isEditingRequest")
    expect(view).toContain("openEditDialog")
    expect(view).toContain("mdi-pencil-outline")
  })

  it("filters purchase cards to only my related requests from the toolbar", () => {
    expect(view).toContain("const showOnlyMine = ref(false)")
    expect(view).toContain('label="Только мои"')
    expect(view).toContain("visibleRequests")
    expect(view).toContain("isRequestRelatedToCurrentUser")
    expect(view).toContain("request.created_by === currentUserId")
    expect(view).toContain("request.assignees.includes(currentUserId)")
  })

  it("gates purchase create, edit, and actions through module access", () => {
    expect(view).toContain('import { canActInModule, moduleActionScope } from "@/router/access"')
    expect(view).toContain("const auth = useAuthStore()")
    expect(view).toContain('canActInModule(auth.moduleAccess, "purchases")')
    expect(view).toContain('moduleActionScope(auth.moduleAccess, "purchases")')
    expect(view).toContain("const canUsePurchaseActions = computed")
    expect(view).toContain("function canManageRequest")
    expect(view).toContain('purchaseActionScope.value === "own"')
    expect(view).toContain("if (!canUsePurchaseActions.value) return")
    expect(view).toContain("if (!canManageRequest(selectedRequest.value)) return")
    expect(view).toContain(':draggable="canManageRequest(request)"')
    expect(view).toContain('v-if="canManageSelectedRequest"')
    expect(view).toContain(':disabled="!requestFiles.length || !canManageSelectedRequest"')
  })

  it("gates receipt and logistics actions by request status", () => {
    expect(view).toContain("isReceiptActionAvailable")
    expect(view).toContain("selectedRequest.value?.status === \"received\"")
    expect(view).toContain("isLogisticsActionAvailable")
    expect(view).toContain("selectedRequest.value?.status === \"pickup\"")
  })

  it("shows linked logistics task state instead of offering duplicate creation", () => {
    expect(view).toContain("selectedRequest.logistics_task")
    expect(view).toContain("logisticsStatusLabel(selectedRequest.logistics_task.status)")
    expect(view).toContain("selectedRequest.logistics_task.status === 'delivered'")
    expect(view).toContain("Логистика выполнена")
    expect(view).toContain("const requestId = selectedRequest.value.id")
    expect(view).toContain("await loadBoard()")
  })

  it("loads only primary logistics users for pickup task assignee options", () => {
    expect(view).toContain('listUsers({ primaryRole: "logistics" })')
    expect(view).not.toContain('.filter((user) => user.roles?.includes("logistics"))')
  })

  it("creates pickup logistics task without adding a pickup prefix to its title", () => {
    expect(view).toContain("title: requestTitle(selectedRequest.value)")
    expect(view).not.toContain("title: `Самовывоз ${requestTitle(selectedRequest.value)}`")
  })

  it("shows persisted receipt state and removes inactive helper text", () => {
    expect(view).toContain("hasReceiptProgress(selectedRequest)")
    expect(view).toContain("isReceiptComplete(selectedRequest)")
    expect(view).toContain("receiptQuantitySummary(selectedRequest)")
    expect(view).toContain("Приход завершен")
    expect(view).toContain("Приход оформлен")
    expect(view).not.toContain("Приход доступен в статусе Получено.")
    expect(view).not.toContain("Для самовывоза создается одна задача логистике.")
    expect(view).not.toContain("Задача логистике создается в статусе Самовывоз.")
  })

  it("opens request discussion lazily from a chat tab with unread state", () => {
    const infoStart = view.indexOf("<v-window-item value=\"info\"")
    const infoEnd = view.indexOf("<v-window-item value=\"manage\"", infoStart)
    const infoTab = view.slice(infoStart, infoEnd)

    expect(view).toContain("getObjectRoom")
    expect(view).toContain("purchaseRequestUnreadCount")
    expect(view).toContain("purchaseRequestUnreadBadge")
    expect(view).toContain("loadPurchaseRequestUnreadCount")
    expect(view).toContain("purchaseRequestUnreadCount.value = room.unread_count")
    expect(view).toContain("<v-tab value=\"chat\"")
    expect(view).toContain("<v-tab value=\"manage\"")
    expect(view).toContain("<v-tab value=\"files\"")
    expect(infoTab).toContain("Комментарий заявки")
    expect(infoTab).toContain("Позиции")
    expect(infoTab).toContain("drawer-danger-zone")
    expect(view).toContain("deletePurchaseRequest")
    expect(view).toContain("removePurchaseRequest")
    expect(view).toContain("purchaseRequestUnreadBadge")
    expect(view).toContain("ObjectDiscussion")
    expect(view).toContain("<v-window-item value=\"chat\"")
    expect(view).toContain("v-if=\"requestDetailTab === 'chat'\"")
    expect(view).toContain("target-type=\"purchase_request\"")
    expect(view).toContain(":target-id=\"selectedRequest.id\"")
    expect(infoTab).not.toContain("ObjectDiscussion")
    expect(view).not.toContain("listPurchaseMessages")
    expect(view).not.toContain("createPurchaseMessage")
    expect(view).toContain("listPurchaseFiles")
    expect(view).toContain("uploadPurchaseFiles")
    expect(view).toContain("deletePurchaseFile")
    expect(view).toContain("FileAttachmentList")
    expect(view).toContain("purchaseFiles")
    expect(view).toContain("deleteRequestFile")
    expect(view).toContain("@delete=\"deleteRequestFile\"")
    expect(view).toContain("mdi-paperclip")
    expect(view).not.toContain("file-list file-list--standalone")
  })

  it("shows only item name in request cards and highlights due date by urgency", () => {
    expect(view).toContain("function dueDateColor")
    expect(view).toContain("today < value")
    expect(view).toContain("today === value")
    expect(view).toContain("return firstLine.item_name")
    expect(view).not.toContain("return `${firstLine.item_name} · ${firstLine.item_sku}`")
    expect(view).toContain(":color=\"dueDateColor(request.due_date)\"")
    expect(view).toContain("{{ formatDate(request.due_date) }}")
  })

  it("loads and renders request history events in a unified drawer tab", () => {
    expect(view).toContain("listPurchaseEvents")
    expect(view).toContain("purchaseEvents")
    expect(view).toContain("requestDetailTab")
    expect(view).toContain("<v-tabs v-model=\"requestDetailTab\"")
    expect(view).toContain("<v-window v-model=\"requestDetailTab\"")
    expect(view).toContain("<v-window-item value=\"info\"")
    expect(view).toContain("<v-window-item value=\"manage\"")
    expect(view).toContain("<v-window-item value=\"files\"")
    expect(view).toContain("<v-window-item value=\"history\"")
    expect(view).toContain("<v-tab value=\"history\"")
    expect(view).toContain("BusinessEventHistoryList")
    expect(view).toContain("class=\"request-history-tab\"")
    expect(view).toContain("eventTitle(event)")
    expect(view).toContain("event.actor_full_name")
    expect(view).toContain("userDisplayNameFromFields")
    expect(view).toContain("История")
  })

  it("uses the shared detail drawer and visually separates the active drawer tab", () => {
    expect(view).toContain("DetailDrawer")
    expect(view).toContain("<DetailDrawer")
    expect(view).toContain('v-model="isDetailDrawerOpen"')
    expect(view).toContain('width="860"')
    expect(view).not.toContain("request-detail-tabs")
    expect(view).not.toContain(".v-tab--selected")
    expect(view).not.toContain("background: #edf2f7")
  })

  it("does not draw an empty divider above the first block in drawer tabs", () => {
    expect(view).toContain(".request-detail-window .panel-section:first-child")
    expect(view).toContain("border-top: 0")
    expect(view).toContain("margin-top: 0")
    expect(view).toContain("padding-top: 0")
  })

  it("lets users attach request files from the request dialog", () => {
    expect(view).toContain("requestDialogFiles")
    expect(view).toContain("v-model=\"requestDialogFiles\"")
    expect(view).toContain("uploadPurchaseFiles(request.id, requestDialogFiles.value)")
  })

  it("supports horizontal panning from empty board space without hijacking request cards", () => {
    expect(view).toContain("ref=\"purchaseBoard\"")
    expect(view).toContain("@pointerdown=\"startBoardPan\"")
    expect(view).toContain("@pointermove=\"moveBoardPan\"")
    expect(view).toContain("@pointerup=\"stopBoardPan\"")
    expect(view).toContain("target.closest(")
    expect(view).toContain(".request-card")
  })

  it("renders purchase tags with the same tonal chip style as production statuses", () => {
    expect(view).toContain("<v-chip")
    expect(view).toContain("function tagColor")
    expect(view).toContain(":color=\"tagColor(tag)\"")
    expect(view).toContain("density=\"comfortable\"")
    expect(view).toContain("size=\"small\"")
    expect(view).toContain("variant=\"tonal\"")
  })

  it("shows unread purchase discussion counts on request cards", () => {
    const cardStart = view.indexOf("class=\"request-card\"")
    const cardEnd = view.indexOf("</button>", cardStart)
    const cardBlock = view.slice(cardStart, cardEnd)

    expect(view).toContain("listRoomsPage")
    expect(view).toContain("purchaseUnreadByRequestId")
    expect(view).toContain("loadPurchaseUnreadCounts")
    expect(view).toContain("room.target?.type === \"purchase_request\"")
    expect(view).toContain("purchaseUnreadBadge")
    expect(cardBlock).toContain("purchaseUnreadByRequestId[request.id] > 0")
    expect(cardBlock).toContain("mdi-message-text-outline")
    expect(cardBlock).toContain("purchaseUnreadBadge(request.id)")
  })

  it("opens request details in a right drawer without shrinking the board scroll area", () => {
    expect(view).toContain("isDetailDrawerOpen")
    expect(view).toContain("<DetailDrawer")
    expect(view).toContain("v-model=\"isDetailDrawerOpen\"")
    expect(view).not.toContain(":scrim=\"false\"")
    expect(view).toContain("purchase-board--with-drawer")
    expect(view).toContain("padding-right: min(860px, calc(100vw - 32px))")
    expect(view).toContain("scroll-padding-right: min(860px, calc(100vw - 32px))")
    expect(view).not.toContain("board-shell--with-panel")
    expect(view).not.toContain("<aside v-if=\"selectedRequest\" class=\"detail-panel\">")
  })

  it("uses the operational board header style for purchase board columns", () => {
    expect(view).toContain('class="column-header board-column-header--operational"')
  })
})
