import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "DashboardView.vue")

describe("DashboardView KPI presentation", () => {
  it("uses operational KPI cards with tone and icons without footer deltas", () => {
    const view = readFileSync(viewPath, "utf8")

    expect(view).toContain("dashboardKpis")
    expect(view).toContain("metric-card--operational")
    expect(view).toContain(":class=\"[`metric-card--${kpi.tone}`]\"")
    expect(view).toContain(":icon=\"kpi.icon\"")
    expect(view).not.toContain("metric-card__detail")
    expect(view).not.toContain("metric-card__delta")
    expect(view).toContain("tone: \"danger\"")
    expect(view).toContain("mdi-alert-circle-outline")
  })
})
