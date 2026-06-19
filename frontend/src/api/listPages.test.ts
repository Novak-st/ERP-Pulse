import { describe, expect, it, vi } from "vitest"

import { copySpecification, listSpecificationsPage } from "./bom"
import { listEmployees } from "./accounts"
import { http } from "./http"
import {
  confirmPurchaseReceipt,
  createPurchaseRequest,
  listPurchaseRequestsPage,
  listPurchaseTags,
} from "./purchasing"
import {
  createLogisticsTask,
  listLogisticsTags,
  listLogisticsTasksPage,
  updateLogisticsTaskStatus,
} from "./logistics"
import {
  createRoutingStep,
  deleteRoutingStep,
  listOperations,
  listRoutingSteps,
  updateRoutingStep,
} from "./operations"
import {
  createProductionOrder,
  createProductionOrderWithLines,
  createSubProduction,
  listMicroelectronicsDefects,
  listMicroelectronicsTags,
  listMicroelectronicsWipHistory,
  listSubProductions,
  listProductionOrdersPage,
  previewProductionOrderStatus,
  receiveMicroelectronicsReadyQuantity,
  scrapMicroelectronicsQuantity,
  startMicroelectronicsBatch,
  transferMicroelectronicsWip,
  updateProductionOrderStatus,
  updateProductionOrderLineStatus,
  updateProductionOrder,
  updateProductionOrderWithLines,
} from "./production"
import { updateProductionTask } from "./tasks"
import { listWarehousesPage } from "./warehouses"

describe("paginated list APIs", () => {
  it("requests production orders with pagination, search, status, and ordering", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listProductionOrdersPage({
      page: 2,
      pageSize: 25,
      search: "заказ",
      status: "in_progress",
      ordering: "-created_at",
    })

    expect(getSpy).toHaveBeenCalledWith("/production/orders/", {
      params: {
        page: 2,
        page_size: 25,
        search: "заказ",
        status: "in_progress",
        ordering: "-created_at",
      },
    })
  })

  it("requests production orders with multiple statuses", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listProductionOrdersPage({
      status: ["new", "ready"],
    })

    expect(getSpy).toHaveBeenCalledWith("/production/orders/", {
      params: {
        status: "new,ready",
      },
    })
  })

  it("requests production orders by production area", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listProductionOrdersPage({
      productionArea: "microelectronics",
    })

    expect(getSpy).toHaveBeenCalledWith("/production/orders/", {
      params: {
        production_area: "microelectronics",
      },
    })
  })

  it("requests production orders by production type", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listProductionOrdersPage({
      productionType: "to_order",
    })

    expect(getSpy).toHaveBeenCalledWith("/production/orders/", {
      params: {
        production_type: "to_order",
      },
    })
  })

  it("requests active microelectronics tags sorted by configured order", async () => {
    const response = { count: 0, next: null, previous: null, results: [{ id: 5, name: "QC watch", color: "blue" }] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await listMicroelectronicsTags()

    expect(data).toEqual(response.results)
    expect(getSpy).toHaveBeenCalledWith("/production/microelectronics-tags/", {
      params: { is_active: true, page_size: 200, ordering: "sort_order" },
    })
  })

  it("requests specifications with pagination, search, product, active flag, and ordering", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listSpecificationsPage({
      page: 1,
      pageSize: 100,
      search: "маска",
      product: 4,
      isActive: true,
      ordering: "code",
    })

    expect(getSpy).toHaveBeenCalledWith("/bom/specifications/", {
      params: {
        page: 1,
        page_size: 100,
        search: "маска",
        product: 4,
        is_active: true,
        ordering: "code",
      },
    })
  })

  it("requests a specification copy endpoint", async () => {
    const response = { id: 10, code: "BOM-COPY", lines: [] }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await copySpecification(7)

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/bom/specifications/7/copy/")
  })

  it("requests production order creation with lines", async () => {
    const response = { id: 21, number: "MO-NEW", lines: [] }
    const payload = {
      number: "MO-NEW",
      customer_order_number: "",
      customer_name: "",
      company: "ИО Технолоджи",
      delivery: "ТК Деловые Линии",
      responsible: "Иван Иванов",
      packaging: "Короб 40x30",
      status: "new",
      production_type: "to_order",
      planned_start_at: null,
      planned_finish_at: null,
      notes: "",
      lines: [
        {
          line_no: 10,
          item: 1,
          specification: 2,
          warehouse: 3,
          planned_quantity: "1.000",
          sale_price: "0.000",
          unit: 4,
          status: "new",
          notes: "",
        },
      ],
    }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await createProductionOrderWithLines(payload)

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/production/orders/create_with_lines/", {
      ...payload,
      production_area: "general",
    })
  })

  it("requests production order creation with default general area", async () => {
    const response = { id: 21, number: "MO-NEW", lines: [] }
    const payload = {
      number: "MO-NEW",
      customer_order_number: "",
      customer_name: "",
      company: "",
      delivery: "",
      responsible: "",
      packaging: "",
      status: "new",
      production_type: "to_order",
      planned_start_at: null,
      planned_finish_at: null,
      notes: "",
    }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await createProductionOrder(payload)

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/production/orders/", {
      ...payload,
      production_area: "general",
    })
  })

  it("requests production order update with lines without injecting production area", async () => {
    const response = { id: 21, number: "MO-EDIT", lines: [] }
    const payload = {
      number: "MO-EDIT",
      customer_order_number: "",
      customer_name: "",
      company: "",
      delivery: "",
      responsible: "",
      packaging: "",
      status: "new",
      production_type: "to_order",
      planned_start_at: null,
      planned_finish_at: null,
      notes: "",
      lines: [
        {
          line_no: 10,
          item: 1,
          specification: 2,
          warehouse: 3,
          planned_quantity: "2.000",
          sale_price: "0.000",
          unit: 4,
          status: "assigned",
          notes: "",
        },
      ],
    }
    const putSpy = vi.spyOn(http, "put").mockResolvedValueOnce({ data: response })

    const data = await updateProductionOrderWithLines(21, payload)

    expect(data).toEqual(response)
    expect(putSpy).toHaveBeenCalledWith("/production/orders/21/update_with_lines/", payload)
  })

  it("requests production order update without injecting production area", async () => {
    const response = { id: 21, number: "MO-EDIT", lines: [] }
    const payload = {
      number: "MO-EDIT",
      customer_order_number: "",
      customer_name: "",
      company: "",
      delivery: "",
      responsible: "",
      packaging: "",
      status: "new",
      production_type: "to_order",
      planned_start_at: null,
      planned_finish_at: null,
      notes: "",
    }
    const putSpy = vi.spyOn(http, "put").mockResolvedValueOnce({ data: response })

    const data = await updateProductionOrder(21, payload)

    expect(data).toEqual(response)
    expect(putSpy).toHaveBeenCalledWith("/production/orders/21/", payload)
  })

  it("requests sub-production order creation", async () => {
    const response = { id: 22, number: "MO-SUB", lines: [] }
    const payload = {
      source_order_line: 9,
      component: 14,
      specification: 5,
      warehouse: 2,
      shortage_quantity: "7.000",
      planned_quantity: "12.000",
      notes: "Stock batch for parent shortage",
    }
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: response })

    const data = await createSubProduction(21, payload)

    expect(data).toEqual(response)
    expect(postSpy).toHaveBeenCalledWith("/production/orders/21/create_sub_production/", payload)
  })

  it("requests sub-production orders for a source order", async () => {
    const response = [{ id: 22, number: "PP-MO-001-01", source_order: 21 }]
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await listSubProductions(21)

    expect(data).toEqual(response)
    expect(getSpy).toHaveBeenCalledWith("/production/orders/21/sub_productions/")
  })

  it("requests operation and routing step endpoints", async () => {
    const getSpy = vi.spyOn(http, "get")
    getSpy.mockResolvedValueOnce({ data: { results: [{ id: 1, code: "CUT" }] } })
    getSpy.mockResolvedValueOnce({ data: { results: [{ id: 7, step_no: 10 }] } })
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: { id: 9 } })
    const putSpy = vi.spyOn(http, "put").mockResolvedValueOnce({ data: { id: 9, planned_minutes: 30 } })
    const deleteSpy = vi.spyOn(http, "delete").mockResolvedValueOnce({})
    const payload = {
      specification: 4,
      step_no: 10,
      operation: 2,
      planned_minutes: 25,
      is_active: true,
    }

    await listOperations()
    await listRoutingSteps(4)
    await createRoutingStep(payload)
    await updateRoutingStep(9, { ...payload, planned_minutes: 30 })
    await deleteRoutingStep(9)

    expect(getSpy).toHaveBeenNthCalledWith(1, "/operations/operations/", {
      params: { is_active: true, page_size: 200, ordering: "code" },
    })
    expect(getSpy).toHaveBeenNthCalledWith(2, "/operations/routing-steps/", {
      params: { specification: 4, page_size: 200, ordering: "step_no" },
    })
    expect(postSpy).toHaveBeenCalledWith("/operations/routing-steps/", payload)
    expect(putSpy).toHaveBeenCalledWith("/operations/routing-steps/9/", { ...payload, planned_minutes: 30 })
    expect(deleteSpy).toHaveBeenCalledWith("/operations/routing-steps/9/")
  })

  it("requests employees and task assignment endpoints", async () => {
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: { results: [{ id: 4, username: "worker" }] } })
    const patchSpy = vi.spyOn(http, "patch").mockResolvedValueOnce({ data: { id: 9, assignee: 4 } })

    await listEmployees()
    await updateProductionTask(9, { assignee: 4 })

    expect(getSpy).toHaveBeenCalledWith("/auth/employees/", {
      params: { is_active: true, page_size: 200, ordering: "full_name,username" },
    })
    expect(patchSpy).toHaveBeenCalledWith("/tasks/all/9/", { assignee: 4 })
  })

  it("requests active microelectronics production participants by module action access", async () => {
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: { results: [{ id: 5, username: "micro-worker" }] } })

    await listEmployees({ moduleAction: "microelectronics" })

    expect(getSpy).toHaveBeenCalledWith("/auth/employees/", {
      params: {
        is_active: true,
        page_size: 200,
        ordering: "full_name,username",
        module_action: "microelectronics",
      },
    })
  })

  it("requests production status transition endpoints", async () => {
    const response = { id: 21, number: "MO-READY", status: "ready", lines: [] }
    const postSpy = vi.spyOn(http, "post").mockResolvedValue({ data: response })

    await updateProductionOrderStatus(21, "ready")
    await updateProductionOrderStatus(21, "shipped")
    await updateProductionOrderStatus(21, "in_work")
    await updateProductionOrderLineStatus(9, "done")
    await previewProductionOrderStatus(21, "ready")

    expect(postSpy).toHaveBeenNthCalledWith(1, "/production/orders/21/status/", { status: "ready" })
    expect(postSpy).toHaveBeenNthCalledWith(2, "/production/orders/21/status/", { status: "shipped" })
    expect(postSpy).toHaveBeenNthCalledWith(3, "/production/orders/21/status/", { status: "in_work" })
    expect(postSpy).toHaveBeenNthCalledWith(4, "/production/order-lines/9/status/", { status: "done" })
    expect(postSpy).toHaveBeenNthCalledWith(5, "/production/orders/21/status_preview/", { status: "ready" })
  })

  it("requests microelectronics WIP action and defect endpoints", async () => {
    const response = { id: 21, number: "ME-READY", production_area: "microelectronics", lines: [] }
    const defects = [{
      order_id: 21,
      order_number: "ME-READY",
      order_line_id: 9,
      item_id: 4,
      item_sku: "PCB-CTRL",
      item_name: "Controller PCB",
      rework_quantity: "0.000",
      scrap_quantity: "0.500",
      latest_defect_reason: "No boot",
    }]
    const postSpy = vi.spyOn(http, "post").mockResolvedValue({ data: response })
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: defects })

    await startMicroelectronicsBatch(21, { target_stage: "smt", comment: "start" })
    await transferMicroelectronicsWip(21, {
      source_stage: "smt",
      target_stage: "qc",
      quantity: "1.250",
      comment: "AOI passed",
    })
    await receiveMicroelectronicsReadyQuantity(21, { quantity: "1.000", comment: "stock" })
    await scrapMicroelectronicsQuantity(21, { source_stage: "rework", quantity: "0.250", reason: "No boot" })
    const data = await listMicroelectronicsDefects()

    expect(data).toEqual(defects)
    expect(postSpy).toHaveBeenNthCalledWith(1, "/production/orders/21/microelectronics_start/", {
      target_stage: "smt",
      comment: "start",
    })
    expect(postSpy).toHaveBeenNthCalledWith(2, "/production/orders/21/microelectronics_transfer/", {
      source_stage: "smt",
      target_stage: "qc",
      quantity: "1.250",
      comment: "AOI passed",
    })
    expect(postSpy).toHaveBeenNthCalledWith(3, "/production/orders/21/microelectronics_receive/", {
      quantity: "1.000",
      comment: "stock",
    })
    expect(postSpy).toHaveBeenNthCalledWith(4, "/production/orders/21/microelectronics_scrap/", {
      source_stage: "rework",
      quantity: "0.250",
      reason: "No boot",
    })
    expect(getSpy).toHaveBeenCalledWith("/production/orders/microelectronics_defects/")
  })

  it("requests microelectronics WIP history for a production order", async () => {
    const response = [
      {
        id: 1,
        order: 21,
        order_line: 9,
        order_line_no: 10,
        item_name: "Controller PCB",
        source_stage: "qc",
        target_stage: "rework",
        quantity: "1.000",
        actor: 3,
        actor_username: "dispatcher",
        actor_full_name: "Dispatcher User",
        comment: "bad joint",
        defect_reason: "bad joint",
        created_at: "2026-06-13T09:00:00Z",
        updated_at: "2026-06-13T09:00:00Z",
      },
    ]
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await listMicroelectronicsWipHistory(21)

    expect(data).toEqual(response)
    expect(getSpy).toHaveBeenCalledWith("/production/orders/21/microelectronics_history/")
  })

  it("requests warehouses with pagination, search, and ordering", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listWarehousesPage({
      page: 3,
      pageSize: 50,
      search: "склад",
      ordering: "name",
    })

    expect(getSpy).toHaveBeenCalledWith("/warehouses/warehouses/", {
      params: {
        page: 3,
        page_size: 50,
        search: "склад",
        ordering: "name",
      },
    })
  })

  it("requests purchase board endpoints", async () => {
    const pageResponse = { count: 1, next: null, previous: null, results: [{ id: 7, number: "PR-000007" }] }
    const requestPayload = {
      title: "PCB components",
      status: "new" as const,
      assignees: [2],
      tags: [4],
      due_date: null,
      supplier_text: "Supplier",
      pickup_address_text: "",
      contact_text: "",
      notes: "",
      cancellation_reason: "",
      lines: [{ item: 10, warehouse: 3, ordered_quantity: "5.000", notes: "" }],
    }
    const receiptPayload = { lines: [{ line: 9, quantity: "2.000" }], comment: "Checked" }
    const getSpy = vi.spyOn(http, "get")
    getSpy.mockResolvedValueOnce({ data: pageResponse })
    getSpy.mockResolvedValueOnce({ data: { results: [{ id: 4, name: "Urgent" }] } })
    const postSpy = vi.spyOn(http, "post")
    postSpy.mockResolvedValueOnce({ data: { id: 7, number: "PR-000007" } })
    postSpy.mockResolvedValueOnce({ data: { id: 7, status: "received" } })

    await listPurchaseRequestsPage({ page: 2, pageSize: 50, search: "steel", status: "pickup" })
    await listPurchaseTags()
    await createPurchaseRequest(requestPayload)
    await confirmPurchaseReceipt(7, receiptPayload)

    expect(getSpy).toHaveBeenNthCalledWith(1, "/purchasing/requests/", {
      params: { page: 2, page_size: 50, search: "steel", status: "pickup" },
    })
    expect(getSpy).toHaveBeenNthCalledWith(2, "/purchasing/tags/", {
      params: { is_active: true, page_size: 200, ordering: "sort_order" },
    })
    expect(postSpy).toHaveBeenNthCalledWith(1, "/purchasing/requests/", requestPayload)
    expect(postSpy).toHaveBeenNthCalledWith(2, "/purchasing/requests/7/confirm_receipt/", receiptPayload)
  })

  it("requests logistics endpoints", async () => {
    const pageResponse = { count: 1, next: null, previous: null, results: [{ id: 5, title: "Pickup" }] }
    const payload = {
      title: "Pickup",
      assignee: 4,
      pickup_date: "2026-05-30",
      address_text: "Address",
      contact_text: "Contact",
      tag: "",
      notes: "",
      purchase_request: null,
    }
    const getSpy = vi.spyOn(http, "get")
      .mockResolvedValueOnce({ data: pageResponse })
      .mockResolvedValueOnce({ data: pageResponse })
      .mockResolvedValueOnce({ data: { results: [{ id: 8, name: "Соларворкс" }] } })
    const postSpy = vi.spyOn(http, "post")
    postSpy.mockResolvedValueOnce({ data: { id: 5, title: "Pickup" } })
    postSpy.mockResolvedValueOnce({ data: { id: 5, status: "delivered" } })

    await listLogisticsTasksPage({ page: 1, pageSize: 25, status: "assigned", ordering: "pickup_date", assignee: 4 })
    await listLogisticsTasksPage({ page: 1, pageSize: 25, status: ["assigned", "in_work"], tag: "Соларворкс" })
    await listLogisticsTags()
    await createLogisticsTask(payload)
    await updateLogisticsTaskStatus(5, "delivered")

    expect(getSpy).toHaveBeenCalledWith("/logistics/tasks/", {
      params: { page: 1, page_size: 25, status: "assigned", ordering: "pickup_date", assignee: 4 },
    })
    expect(getSpy).toHaveBeenNthCalledWith(2, "/logistics/tasks/", {
      params: { page: 1, page_size: 25, status: "assigned,in_work", tag: "Соларворкс" },
    })
    expect(getSpy).toHaveBeenNthCalledWith(3, "/logistics/tags/", {
      params: { is_active: true, page_size: 200, ordering: "sort_order" },
    })
    expect(postSpy).toHaveBeenNthCalledWith(1, "/logistics/tasks/", payload)
    expect(postSpy).toHaveBeenNthCalledWith(2, "/logistics/tasks/5/status/", { status: "delivered" })
  })
})
