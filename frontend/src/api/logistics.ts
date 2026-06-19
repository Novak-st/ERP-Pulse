import { http } from "./http"
import { buildListParams, type ListPageParams } from "./listParams"
import type { FileAttachment } from "./purchasing"
import type { PaginatedResponse } from "./production"

export type LogisticsStatus = "assigned" | "in_work" | "delivered"

export interface LogisticsTag {
  id: number
  name: string
  color: string
  is_active: boolean
  sort_order: number
}

export interface LogisticsTask {
  id: number
  title: string
  status: LogisticsStatus
  created_by: number
  created_by_username: string
  created_by_display_name: string
  assignee: number
  assignee_username: string
  assignee_display_name: string
  pickup_date: string
  address_text: string
  contact_text: string
  tag: string
  notes: string
  purchase_request: number | null
  purchase_request_number: string
  is_overdue: boolean
  created_at: string
  updated_at: string
}

export interface LogisticsTaskPayload {
  title: string
  assignee: number
  pickup_date: string
  address_text: string
  contact_text: string
  tag: string
  notes: string
  purchase_request: number | null
}

export type LogisticsTaskEventType = "created" | "updated" | "status_changed"

export interface LogisticsTaskEvent {
  id: number
  logistics_task: number
  actor: number | null
  actor_username: string
  actor_display_name: string
  event_type: LogisticsTaskEventType
  summary: string
  metadata: Record<string, unknown>
  created_at: string
}

export async function listLogisticsTasksPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<LogisticsTask>>("/logistics/tasks/", {
    params: buildListParams(params),
  })
  return data
}

export async function listLogisticsTags() {
  const { data } = await http.get<PaginatedResponse<LogisticsTag>>("/logistics/tags/", {
    params: { is_active: true, page_size: 200, ordering: "sort_order" },
  })
  return data.results
}

export async function createLogisticsTask(payload: LogisticsTaskPayload) {
  const { data } = await http.post<LogisticsTask>("/logistics/tasks/", payload)
  return data
}

export async function updateLogisticsTask(id: number, payload: Partial<LogisticsTaskPayload>) {
  const { data } = await http.patch<LogisticsTask>(`/logistics/tasks/${id}/`, payload)
  return data
}

export async function updateLogisticsTaskStatus(id: number, status: LogisticsStatus) {
  const { data } = await http.post<LogisticsTask>(`/logistics/tasks/${id}/status/`, { status })
  return data
}

export async function deleteLogisticsTask(id: number) {
  await http.delete(`/logistics/tasks/${id}/`)
}

export async function listLogisticsTaskEvents(id: number) {
  const { data } = await http.get<LogisticsTaskEvent[]>(`/logistics/tasks/${id}/events/`)
  return data
}

export async function listLogisticsTaskFiles(id: number) {
  const { data } = await http.get<FileAttachment[]>(`/logistics/tasks/${id}/files/`)
  return data
}

export async function uploadLogisticsTaskFiles(id: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<FileAttachment[]>(`/logistics/tasks/${id}/files/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function deleteLogisticsTaskFile(taskId: number, fileId: number) {
  await http.delete(`/logistics/tasks/${taskId}/files/${fileId}/`)
}
