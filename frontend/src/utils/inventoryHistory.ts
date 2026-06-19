import type { InventoryMovement } from "@/api/inventory"
import { formatSignedQuantity } from "@/utils/formatters"

export function movementTypeLabel(value: string) {
  const labels: Record<string, string> = {
    receipt: "Поступление",
    adjustment: "Корректировка",
    reserve: "Резерв",
    cancel_reserve: "Отмена резерва",
    production_issue: "Выдача в производство",
    production_receipt: "Выпуск из производства",
    shipment: "Отгрузка",
    transfer_out: "Перемещение со склада",
    transfer_in: "Перемещение на ГП",
  }
  return labels[value] ?? value
}

export function movementCommentLabel(value: string | null | undefined) {
  if (!value) return "-"

  const labels: Record<string, string> = {
    "Move reserved material to GP": "Перемещение зарезервированного материала на ГП",
    "Reverse material line ready": "Откат готовности строки материала",
  }
  if (labels[value]) return labels[value]

  const restoreReserveMatch = value.match(/^Manual repair order (\d+) line (\d+): restore source balance for open reserve$/)
  if (restoreReserveMatch) {
    return `Ручное исправление заказа ${restoreReserveMatch[1]}, строка ${restoreReserveMatch[2]}: восстановление остатка для открытого резерва`
  }

  const reverseReadyMatch = value.match(/^Manual repair order (\d+) line (\d+): reverse material-line ready balance$/)
  if (reverseReadyMatch) {
    return `Ручное исправление заказа ${reverseReadyMatch[1]}, строка ${reverseReadyMatch[2]}: откат остатка готовой строки материала`
  }

  return value
}

export function movementDocument(row: InventoryMovement) {
  if (row.production_order_number) return row.production_order_number
  if (row.purchase_request_number) return row.purchase_request_number
  return "-"
}

export function movementQuantityLabel(row: InventoryMovement) {
  const incomingTypes = new Set(["receipt", "production_receipt", "transfer_in", "cancel_reserve"])
  const outgoingTypes = new Set(["reserve", "production_issue", "shipment", "transfer_out"])
  const direction = incomingTypes.has(row.movement_type) ? "in" : outgoingTypes.has(row.movement_type) ? "out" : ""
  return formatSignedQuantity(direction, row.quantity)
}
