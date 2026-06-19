export type ProductionDueState = "none" | "due-today" | "overdue"

export type ProductionDueOrder = {
  planned_finish_at: string | null
  has_unready_lines?: boolean
  lines_done_count: number
  lines_total_count: number
}

function dateKey(date: Date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, "0")
  const day = String(date.getDate()).padStart(2, "0")
  return `${year}-${month}-${day}`
}

function plannedDateKey(value: string) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return dateKey(date)
}

export function productionDueState(order: ProductionDueOrder, today = new Date()): ProductionDueState {
  if (!order.planned_finish_at || order.lines_total_count <= 0) return "none"
  const hasUnreadyLines = order.has_unready_lines ?? order.lines_done_count < order.lines_total_count
  if (!hasUnreadyLines) return "none"

  const finishKey = plannedDateKey(order.planned_finish_at)
  if (!finishKey) return "none"

  const todayKey = dateKey(today)
  if (finishKey < todayKey) return "overdue"
  if (finishKey === todayKey) return "due-today"
  return "none"
}

export function productionDueClass(
  order: ProductionDueOrder | null | undefined,
  prefix = "production-order",
) {
  if (!order) return ""

  const state = productionDueState(order)
  return state === "none" ? "" : `${prefix}--${state}`
}
