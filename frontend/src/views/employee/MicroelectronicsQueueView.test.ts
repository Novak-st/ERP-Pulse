import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "employee", "MicroelectronicsQueueView.vue")
const view = readFileSync(viewPath, "utf8")

function employeeStagesBlock() {
  const start = view.indexOf("const stages: StageOption[] = [")
  const end = view.indexOf("const targetStages", start)
  return view.slice(start, end)
}

function targetStagesBlock() {
  const start = view.indexOf("const targetStages: TargetStageOption[] = [")
  const end = view.indexOf("const targetStageOptions", start)
  return view.slice(start, end)
}

describe("MicroelectronicsQueueView source wiring", () => {
  it("loads the employee microelectronics queue from production orders", () => {
    expect(view).toContain("listProductionOrdersPage")
    expect(view).toContain('productionArea: "microelectronics"')
    expect(view).toContain("pageSize: 100")
  })

  it("defines employee source stages without final stock or scrap stages", () => {
    expect(view).toContain("const stageFilter = ref<MicroelectronicsEmployeeStage>(\"smt\")")
    expect(view).toContain("const stages: StageOption[] = [")
    expect(view).toContain('{ value: "smt", title: "SMT" }')
    expect(view).toContain('{ value: "manual_assembly", title: "Ручная сборка" }')
    expect(view).toContain('{ value: "flashing", title: "Прошивка" }')
    expect(view).toContain('{ value: "qc", title: "ОТК" }')
    expect(view).toContain('{ value: "rework", title: "Доработка" }')

    const stagesBlock = employeeStagesBlock()
    expect(stagesBlock).not.toContain("plan")
    expect(stagesBlock).not.toContain("ready_for_stock")
    expect(stagesBlock).not.toContain("scrap")
    expect(stagesBlock).not.toContain("stock")
  })

  it("filters visible rows by the selected stage quantity", () => {
    expect(view).toContain("const visibleOrders = computed(() =>")
    expect(view).toContain("stageQuantity(order, stageFilter.value)")
    expect(view).toContain(".filter((row) => row.quantity > 0)")
  })

  it("shows batch, controller or item label, quantity, and a transfer action in the queue table", () => {
    expect(view).toContain("<th>Партия</th>")
    expect(view).toContain("<th>Контроллер / изделие</th>")
    expect(view).toContain("{{ row.order.number }}")
    expect(view).toContain("{{ controllerLabel(row.order) }}")
    expect(view).toContain("{{ formatQuantity(row.quantity) }}")
    expect(view).toContain('@click="openTransferDrawer(row.order)"')
    expect(view).toContain('prepend-icon="mdi-swap-horizontal"')
  })

  it("uses employee source tabs without ready-for-stock or final stages", () => {
    expect(view).toContain('<v-tabs v-model="stageFilter"')
    expect(view).toContain('v-for="stage in stages"')

    const stagesBlock = employeeStagesBlock()
    expect(stagesBlock).toContain('{ value: "smt", title: "SMT" }')
    expect(stagesBlock).toContain('{ value: "manual_assembly", title: "Ручная сборка" }')
    expect(stagesBlock).toContain('{ value: "flashing", title: "Прошивка" }')
    expect(stagesBlock).toContain('{ value: "qc", title: "ОТК" }')
    expect(stagesBlock).toContain('{ value: "rework", title: "Доработка" }')
    expect(stagesBlock).not.toContain("plan")
    expect(stagesBlock).not.toContain("ready_for_stock")
    expect(stagesBlock).not.toContain("scrap")
    expect(stagesBlock).not.toContain("stock")
  })

  it("uses transfer target options that include ready-for-stock but no source-only final actions", () => {
    expect(view).toContain("const targetStageOptions = computed(() =>")
    expect(view).toContain("targetStages.map((stage) => ({")
    expect(view).toContain(':items="targetStageOptions"')
    expect(view).toContain('v-model="targetStage"')

    const targetsBlock = targetStagesBlock()
    expect(targetsBlock).toContain('{ value: "smt", title: "SMT" }')
    expect(targetsBlock).toContain('{ value: "manual_assembly", title: "Ручная сборка" }')
    expect(targetsBlock).toContain('{ value: "flashing", title: "Прошивка" }')
    expect(targetsBlock).toContain('{ value: "qc", title: "ОТК" }')
    expect(targetsBlock).toContain('{ value: "rework", title: "Доработка" }')
    expect(targetsBlock).toContain('{ value: "ready_for_stock", title: "Готово на склад" }')
    expect(targetsBlock).not.toContain("plan")
    expect(targetsBlock).not.toContain("scrap")
    expect(targetsBlock).not.toContain('"stock"')
  })

  it("defaults good QC quantity to ready-for-stock WIP", () => {
    expect(view).toContain("qc: \"ready_for_stock\"")
  })

  it("opens transfers in a right-side drawer and submits WIP transfer payloads", () => {
    expect(view).toContain("<v-navigation-drawer")
    expect(view).toContain('location="right"')
    expect(view).toContain("openTransferDrawer")
    expect(view).toContain("transferMicroelectronicsWip")
    expect(view).toContain("source_stage: stageFilter.value")
    expect(view).toContain("target_stage: targetStage.value")
    expect(view).toContain("quantity: transferQuantity.value")
    expect(view).toContain("comment: transferComment.value")
    expect(view).toContain("await loadOrders()")
  })

  it("requires and sends target stage assignees when an employee transfers WIP", () => {
    expect(view).toContain("listEmployees")
    expect(view).toContain('moduleAction: "microelectronics"')
    expect(view).toContain("employeeOptions")
    expect(view).toContain("selectedAssignees")
    expect(view).toContain("selectedAssignees.value.length > 0")
    expect(view).toContain("assignees: selectedAssignees.value")
    expect(view).toContain('label="Ответственные"')
    expect(view).toContain("multiple")
    expect(view).toContain("chips")
  })

  it("requires a nonblank comment before transferring to rework", () => {
    expect(view).toContain("requiresReworkComment")
    expect(view).toContain('targetStage.value === "rework"')
    expect(view).toContain("transferComment.value.trim()")
    expect(view).toContain(":rules=\"commentRules\"")
  })

  it("does not expose dispatcher-only receipt or scrap actions", () => {
    expect(view).not.toContain("receiveMicroelectronicsReadyQuantity")
    expect(view).not.toContain("scrapMicroelectronicsQuantity")
    expect(view).not.toContain("microelectronics_receive")
    expect(view).not.toContain("microelectronics_scrap")
  })
})
