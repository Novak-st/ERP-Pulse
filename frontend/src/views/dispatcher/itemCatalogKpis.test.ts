import { describe, expect, it } from "vitest"

import type { GroupedStockBalance } from "@/api/inventory"

import { calculateItemCatalogKpis } from "./itemCatalogKpis"

function groupedBalance(overrides: Partial<GroupedStockBalance>): GroupedStockBalance {
  return {
    item: 1,
    item_sku: "SKU",
    item_name: "Item",
    item_type: "material",
    produced_in_microelectronics: false,
    category: 1,
    category_name: "Category",
    base_unit: 1,
    base_unit_symbol: "pc",
    purchase_price: "0.000",
    notes: "",
    quantity_on_hand: "0.000",
    quantity_reserved: "0.000",
    quantity_available: "0.000",
    minimum_stock_quantity: "0.000",
    minimum_production_quantity: "0.000",
    unit_price: "0.000",
    inventory_value: "0.000",
    warehouses: [],
    ...overrides,
  }
}

describe("item catalog KPIs", () => {
  it("counts catalog rows by type and below-minimum rows without inventory value", () => {
    const rows: GroupedStockBalance[] = [
      groupedBalance({
        item: 1,
        item_type: "material",
        quantity_available: "2.000",
        minimum_stock_quantity: "5.000",
      }),
      groupedBalance({
        item: 2,
        item_type: "product",
        quantity_available: "8.000",
        minimum_stock_quantity: "3.000",
      }),
      groupedBalance({
        item: 3,
        item_type: "semi_finished",
        quantity_available: "1.000",
        minimum_stock_quantity: "1.500",
      }),
    ]

    expect(calculateItemCatalogKpis(rows)).toEqual({
      total: 3,
      products: 1,
      materials: 1,
      semiFinished: 1,
      belowMinimum: 2,
    })
  })
})
