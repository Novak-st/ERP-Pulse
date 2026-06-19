import { http } from "./http"
import { buildListParams, type ListPageParams } from "./listParams"
import type { LogisticsStatus } from "./logistics"
import type { PaginatedResponse } from "./production"

export type PurchaseStatus =
  | "new"
  | "processing"
  | "in_work"
  | "delivery"
  | "pickup"
  | "received"
  | "closed"
  | "cancelled"

export type PurchaseRequestEventType =
  | "created"
  | "updated"
  | "status_changed"
  | "receipt_confirmed"
  | "logistics_task_created"
  | "logistics_status_changed"

export interface PurchaseTag {
  id: number
  name: string
  color: string
  is_active: boolean
  sort_order: number
}

export interface PurchaseRequestLine {
  id: number
  purchase_request: number
  item: number
  item_sku: string
  item_name: string
  warehouse: number
  warehouse_code: string
  ordered_quantity: string
  received_quantity: string
  remaining_quantity: string
  notes: string
}

export interface PurchaseRequestLogisticsTask {
  id: number
  title: string
  status: LogisticsStatus
  assignee_username: string
  assignee_full_name: string
  pickup_date: string
  is_overdue: boolean
  updated_at: string
}

export interface PurchaseRequest {
  id: number
  number: string
  title: string
  status: PurchaseStatus
  created_by: number
  created_by_username: string
  created_by_full_name: string
  assignees: number[]
  tags: number[]
  due_date: string | null
  supplier_text: string
  pickup_address_text: string
  contact_text: string
  notes: string
  cancellation_reason: string
  lines: PurchaseRequestLine[]
  logistics_task: PurchaseRequestLogisticsTask | null
  created_at: string
  updated_at: string
}

export interface PurchaseRequestLinePayload {
  item: number
  warehouse: number
  ordered_quantity: string
  notes: string
}

export interface PurchaseRequestPayload {
  title: string
  status: PurchaseStatus
  assignees: number[]
  tags: number[]
  due_date: string | null
  supplier_text?: string
  pickup_address_text?: string
  contact_text?: string
  notes: string
  cancellation_reason: string
  lines: PurchaseRequestLinePayload[]
}

export interface PurchaseReceiptPayload {
  lines: Array<{ line: number; quantity: string }>
  comment?: string
}

export interface FileAttachment {
  id: number
  target_model: string
  object_id: number
  uploaded_by: number
  uploaded_by_username: string
  uploaded_by_full_name: string
  original_name: string
  mime_type: string
  size: number
  file_url: string
  created_at: string
}

export interface PurchaseRequestEvent {
  id: number
  purchase_request: number
  actor: number | null
  actor_username: string
  actor_full_name: string
  event_type: PurchaseRequestEventType
  summary: string
  metadata: Record<string, unknown>
  created_at: string
}

export async function listPurchaseRequestsPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<PurchaseRequest>>("/purchasing/requests/", {
    params: buildListParams(params),
  })
  return data
}

export async function createPurchaseRequest(payload: PurchaseRequestPayload) {
  const { data } = await http.post<PurchaseRequest>("/purchasing/requests/", payload)
  return data
}

export async function updatePurchaseRequest(id: number, payload: Partial<PurchaseRequestPayload>) {
  const { data } = await http.patch<PurchaseRequest>(`/purchasing/requests/${id}/`, payload)
  return data
}

export async function deletePurchaseRequest(id: number) {
  await http.delete(`/purchasing/requests/${id}/`)
}

export async function confirmPurchaseReceipt(id: number, payload: PurchaseReceiptPayload) {
  const { data } = await http.post<PurchaseRequest>(`/purchasing/requests/${id}/confirm_receipt/`, payload)
  return data
}

export async function listPurchaseEvents(id: number) {
  const { data } = await http.get<PurchaseRequestEvent[]>(`/purchasing/requests/${id}/events/`)
  return data
}

export async function listPurchaseFiles(id: number) {
  const { data } = await http.get<FileAttachment[]>(`/purchasing/requests/${id}/files/`)
  return data
}

export async function uploadPurchaseFiles(id: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<FileAttachment[]>(`/purchasing/requests/${id}/files/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function deletePurchaseFile(requestId: number, fileId: number) {
  await http.delete(`/purchasing/requests/${requestId}/files/${fileId}/`)
}

export async function listPurchaseTags() {
  const { data } = await http.get<PaginatedResponse<PurchaseTag>>("/purchasing/tags/", {
    params: { is_active: true, page_size: 200, ordering: "sort_order" },
  })
  return data.results
}
