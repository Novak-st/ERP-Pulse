export type DashboardRiskOrder = {
  id: number
  number: string
  customer_name: string
  production_type: string
  status: string
  planned_finish_at: string | null
  availability_status: string
  tasks_status: string
  has_shortage: boolean
  has_unready_lines: boolean
  has_open_material_reservations: boolean
  produced_quantity_total: string
  shipped_quantity_total: string
}

export type DashboardRisk = {
  orderId: number
  orderNumber: string
  customerLabel: string
  plannedFinishAt: string | null
  reason: string
  priority: "high" | "medium" | "low"
  actionLabel: string
  group: "overdue" | "shortage" | "notChecked" | "readyToShip" | "other"
}

export type DashboardRiskSummary = {
  overdue: number
  shortage: number
  notChecked: number
  readyToShip: number
}

type RiskDraft = Omit<DashboardRisk, "orderId" | "orderNumber" | "customerLabel" | "plannedFinishAt">

const priorityWeight: Record<DashboardRisk["priority"], number> = {
  high: 0,
  medium: 1,
  low: 2,
}

const groupWeight: Record<DashboardRisk["group"], number> = {
  overdue: 0,
  shortage: 1,
  notChecked: 2,
  other: 3,
  readyToShip: 4,
}

function dateKey(date: Date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, "0")
  const day = String(date.getDate()).padStart(2, "0")
  return `${year}-${month}-${day}`
}

function plannedDateKey(value: string | null) {
  if (!value) return null
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return dateKey(date)
}

function numberValue(value: string) {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

function isFinished(order: DashboardRiskOrder) {
  return ["ready", "shipped"].includes(order.status)
}

function riskForOrder(order: DashboardRiskOrder, today: Date): RiskDraft | null {
  const finishKey = plannedDateKey(order.planned_finish_at)
  const todayKey = dateKey(today)

  if (!isFinished(order) && order.has_unready_lines && finishKey && finishKey < todayKey) {
    return {
      reason: "Просрочен срок",
      priority: "high",
      actionLabel: "Открыть заказ",
      group: "overdue",
    }
  }

  if (order.has_shortage || order.availability_status === "shortage") {
    return {
      reason: "Дефицит материалов",
      priority: "high",
      actionLabel: "Открыть анализ",
      group: "shortage",
    }
  }

  if (order.availability_status === "not_checked") {
    return {
      reason: "Материалы не проверены",
      priority: "medium",
      actionLabel: "Проверить материалы",
      group: "notChecked",
    }
  }

  if (!isFinished(order) && ["not_created", "missing", "none"].includes(order.tasks_status)) {
    return {
      reason: "Нет производственных задач",
      priority: "medium",
      actionLabel: "Создать задачи",
      group: "other",
    }
  }

  if (!isFinished(order) && order.has_unready_lines && finishKey === todayKey) {
    return {
      reason: "Срок сегодня",
      priority: "medium",
      actionLabel: "Открыть заказ",
      group: "other",
    }
  }

  if (order.status === "ready" && numberValue(order.produced_quantity_total) > numberValue(order.shipped_quantity_total)) {
    return {
      reason: "Готов, но не отгружен",
      priority: "medium",
      actionLabel: "Оформить отгрузку",
      group: "readyToShip",
    }
  }

  if (order.has_open_material_reservations) {
    return {
      reason: "Открытые резервы",
      priority: "low",
      actionLabel: "Проверить резервы",
      group: "other",
    }
  }

  return null
}

export function buildDashboardRisks(orders: DashboardRiskOrder[], today = new Date()): DashboardRisk[] {
  return orders
    .map((order) => {
      const risk = riskForOrder(order, today)
      if (!risk) return null

      return {
        orderId: order.id,
        orderNumber: order.number,
        customerLabel: order.customer_name || (order.production_type === "to_stock" ? "На склад" : "-"),
        plannedFinishAt: order.planned_finish_at,
        ...risk,
      }
    })
    .filter((risk): risk is DashboardRisk => risk !== null)
    .sort((left, right) => {
      const priorityDelta = priorityWeight[left.priority] - priorityWeight[right.priority]
      if (priorityDelta !== 0) return priorityDelta

      const groupDelta = groupWeight[left.group] - groupWeight[right.group]
      if (groupDelta !== 0) return groupDelta

      return left.orderNumber.localeCompare(right.orderNumber)
    })
}

export function summarizeDashboardRisks(risks: DashboardRisk[]): DashboardRiskSummary {
  return risks.reduce<DashboardRiskSummary>((summary, risk) => {
    if (risk.group === "overdue") summary.overdue += 1
    if (risk.group === "shortage") summary.shortage += 1
    if (risk.group === "notChecked") summary.notChecked += 1
    if (risk.group === "readyToShip") summary.readyToShip += 1
    return summary
  }, {
    overdue: 0,
    shortage: 0,
    notChecked: 0,
    readyToShip: 0,
  })
}
