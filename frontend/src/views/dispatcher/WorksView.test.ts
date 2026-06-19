import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "dispatcher", "WorksView.vue")
const apiPath = join(process.cwd(), "src", "api", "tasks.ts")
const routerPath = join(process.cwd(), "src", "router", "index.ts")
const navPath = join(process.cwd(), "src", "layouts", "dispatcherNav.ts")

describe("WorksView", () => {
  it("loads dispatcher works from the normalized tasks endpoint", () => {
    const api = readFileSync(apiPath, "utf8")

    expect(api).toContain("export interface DispatcherWork")
    expect(api).toContain("export async function listDispatcherWorksPage")
    expect(api).toContain('"/tasks/dispatcher-works/"')
  })

  it("is registered as a dispatcher page and navigation item", () => {
    const router = readFileSync(routerPath, "utf8")
    const nav = readFileSync(navPath, "utf8")

    expect(router).toContain("WorksView")
    expect(router).toContain('path: "works"')
    expect(router).toContain('name: "dispatcher-works"')
    expect(nav).toContain('to: "/dispatcher/works"')
    expect(nav).toContain('icon: "mdi-clipboard-list-outline"')
  })

  it("renders the dispatcher works table with production, repair, and software filters", () => {
    const view = readFileSync(viewPath, "utf8")

    expect(view).toContain("listDispatcherWorksPage")
    expect(view).toContain('const sourceTypeFilter = ref<DispatcherWorkSourceType | "all">("all")')
    expect(view).toContain('value: "production"')
    expect(view).toContain('value: "repair"')
    expect(view).toContain('value: "software"')
    expect(view).toContain("worksKpis")
    expect(view).toContain("unassignedWorkCount")
    expect(view).toContain("overdueWorkCount")
    expect(view).toContain("assigneeFilter")
    expect(view).toContain("assigneeOptions")
    expect(view).toContain("assigneeSummary")
    expect(view).toContain("v-for=\"work in works\"")
    expect(view).toContain("selectWork(work)")
    expect(view).toContain("<th>Тип</th>")
    expect(view).toContain("<th>Заявка / заказ</th>")
  })

  it("opens selected work in DetailDrawer with expected tabs and source link", () => {
    const view = readFileSync(viewPath, "utf8")

    expect(view).toContain("DetailDrawer")
    expect(view).toContain("<DetailDrawer")
    expect(view).toContain('v-model="isWorkDrawerOpen"')
    expect(view).toContain("<v-tab value=\"info\"")
    expect(view).toContain("<v-tab value=\"manage\"")
    expect(view).toContain("<v-tab value=\"history\"")
    expect(view).toContain("<v-tab value=\"chat\"")
    expect(view).toContain("selectedWork")
    expect(view).toContain(":to=\"selectedWork.source_url\"")
    expect(view).not.toContain("<v-navigation-drawer")
  })

  it("uses full names through userDisplayNameFromFields", () => {
    const view = readFileSync(viewPath, "utf8")

    expect(view).toContain('import { userDisplayNameFromFields } from "@/utils/users"')
    expect(view).toContain("workAssigneeLabel")
    expect(view).not.toContain("assignee_full_name ||")
  })

  it("shows assignee workload KPI cards returned by the API", () => {
    const view = readFileSync(viewPath, "utf8")

    expect(view).toContain("assignee-summary-grid")
    expect(view).toContain("assigneeSummaryCardLimit")
    expect(view).toContain("const assigneeSummaryCardLimit = 6")
    expect(view).toContain("visibleAssigneeSummaryRows")
    expect(view).toContain("hiddenAssigneeSummaryRows")
    expect(view).toContain("hiddenAssigneeSummaryCount")
    expect(view).toContain("hiddenAssigneeSummaryWorkCount")
    expect(view).toContain('v-for="row in visibleAssigneeSummaryRows"')
    expect(view).toContain("assigneeSummaryLabel(row)")
    expect(view).toContain("{{ row.count }}")
    expect(view).toContain("assignee-summary-card--more")
    expect(view).toContain("Ещё {{ hiddenAssigneeSummaryCount }}")
  })

  it("uses operational KPI cards with tone and icon metadata without footer deltas", () => {
    const view = readFileSync(viewPath, "utf8")

    expect(view).toContain("metric-card--operational")
    expect(view).toContain(":class=\"[`metric-card--${kpi.tone}`]\"")
    expect(view).toContain(":icon=\"kpi.icon\"")
    expect(view).not.toContain("metric-card__detail")
    expect(view).not.toContain("metric-card__delta")
    expect(view).toContain("tone: \"danger\"")
    expect(view).toContain("mdi-alert-circle-outline")
  })

  it("uses info color for in-work statuses", () => {
    const view = readFileSync(viewPath, "utf8")

    expect(view).toContain('in_progress: "info"')
    expect(view).toContain('in_work: "info"')
  })
})
