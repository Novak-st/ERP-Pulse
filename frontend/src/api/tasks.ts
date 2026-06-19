import { http } from "./http"
import { buildListParams, type ListPageParams } from "./listParams"
import type { FileAttachment } from "./purchasing"
import type { PaginatedResponse } from "./production"

export interface ProductionTask {
  id: number
  assignee: number | null
  order_number: string
  order_line_no: number
  item_name: string
  operation_name: string
  operation_code: string
  assignee_username: string
  assignee_full_name: string
  status: string
  priority: number
  actual_start_at: string | null
  actual_finish_at: string | null
  planned_quantity: string
  actual_quantity: string
  executions: TaskExecution[]
  actual_duration_minutes: number
  notes: string
}

export interface TaskExecution {
  id: number
  employee: number
  employee_username: string
  employee_full_name: string
  started_at: string
  finished_at: string | null
  result: string
  quantity_done: string
  comment: string
}

export interface ProductionTaskPayload {
  assignee?: number | null
  status?: string
  notes?: string
}

export type DispatcherWorkSourceType = "production" | "repair" | "software"

export interface DispatcherWork {
  id: string
  source_type: DispatcherWorkSourceType
  source_id: number
  request_id: number
  request_number: string
  request_display_number: string
  request_title: string
  line_id: number | null
  line_no: number | null
  item_label: string
  work_title: string
  work_code: string
  assignee: number | null
  assignee_username: string
  assignee_full_name: string
  status: string
  planned_start_at: string | null
  planned_finish_at: string | null
  actual_start_at: string | null
  actual_finish_at: string | null
  planned_quantity: string | null
  actual_quantity: string | null
  notes: string
  source_url: string
  is_overdue: boolean
  created_at: string
  updated_at: string
}

export interface DispatcherWorkAssigneeSummary {
  assignee: number | null
  assignee_username: string
  assignee_full_name: string
  count: number
  in_progress_count: number
  overdue_count: number
}

export interface DispatcherWorksResponse extends PaginatedResponse<DispatcherWork> {
  assignee_summary: DispatcherWorkAssigneeSummary[]
}

export interface DispatcherWorksPageParams extends ListPageParams {
  sourceType?: DispatcherWorkSourceType | "all"
}

export type SoftwareTaskStatus = "new" | "in_work" | "done"

export interface SoftwareDevelopmentTask {
  id: number
  order: number
  order_number: string
  order_line: number | null
  order_line_no: number | null
  item_name: string
  assignee: number
  assignee_username: string
  assignee_full_name: string
  created_by: number | null
  created_by_username: string
  created_by_full_name: string
  status: SoftwareTaskStatus
  due_date: string | null
  actual_start_at: string | null
  actual_finish_at: string | null
  power_supply: string
  battery_voltage: string
  battery_capacity: string
  controller: string
  channel_1: string
  channel_1_pwm: string
  channel_2: string
  channel_2_pwm: string
  expansion_module: string
  extra_channel_1: string
  extra_channel_1_pwm: string
  extra_channel_2: string
  extra_channel_2_pwm: string
  extra_channel_3: string
  extra_channel_3_pwm: string
  has_rm: boolean
  has_telemetry: boolean
  request_comment: string
  software_version: string
  result_link: string
  result_comment: string
  created_at: string
  updated_at: string
}

export interface SoftwareDevelopmentTaskPayload {
  order: number
  order_line?: number | null
  assignee: number
  status?: SoftwareTaskStatus
  due_date?: string | null
  power_supply?: string
  battery_voltage?: string
  battery_capacity?: string
  controller?: string
  channel_1?: string
  channel_1_pwm?: string
  channel_2?: string
  channel_2_pwm?: string
  expansion_module?: string
  extra_channel_1?: string
  extra_channel_1_pwm?: string
  extra_channel_2?: string
  extra_channel_2_pwm?: string
  extra_channel_3?: string
  extra_channel_3_pwm?: string
  has_rm?: boolean
  has_telemetry?: boolean
  request_comment?: string
  software_version?: string
  result_link?: string
  result_comment?: string
}

export interface SoftwareDevelopmentTaskStatusPayload {
  status: SoftwareTaskStatus
  software_version?: string
  result_link?: string
  result_comment?: string
}

export async function listMyTasks() {
  const { data } = await http.get<PaginatedResponse<ProductionTask>>("/tasks/my/")
  return data.results
}

export async function listProductionTasks(order?: number) {
  const { data } = await http.get<PaginatedResponse<ProductionTask>>("/tasks/all/", {
    params: order ? { order } : undefined,
  })
  return data.results
}

export async function listDispatcherWorksPage(params: DispatcherWorksPageParams = {}) {
  const requestParams = buildListParams(params)
  if (params.sourceType && params.sourceType !== "all") requestParams.source_type = params.sourceType
  const { data } = await http.get<DispatcherWorksResponse>("/tasks/dispatcher-works/", {
    params: requestParams,
  })
  return data
}

export async function updateTaskStatus(id: number, status: string, quantityDone?: string) {
  const { data } = await http.post<ProductionTask>(`/tasks/${id}/status/`, {
    status,
    ...(quantityDone ? { quantity_done: quantityDone } : {}),
  })
  return data
}

export async function updateProductionTask(id: number, payload: ProductionTaskPayload) {
  const { data } = await http.patch<ProductionTask>(`/tasks/all/${id}/`, payload)
  return data
}

export async function listSoftwareDevelopmentTasks(order?: number) {
  const { data } = await http.get<PaginatedResponse<SoftwareDevelopmentTask>>("/tasks/software/", {
    params: order ? { order, page_size: 200 } : { page_size: 200 },
  })
  return data.results
}

export async function listMySoftwareDevelopmentTasks() {
  const { data } = await http.get<PaginatedResponse<SoftwareDevelopmentTask>>("/tasks/software/my/")
  return data.results
}

export async function createSoftwareDevelopmentTask(payload: SoftwareDevelopmentTaskPayload) {
  const { data } = await http.post<SoftwareDevelopmentTask>("/tasks/software/", payload)
  return data
}

export async function updateSoftwareDevelopmentTask(id: number, payload: Partial<SoftwareDevelopmentTaskPayload>) {
  const { data } = await http.patch<SoftwareDevelopmentTask>(`/tasks/software/${id}/`, payload)
  return data
}

export async function updateSoftwareDevelopmentTaskStatus(id: number, payload: SoftwareDevelopmentTaskStatusPayload) {
  const { data } = await http.post<SoftwareDevelopmentTask>(`/tasks/software/${id}/status/`, payload)
  return data
}

export async function listSoftwareDevelopmentTaskFiles(id: number) {
  const { data } = await http.get<FileAttachment[]>(`/tasks/software/${id}/files/`)
  return data
}

export async function uploadSoftwareDevelopmentTaskFiles(id: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<FileAttachment[]>(`/tasks/software/${id}/files/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function deleteSoftwareDevelopmentTaskFile(taskId: number, fileId: number) {
  await http.delete(`/tasks/software/${taskId}/files/${fileId}/`)
}
