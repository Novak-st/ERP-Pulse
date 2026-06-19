import type { GroupedStockBalance, StockBalanceWarehouse } from "@/api/inventory"
import type { Warehouse } from "@/api/warehouses"

export type StockRiskStatus = "critical" | "below_minimum" | "normal"

export interface DisplayWarehouseRow {
  balanceId: number | null
  warehouse: number
  warehouse_code: string
  warehouse_name: string
  quantity_on_hand: string
  quantity_reserved: string
  quantity_available: string
}

export function displayWarehouseRows(
  item: GroupedStockBalance,
  warehouses: Warehouse[],
): DisplayWarehouseRow[] {
  const balancesByWarehouse = new Map<number, StockBalanceWarehouse>(
    item.warehouses.map((row) => [row.warehouse, row]),
  )

  return warehouses.map((warehouse) => {
    const balance = balancesByWarehouse.get(warehouse.id)
    if (balance) {
      return {
        balanceId: balance.id,
        warehouse: balance.warehouse,
        warehouse_code: balance.warehouse_code,
        warehouse_name: balance.warehouse_name,
        quantity_on_hand: balance.quantity_on_hand,
        quantity_reserved: balance.quantity_reserved,
        quantity_available: balance.quantity_available,
      }
    }

    return {
      balanceId: null,
      warehouse: warehouse.id,
      warehouse_code: warehouse.code,
      warehouse_name: warehouse.name,
      quantity_on_hand: "0.000",
      quantity_reserved: "0.000",
      quantity_available: "0.000",
    }
  })
}

export function buildSelectedWarehouseOptions(
  item: GroupedStockBalance,
  warehouses: Warehouse[],
) {
  return displayWarehouseRows(item, warehouses).map((row) => ({
    title: `${row.warehouse_code} - ${row.warehouse_name}`,
    value: row.warehouse,
  }))
}

export function initialSelectedWarehouseId(
  item: GroupedStockBalance,
  warehouses: Warehouse[],
) {
  const rows = displayWarehouseRows(item, warehouses)
  return rows.find((row) => ["MAIN", "ОСН"].includes(row.warehouse_code.toUpperCase()))?.warehouse ?? rows[0]?.warehouse ?? null
}

function numericQuantity(value: string) {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

export function stockRiskStatus(item: GroupedStockBalance): StockRiskStatus {
  const available = numericQuantity(item.quantity_available)
  if (available < 0) return "critical"
  if (available < numericQuantity(item.minimum_stock_quantity)) return "below_minimum"
  return "normal"
}

export function stockRiskLabel(item: GroupedStockBalance) {
  const status = stockRiskStatus(item)
  if (status === "critical") return "Критично"
  if (status === "below_minimum") return "Ниже минимума"
  return "Норма"
}

export function isProblemStockBalance(item: GroupedStockBalance) {
  return stockRiskStatus(item) !== "normal"
}

function stockRiskPriority(item: GroupedStockBalance) {
  const status = stockRiskStatus(item)
  if (status === "critical") return 0
  if (status === "below_minimum") return 1
  return 2
}

export function sortStockRiskRows(a: GroupedStockBalance, b: GroupedStockBalance) {
  const priorityDelta = stockRiskPriority(a) - stockRiskPriority(b)
  if (priorityDelta !== 0) return priorityDelta

  const aShortage = numericQuantity(a.minimum_stock_quantity) - numericQuantity(a.quantity_available)
  const bShortage = numericQuantity(b.minimum_stock_quantity) - numericQuantity(b.quantity_available)
  if (aShortage !== bShortage) return bShortage - aShortage

  return a.item_sku.localeCompare(b.item_sku)
}
