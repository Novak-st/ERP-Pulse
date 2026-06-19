import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

function readView(path: string) {
  return readFileSync(join(process.cwd(), "src", ...path.split("/")), "utf8")
}

describe("clickable table rows", () => {
  it("opens row details from the full row on editable list pages", () => {
    const expectations: Array<[string, string, string]> = [
      ["views/dispatcher/ItemCatalogView.vue", 'v-for="item in items"', '@click="editItem(item)"'],
      ["views/dispatcher/WarehousesView.vue", 'v-for="warehouse in warehouses"', '@click="editWarehouse(warehouse)"'],
      ["views/dispatcher/SpecificationsView.vue", 'v-for="specification in specifications"', '@click="selectSpecification(specification)"'],
      ["views/dispatcher/StockView.vue", 'v-for="row in balances"', '@click="openStockActions(row)"'],
    ]

    for (const [path, rowMarker, clickHandler] of expectations) {
      const view = readView(path)
      const rowIndex = view.indexOf(rowMarker)
      expect(rowIndex).toBeGreaterThan(-1)
      const rowStart = view.lastIndexOf("<tr", rowIndex)
      const rowEnd = view.indexOf(">", rowIndex)
      const row = view.slice(rowStart, rowEnd)
      expect(row).toContain('class="clickable-row"')
      expect(row).toContain(clickHandler)

      const actionsStart = view.indexOf('<td class="table-actions', rowIndex)
      const actionsEnd = view.indexOf(">", actionsStart)
      const actionsCell = view.slice(actionsStart, actionsEnd)
      expect(actionsCell).toContain("@click.stop")
    }
  })
})
