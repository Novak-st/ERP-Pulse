import { describe, expect, it } from "vitest"

import type { GroupedStockBalance } from "@/api/inventory"
import type { Warehouse } from "@/api/warehouses"

import {
  buildSelectedWarehouseOptions,
  displayWarehouseRows,
  initialSelectedWarehouseId,
  isProblemStockBalance,
  sortStockRiskRows,
  stockRiskLabel,
  stockRiskStatus,
} from "./stockViewState"

const warehouses: Warehouse[] = [
  { id: 1, code: "MAIN", name: "Основной" },
  { id: 2, code: "AUX", name: "Дополнительный" },
]

function groupedBalance(overrides: Partial<GroupedStockBalance> = {}): GroupedStockBalance {
  return {
    item: 10,
    item_sku: "MAT-001",
    item_name: "Профиль",
    item_type: "material",
    produced_in_microelectronics: false,
    category: 1,
    category_name: "Materials",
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

describe("stock view warehouse state", () => {
  it("shows catalog warehouses as zero rows when an item has no stock balances", () => {
    const rows = displayWarehouseRows(groupedBalance(), warehouses)

    expect(rows).toEqual([
      {
        balanceId: null,
        warehouse: 1,
        warehouse_code: "MAIN",
        warehouse_name: "Основной",
        quantity_on_hand: "0.000",
        quantity_reserved: "0.000",
        quantity_available: "0.000",
      },
      {
        balanceId: null,
        warehouse: 2,
        warehouse_code: "AUX",
        warehouse_name: "Дополнительный",
        quantity_on_hand: "0.000",
        quantity_reserved: "0.000",
        quantity_available: "0.000",
      },
    ])
  })

  it("allows selecting a warehouse even before a stock balance exists", () => {
    expect(buildSelectedWarehouseOptions(groupedBalance(), warehouses)).toEqual([
      { title: "MAIN - Основной", value: 1 },
      { title: "AUX - Дополнительный", value: 2 },
    ])
    expect(initialSelectedWarehouseId(groupedBalance(), warehouses)).toBe(1)
  })
  it("selects the main warehouse by default even when it is not first", () => {
    const reorderedWarehouses: Warehouse[] = [
      { id: 2, code: "AUX", name: "Auxiliary" },
      { id: 1, code: "MAIN", name: "Main" },
    ]

    expect(initialSelectedWarehouseId(groupedBalance(), reorderedWarehouses)).toBe(1)
  })
  it("selects the primary warehouse code used in production data", () => {
    const warehousesFromDrawer: Warehouse[] = [
      { id: 3, code: "ГП", name: "Склад ГП" },
      { id: 2, code: "ДОП", name: "Дополнительный" },
      { id: 1, code: "ОСН", name: "Основной" },
    ]

    expect(initialSelectedWarehouseId(groupedBalance(), warehousesFromDrawer)).toBe(1)
  })

  it("marks negative available quantity as critical stock risk", () => {
    const row = groupedBalance({
      quantity_available: "-2.000",
      minimum_stock_quantity: "5.000",
      quantity_reserved: "7.000",
    })

    expect(stockRiskStatus(row)).toBe("critical")
    expect(stockRiskLabel(row)).toBe("Критично")
    expect(isProblemStockBalance(row)).toBe(true)
  })

  it("marks below-minimum available quantity as warning stock risk", () => {
    const row = groupedBalance({
      quantity_available: "3.000",
      minimum_stock_quantity: "5.000",
    })

    expect(stockRiskStatus(row)).toBe("below_minimum")
    expect(stockRiskLabel(row)).toBe("Ниже минимума")
    expect(isProblemStockBalance(row)).toBe(true)
  })

  it("sorts critical stock rows before below-minimum rows", () => {
    const rows = [
      groupedBalance({ item_sku: "B", quantity_available: "3.000", minimum_stock_quantity: "5.000" }),
      groupedBalance({ item_sku: "A", quantity_available: "-1.000", minimum_stock_quantity: "0.000" }),
      groupedBalance({ item_sku: "C", quantity_available: "20.000", minimum_stock_quantity: "5.000" }),
    ]

    expect([...rows].sort(sortStockRiskRows).map((row) => row.item_sku)).toEqual(["A", "B", "C"])
  })
})
