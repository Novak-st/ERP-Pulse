import type { ItemType } from "@/api/catalog"
import { formatQuantity } from "@/utils/formatters"

export type DeficitRequirement = {
  active_specification_id: number | null
  available_quantity: string
  is_manufacturable: boolean
  item_type: ItemType
  needed_quantity: string
  on_hand_quantity?: string
  production_shortage_quantity?: string
  remaining_shortage_quantity?: string
  reserved_for_order_quantity?: string
  shortage_quantity: string
  supply_balance_id: number | null
}

export function hasDeficit(row: Pick<DeficitRequirement, "remaining_shortage_quantity" | "shortage_quantity">) {
  return Number(row.remaining_shortage_quantity ?? row.shortage_quantity) > 0
}

export function hasProductionDeficit(
  row: Pick<DeficitRequirement, "production_shortage_quantity" | "remaining_shortage_quantity" | "shortage_quantity">,
) {
  return Number(row.production_shortage_quantity ?? row.remaining_shortage_quantity ?? row.shortage_quantity) > 0
}

export function componentTypeLabel(itemType: ItemType) {
  if (itemType === "product") return "Продукт"
  if (itemType === "semi_finished") return "Полуфабрикат"
  return "Материал"
}

export function suggestedProductionQuantityLabel(value: string) {
  return formatQuantity(value, "0")
}

export function quantityAfterRequirement(
  row: Pick<DeficitRequirement, "available_quantity" | "needed_quantity" | "on_hand_quantity" | "reserved_for_order_quantity">,
) {
  const quantity = row.on_hand_quantity
    ? Number(row.on_hand_quantity) - Number(row.needed_quantity)
    : Number(row.available_quantity)
      + Number(row.reserved_for_order_quantity ?? "0")
      - Number(row.needed_quantity)

  return Math.round(quantity * 1000) / 1000
}

export function canCreateProduction(row: DeficitRequirement) {
  return hasProductionDeficit(row) && row.is_manufacturable && Boolean(row.active_specification_id)
}

export function shouldCreateSpecification(row: DeficitRequirement) {
  return hasProductionDeficit(row) && row.is_manufacturable && !row.active_specification_id
}

export function canAdjustStock(row: DeficitRequirement) {
  return hasDeficit(row) && !row.is_manufacturable && Boolean(row.supply_balance_id)
}

export function canReceiveStock(row: DeficitRequirement) {
  return hasDeficit(row) && !row.is_manufacturable
}
