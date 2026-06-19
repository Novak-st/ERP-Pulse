import type { GroupedStockBalance } from "@/api/inventory"

export interface ItemCatalogKpis {
  total: number
  products: number
  materials: number
  semiFinished: number
  belowMinimum: number
}

function numberValue(value: string | number | null | undefined) {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

export function calculateItemCatalogKpis(rows: GroupedStockBalance[]): ItemCatalogKpis {
  return rows.reduce<ItemCatalogKpis>(
    (totals, row) => {
      totals.total += 1
      if (row.item_type === "product") totals.products += 1
      if (row.item_type === "material") totals.materials += 1
      if (row.item_type === "semi_finished") totals.semiFinished += 1
      if (numberValue(row.quantity_available) < numberValue(row.minimum_stock_quantity)) {
        totals.belowMinimum += 1
      }
      return totals
    },
    {
      total: 0,
      products: 0,
      materials: 0,
      semiFinished: 0,
      belowMinimum: 0,
    },
  )
}
