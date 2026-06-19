import { http } from "./http"
import { buildListParams, type ListPageParams } from "./listParams"
import type { PaginatedResponse } from "./production"
import type { FileAttachment } from "./purchasing"

export type RepairRequestStatus =
  | "received"
  | "diagnostics"
  | "waiting_sales_decision"
  | "awaiting_customer_approval"
  | "repair_approved"
  | "in_repair"
  | "ready_for_pickup"
  | "completed"
  | "shipped"
  | "closed"
  | "cancelled"

export type RepairLineStatus =
  | "received"
  | "diagnostics"
  | "warranty_repair"
  | "waiting_sales_decision"
  | "approved_repair"
  | "repairing"
  | "repaired"
  | "return_unrepaired"
  | "returned"
  | "cancelled"

export type RepairWarrantyStatus = "unknown" | "warranty" | "non_warranty"
export type RepairCustomerDecision = "unknown" | "repair" | "return_unrepaired"
export type RepairTaskStatus = "new" | "assigned" | "in_progress" | "paused" | "done" | "cancelled"

export type RepairUnitStatus =
  | "received"
  | "diagnostics"
  | "waiting_sales_decision"
  | "approved_repair"
  | "repairing"
  | "repaired"
  | "return_unrepaired"
  | "returned"
  | "cancelled"

export interface RepairTaskExecution {
  id: number
  task: number
  employee: number
  employee_username: string
  employee_full_name: string
  started_at: string
  finished_at: string | null
  result: string
  quantity_done: string
  comment: string
  created_at: string
  updated_at: string
}

export interface RepairTask {
  id: number
  repair_request: number
  repair_request_number: string
  repair_request_display_number: string
  repair_line: number
  line_no: number
  equipment_label: string
  assignee: number
  assignee_username: string
  assignee_full_name: string
  status: RepairTaskStatus
  planned_start_at: string | null
  planned_finish_at: string | null
  actual_start_at: string | null
  actual_finish_at: string | null
  planned_quantity: string
  actual_quantity: string
  result: string
  notes: string
  executions: RepairTaskExecution[]
  created_at: string
  updated_at: string
}

export interface RepairUnit {
  id: number
  repair_request: number
  repair_request_display_number: string
  repair_line: number
  repair_line_no: number
  equipment_label: string
  unit_no: number
  number: string
  status: RepairUnitStatus
  defect_description: string
  failure_reason: string
  repair_recommendation: string
  warranty_status: RepairWarrantyStatus
  customer_decision: RepairCustomerDecision
  sales_decision_reason: string
  created_at: string
  updated_at: string
}

export interface RepairRequestLine {
  id: number
  repair_request: number
  line_no: number
  item: number | null
  item_sku: string
  item_name: string
  equipment_name: string
  equipment_label: string
  model_text: string
  serial_number: string
  quantity: string
  status: RepairLineStatus
  warranty_status: RepairWarrantyStatus
  received_condition: string
  customer_issue: string
  diagnostics_result: string
  failure_reason: string
  customer_decision: RepairCustomerDecision
  notes: string
  units: RepairUnit[]
  tasks: RepairTask[]
  created_at: string
  updated_at: string
}

export interface RepairRequest {
  id: number
  number: string
  display_number: string
  status: RepairRequestStatus
  created_by: number
  created_by_username: string
  created_by_full_name: string
  accepted_by: number
  accepted_by_username: string
  accepted_by_full_name: string
  received_at: string
  client_name: string
  client_contact: string
  sales_assignee: number | null
  sales_assignee_username: string
  sales_assignee_full_name: string
  notes: string
  cancellation_reason: string
  lines: RepairRequestLine[]
  created_at: string
  updated_at: string
}

export interface RepairRequestLinePayload {
  line_no?: number
  item?: number | null
  equipment_name?: string
  model_text?: string
  serial_number?: string
  quantity: string
  received_condition?: string
  customer_issue?: string
  notes?: string
}

export interface RepairRequestPayload {
  display_number?: string
  received_at?: string
  client_name: string
  client_contact?: string
  sales_assignee?: number | null
  notes?: string
  cancellation_reason?: string
  lines?: RepairRequestLinePayload[]
}

export type RepairRequestUpdatePayload = Omit<Partial<RepairRequestPayload>, "lines">

export interface RepairDiagnosticsPayload {
  is_warranty: boolean
  failure_reason?: string
  notes?: string
  photos?: string[]
}

export interface RepairSalesDecisionPayload {
  decision: Exclude<RepairCustomerDecision, "unknown">
  reason?: string
  assignee?: number | null
}

export interface RepairUnitDiagnosticsPayload {
  defect_description?: string
  failure_reason?: string
  repair_recommendation?: string
  warranty_status?: RepairWarrantyStatus
}

export interface RepairUnitSalesDecisionPayload {
  decision: Exclude<RepairCustomerDecision, "unknown">
  reason?: string
  assignee?: number | null
}

export interface RepairTaskStatusPayload {
  status: RepairTaskStatus
  quantity_done?: string
  notes?: string
}

export interface RepairTaskPayload {
  repair_line: number
  assignee: number
}

export interface RepairRequestEvent {
  id: number
  repair_request: number
  repair_line: number | null
  repair_task: number | null
  actor: number | null
  actor_username: string
  actor_full_name: string
  event_type: string
  summary: string
  metadata: Record<string, unknown>
  created_at: string
}

export async function listRepairRequestsPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<RepairRequest>>("/repairs/requests/", {
    params: buildListParams(params),
  })
  return data
}

export async function getRepairRequest(id: number) {
  const { data } = await http.get<RepairRequest>(`/repairs/requests/${id}/`)
  return data
}

export async function createRepairRequest(payload: RepairRequestPayload) {
  const { data } = await http.post<RepairRequest>("/repairs/requests/", payload)
  return data
}

export async function updateRepairRequest(id: number, payload: RepairRequestUpdatePayload) {
  const { data } = await http.patch<RepairRequest>(`/repairs/requests/${id}/`, payload)
  return data
}

export async function deleteRepairRequest(id: number) {
  await http.delete(`/repairs/requests/${id}/`)
}

export async function listRepairRequestEvents(id: number) {
  const { data } = await http.get<RepairRequestEvent[]>(`/repairs/requests/${id}/events/`)
  return data
}

export async function listRepairRequestFiles(id: number) {
  const { data } = await http.get<FileAttachment[]>(`/repairs/requests/${id}/files/`)
  return data
}

export async function uploadRepairRequestFiles(id: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<FileAttachment[]>(`/repairs/requests/${id}/files/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function deleteRepairRequestFile(requestId: number, fileId: number) {
  await http.delete(`/repairs/requests/${requestId}/files/${fileId}/`)
}

export async function generateRepairDiagnosticsAct(id: number) {
  const { data } = await http.post<FileAttachment>(`/repairs/requests/${id}/diagnostics-act/`)
  return data
}

export async function listRepairLinesPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<RepairRequestLine>>("/repairs/lines/", {
    params: buildListParams(params),
  })
  return data
}

export async function recordRepairDiagnostics(id: number, payload: RepairDiagnosticsPayload) {
  const { data } = await http.post<RepairRequestLine>(`/repairs/lines/${id}/diagnostics/`, payload)
  return data
}

export async function recordRepairSalesDecision(id: number, payload: RepairSalesDecisionPayload) {
  const { data } = await http.post<RepairRequestLine & { created_task: RepairTask | null }>(
    `/repairs/lines/${id}/sales-decision/`,
    payload,
  )
  return data
}

export async function updateRepairUnitDiagnostics(id: number, payload: RepairUnitDiagnosticsPayload) {
  const { data } = await http.patch<RepairUnit>(`/repairs/units/${id}/`, payload)
  return data
}

export async function sendRepairRequestToSales(id: number) {
  const { data } = await http.post<RepairRequest>(`/repairs/requests/${id}/send-to-sales/`)
  return data
}

export async function markRepairRequestAwaitingCustomerApproval(id: number) {
  const { data } = await http.post<RepairRequest>(`/repairs/requests/${id}/awaiting-customer-approval/`)
  return data
}

export async function shipRepairRequest(id: number) {
  const { data } = await http.post<RepairRequest>(`/repairs/requests/${id}/ship/`)
  return data
}

export async function recordRepairUnitSalesDecision(id: number, payload: RepairUnitSalesDecisionPayload) {
  const { data } = await http.post<RepairUnit & { created_task: RepairTask | null }>(
    `/repairs/units/${id}/sales-decision/`,
    payload,
  )
  return data
}

export async function listRepairTasksPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<RepairTask>>("/repairs/tasks/", {
    params: buildListParams(params),
  })
  return data
}

export async function listMyRepairTasks(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<RepairTask>>("/repairs/tasks/my/", {
    params: buildListParams(params),
  })
  return data
}

export async function createRepairTask(payload: RepairTaskPayload) {
  const { data } = await http.post<RepairTask>("/repairs/tasks/", payload)
  return data
}

export async function updateRepairTaskStatus(id: number, payload: RepairTaskStatusPayload) {
  const { data } = await http.post<RepairTask>(`/repairs/tasks/${id}/status/`, payload)
  return data
}
