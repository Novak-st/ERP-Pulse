import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const viewPath = join(process.cwd(), "src", "views", "employee", "MyTasksView.vue")
const view = readFileSync(viewPath, "utf8")

describe("MyTasksView task history", () => {
  it("shows active and completed task rows with compact status actions", () => {
    expect(view).toContain("completedTasks")
    expect(view).toContain("listMyRepairTasks")
    expect(view).toContain("type EmployeeTaskKind")
    expect(view).toContain("productionTasks")
    expect(view).toContain("repairTasks")
    expect(view).toContain("repair_request_display_number")
    expect(view).toContain("taskTabs")
    expect(view).toContain("statusActions")
    expect(view).toContain("isCurrentAction")
    expect(view).toContain("<v-table")
    expect(view).toContain("<th>Тип</th>")
    expect(view).toContain("<th>Заказ</th>")
    expect(view).toContain("<th>Номенклатура</th>")
    expect(view).toContain("<th class=\"text-right\">Кол-во</th>")
    expect(view).toContain("<th>Начало</th>")
    expect(view).toContain("<th>Финиш</th>")
    expect(view).toContain("<th>Операция</th>")
    expect(view).toContain("Выполненные")
    expect(view).toContain("actual_duration_minutes")
    expect(view).toContain("taskProgressText")
    expect(view).toContain("task-remaining")
    expect(view).toContain("task.typeLabel")
  })

  it("uses the shared operational KPI card presentation", () => {
    expect(view).toContain("employeeTaskKpis")
    expect(view).toContain("metric-card--operational")
    expect(view).toContain(":class=\"[`metric-card--${kpi.tone}`]\"")
    expect(view).toContain(":icon=\"kpi.icon\"")
    expect(view).not.toContain("metric-card__detail")
    expect(view).not.toContain("metric-card__delta")
  })

  it("opens task discussion from the former notes action with unread count", () => {
    expect(view).toContain("ObjectDiscussion")
    expect(view).toContain("listRoomsPage")
    expect(view).toContain("selectedTaskForDiscussion")
    expect(view).toContain("openTaskDiscussion")
    expect(view).toContain("taskDiscussionUnreadCounts")
    expect(view).toContain("taskDiscussionKey")
    expect(view).toContain("taskDiscussionUnreadBadge")
    expect(view).toContain("mdi-comment-text-outline")
    expect(view).toContain("v-badge")
    expect(view).toContain('discussionTargetType: "production_task"')
    expect(view).toContain('discussionTargetType: "repair_request"')
    expect(view).toContain(':target-type="selectedTaskForDiscussion.discussionTargetType"')
    expect(view).toContain(':target-id="selectedTaskForDiscussion.discussionTargetId"')
    expect(view).not.toContain("hasTaskNotes")
    expect(view).not.toContain("task.notes")
    expect(view).not.toContain("task-notes-alert")
  })

  it("lets employee return a completed task back to work", () => {
    expect(view).toContain("reopenCompletedTask")
    expect(view).toContain("mdi-restart")
    expect(view).toContain("Вернуть в работу")
    expect(view).toContain("in_progress")
  })

  it("opens a completion quantity dialog when employee marks task done", () => {
    expect(view).toContain("isCompleteDialogOpen")
    expect(view).toContain("selectedTaskToComplete")
    expect(view).toContain("completeQuantity")
    expect(view).toContain("remainingTaskQuantity")
    expect(view).toContain("openCompleteDialog")
    expect(view).toContain("submitCompleteQuantity")
    expect(view).toContain("updateTaskStatus(task.id, status, quantityDone)")
    expect(view).toContain("updateRepairTaskStatus(task.id")
  })
})
