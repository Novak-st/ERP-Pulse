import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

describe("HistoryDrawer", () => {
  it("provides one shared right-side shell for all object history", () => {
    const source = readFileSync(join(process.cwd(), "src/components/HistoryDrawer.vue"), "utf8")

    expect(source).toContain("history-drawer")
    expect(source).toContain("<v-navigation-drawer")
    expect(source).toContain('location="right"')
    expect(source).toContain(":width=\"width\"")
    expect(source).toContain(":scrim=\"false\"")
    expect(source).toContain("z-index: 2600")
    expect(source).toContain("mdi-history")
    expect(source).toContain("EmptyState")
    expect(source).toContain("<slot name=\"filters\"")
    expect(source).toContain("<slot />")
  })
})

describe("BusinessEventHistoryList", () => {
  it("renders actor, timestamp, summary, and optional detail through one event row pattern", () => {
    const source = readFileSync(join(process.cwd(), "src/components/BusinessEventHistoryList.vue"), "utf8")

    expect(source).toContain("business-event-history-list")
    expect(source).toContain("business-event-history-row")
    expect(source).toContain("event.actorName")
    expect(source).toContain("event.createdAt")
    expect(source).toContain("event.summary")
    expect(source).toContain("event.detail")
  })
})

describe("InventoryMovementHistoryList", () => {
  it("renders stock movement rows with quantity, balance, document, warehouse, and actor context", () => {
    const source = readFileSync(join(process.cwd(), "src/components/InventoryMovementHistoryList.vue"), "utf8")

    expect(source).toContain("inventory-movement-history-list")
    expect(source).toContain("inventory-movement-history-row")
    expect(source).toContain("movementTypeLabel(row.movement_type)")
    expect(source).toContain("movementQuantityLabel(row)")
    expect(source).toContain("row.quantity_before")
    expect(source).toContain("movementDocument(row)")
    expect(source).toContain("row.warehouse_code")
    expect(source).toContain("userDisplayNameFromFields")
  })
})

describe("ProductionOrderHistoryList", () => {
  it("renders microelectronics WIP transition assignees in order history", () => {
    const source = readFileSync(join(process.cwd(), "src/components/ProductionOrderHistoryList.vue"), "utf8")

    expect(source).toContain("production-order-history-row__marker")
    expect(source).toContain("production-order-history-row__body")
    expect(source).toContain("row.assignees.map")
    expect(source).toContain("<p>Ответственные: {{ wipAssigneeLabels(entry.row).join(\", \") }}</p>")
    expect(source).toContain("userDisplayNameFromFields(assignee.full_name, assignee.username)")
    expect(source).not.toContain("entry.row.order_line_no\">Строка")
  })
})
