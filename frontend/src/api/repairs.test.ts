import { describe, expect, it, vi } from "vitest"

import { http } from "./http"
import {
  createRepairTask,
  createRepairRequest,
  listRepairRequestFiles,
  generateRepairDiagnosticsAct,
  listMyRepairTasks,
  listRepairRequestEvents,
  listRepairRequestsPage,
  markRepairRequestAwaitingCustomerApproval,
  recordRepairDiagnostics,
  recordRepairSalesDecision,
  recordRepairUnitSalesDecision,
  sendRepairRequestToSales,
  shipRepairRequest,
  updateRepairUnitDiagnostics,
  updateRepairRequest,
  updateRepairTaskStatus,
  uploadRepairRequestFiles,
} from "./repairs"

describe("repairs API", () => {
  it("requests repair requests with list params", async () => {
    const response = { count: 1, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await listRepairRequestsPage({
      page: 2,
      pageSize: 50,
      search: "RR-000010",
      status: "waiting_sales_decision",
      ordering: "-received_at",
    })

    expect(data).toEqual(response)
    expect(getSpy).toHaveBeenCalledWith("/repairs/requests/", {
      params: {
        page: 2,
        page_size: 50,
        search: "RR-000010",
        status: "waiting_sales_decision",
        ordering: "-received_at",
      },
    })
  })

  it("creates and updates repair requests", async () => {
    const request = { id: 7, number: "RR-000007", display_number: "SRV-24/15" }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: request })
    const patchSpy = vi.spyOn(http, "patch").mockResolvedValueOnce({ data: request })

    await createRepairRequest({
      display_number: "SRV-24/15",
      client_name: "Alpha",
      client_contact: "+7 999 000-00-00",
      sales_assignee: 3,
      lines: [
        {
          item: 11,
          quantity: "1.000",
        },
        {
          item: 12,
          quantity: "2.000",
        },
      ],
    })
    await updateRepairRequest(7, { notes: "Client called" })

    expect(postSpy).toHaveBeenCalledWith("/repairs/requests/", {
      display_number: "SRV-24/15",
      client_name: "Alpha",
      client_contact: "+7 999 000-00-00",
      sales_assignee: 3,
      lines: [
        {
          item: 11,
          quantity: "1.000",
        },
        {
          item: 12,
          quantity: "2.000",
        },
      ],
    })
    expect(patchSpy).toHaveBeenCalledWith("/repairs/requests/7/", { notes: "Client called" })
  })

  it("calls repair workflow actions", async () => {
    const line = { id: 11, status: "waiting_sales_decision" }
    const decision = { id: 11, status: "approved_repair", created_task: null }
    const task = { id: 14, status: "done" }
    const postSpy = vi.spyOn(http, "post")
    postSpy.mockResolvedValueOnce({ data: line })
    postSpy.mockResolvedValueOnce({ data: decision })
    postSpy.mockResolvedValueOnce({ data: task })
    postSpy.mockResolvedValueOnce({ data: task })

    await recordRepairDiagnostics(11, {
      is_warranty: false,
      failure_reason: "Out of warranty",
      notes: "Board burned",
      photos: ["photo.jpg"],
    })
    await recordRepairSalesDecision(11, {
      decision: "repair",
      reason: "Customer approved",
      assignee: 9,
    })
    await createRepairTask({
      repair_line: 11,
      assignee: 9,
    })
    await updateRepairTaskStatus(14, {
      status: "done",
      quantity_done: "1.000",
      notes: "Repaired",
    })

    expect(postSpy).toHaveBeenNthCalledWith(1, "/repairs/lines/11/diagnostics/", {
      is_warranty: false,
      failure_reason: "Out of warranty",
      notes: "Board burned",
      photos: ["photo.jpg"],
    })
    expect(postSpy).toHaveBeenNthCalledWith(2, "/repairs/lines/11/sales-decision/", {
      decision: "repair",
      reason: "Customer approved",
      assignee: 9,
    })
    expect(postSpy).toHaveBeenNthCalledWith(3, "/repairs/tasks/", {
      repair_line: 11,
      assignee: 9,
    })
    expect(postSpy).toHaveBeenNthCalledWith(4, "/repairs/tasks/14/status/", {
      status: "done",
      quantity_done: "1.000",
      notes: "Repaired",
    })
  })

  it("calls repair unit workflow actions", async () => {
    const unit = { id: 31, number: "SRV-24/15-01", status: "diagnostics" }
    const request = { id: 7, status: "waiting_sales_decision" }
    const approval = { id: 7, status: "awaiting_customer_approval" }
    const decision = { id: 31, status: "approved_repair", created_task: { id: 14 } }
    const shipped = { id: 7, status: "shipped" }
    const patchSpy = vi.spyOn(http, "patch").mockResolvedValueOnce({ data: unit })
    const postSpy = vi.spyOn(http, "post")
    postSpy.mockResolvedValueOnce({ data: request })
    postSpy.mockResolvedValueOnce({ data: approval })
    postSpy.mockResolvedValueOnce({ data: decision })
    postSpy.mockResolvedValueOnce({ data: shipped })

    await updateRepairUnitDiagnostics(31, {
      defect_description: "Does not power on",
      failure_reason: "Power supply failed",
      repair_recommendation: "Replace power supply",
      warranty_status: "non_warranty",
    })
    await sendRepairRequestToSales(7)
    await markRepairRequestAwaitingCustomerApproval(7)
    await recordRepairUnitSalesDecision(31, {
      decision: "repair",
      reason: "Customer approved",
      assignee: 9,
    })
    await shipRepairRequest(7)

    expect(patchSpy).toHaveBeenCalledWith("/repairs/units/31/", {
      defect_description: "Does not power on",
      failure_reason: "Power supply failed",
      repair_recommendation: "Replace power supply",
      warranty_status: "non_warranty",
    })
    expect(postSpy).toHaveBeenNthCalledWith(1, "/repairs/requests/7/send-to-sales/")
    expect(postSpy).toHaveBeenNthCalledWith(2, "/repairs/requests/7/awaiting-customer-approval/")
    expect(postSpy).toHaveBeenNthCalledWith(3, "/repairs/units/31/sales-decision/", {
      decision: "repair",
      reason: "Customer approved",
      assignee: 9,
    })
    expect(postSpy).toHaveBeenNthCalledWith(4, "/repairs/requests/7/ship/")
  })

  it("loads repair request events and my repair tasks", async () => {
    const events = [{ id: 1, event_type: "created" }]
    const tasks = { count: 1, next: null, previous: null, results: [{ id: 14 }] }
    const getSpy = vi.spyOn(http, "get")
    getSpy.mockResolvedValueOnce({ data: events })
    getSpy.mockResolvedValueOnce({ data: tasks })

    const eventData = await listRepairRequestEvents(7)
    const taskData = await listMyRepairTasks({ pageSize: 100, ordering: "created_at" })

    expect(eventData).toEqual(events)
    expect(taskData).toEqual(tasks)
    expect(getSpy).toHaveBeenNthCalledWith(1, "/repairs/requests/7/events/")
    expect(getSpy).toHaveBeenNthCalledWith(2, "/repairs/tasks/my/", {
      params: {
        page_size: 100,
        ordering: "created_at",
      },
    })
  })

  it("lists and uploads repair request files", async () => {
    const attachments = [{ id: 1, original_name: "acceptance-act.pdf" }]
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: attachments })
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: attachments })
    const file = new File(["repair"], "acceptance-act.pdf", { type: "application/pdf" })

    const listed = await listRepairRequestFiles(7)
    const uploaded = await uploadRepairRequestFiles(7, [file])

    expect(listed).toEqual(attachments)
    expect(uploaded).toEqual(attachments)
    expect(getSpy).toHaveBeenCalledWith("/repairs/requests/7/files/")
    expect(postSpy).toHaveBeenCalledWith(
      "/repairs/requests/7/files/",
      expect.any(FormData),
      {
        headers: { "Content-Type": "multipart/form-data" },
      },
    )
    const formData = postSpy.mock.calls[0]?.[1]
    expect((formData as FormData).getAll("files")).toEqual([file])
  })

  it("generates a repair diagnostics act attachment", async () => {
    const attachment = { id: 4, original_name: "diagnostics-act-SRV-0502.docx" }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: attachment })

    const generated = await generateRepairDiagnosticsAct(7)

    expect(generated).toEqual(attachment)
    expect(postSpy).toHaveBeenCalledWith("/repairs/requests/7/diagnostics-act/")
  })
})
