import { describe, expect, it } from "vitest"

import { buildDashboardRisks, summarizeDashboardRisks, type DashboardRiskOrder } from "./dashboardRisks"

function order(overrides: Partial<DashboardRiskOrder>): DashboardRiskOrder {
  return {
    id: 1,
    number: "PO-1",
    customer_name: "Customer",
    production_type: "to_order",
    status: "in_work",
    planned_finish_at: "2026-06-18T10:00:00+03:00",
    availability_status: "available",
    tasks_status: "created",
    has_shortage: false,
    has_unready_lines: true,
    has_open_material_reservations: false,
    produced_quantity_total: "0.000",
    shipped_quantity_total: "0.000",
    ...overrides,
  }
}

describe("dashboard production risks", () => {
  const today = new Date("2026-06-18T12:00:00+03:00")

  it("prioritizes overdue orders before lower-severity risks", () => {
    const risks = buildDashboardRisks([
      order({ id: 1, number: "PO-1", planned_finish_at: "2026-06-17T10:00:00+03:00" }),
      order({ id: 2, number: "PO-2", availability_status: "not_checked" }),
      order({ id: 3, number: "PO-3", has_shortage: true }),
    ], today)

    expect(risks.map((risk) => risk.orderNumber)).toEqual(["PO-1", "PO-3", "PO-2"])
    expect(risks[0]).toMatchObject({
      priority: "high",
      reason: "Просрочен срок",
      actionLabel: "Открыть заказ",
    })
  })

  it("detects material, task, shipment, and reservation risks", () => {
    const risks = buildDashboardRisks([
      order({ id: 1, number: "PO-1", availability_status: "not_checked" }),
      order({ id: 2, number: "PO-2", tasks_status: "not_created" }),
      order({ id: 3, number: "PO-3", status: "ready", produced_quantity_total: "5.000", shipped_quantity_total: "2.000" }),
      order({ id: 4, number: "PO-4", status: "ready", has_open_material_reservations: true }),
    ], today)

    expect(risks.map((risk) => risk.reason)).toEqual([
      "Материалы не проверены",
      "Нет производственных задач",
      "Готов, но не отгружен",
      "Открытые резервы",
    ])
  })

  it("summarizes the main risk groups", () => {
    const risks = buildDashboardRisks([
      order({ id: 1, planned_finish_at: "2026-06-17T10:00:00+03:00" }),
      order({ id: 2, availability_status: "shortage", has_shortage: true }),
      order({ id: 3, availability_status: "not_checked" }),
      order({ id: 4, status: "ready", produced_quantity_total: "2.000", shipped_quantity_total: "0.000" }),
    ], today)

    expect(summarizeDashboardRisks(risks)).toEqual({
      overdue: 1,
      shortage: 1,
      notChecked: 1,
      readyToShip: 1,
    })
  })
})
