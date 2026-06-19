import { http } from "./http"
import type { PaginatedResponse } from "./production"

export interface Operation {
  id: number
  code: string
  name: string
  department: string
  is_active: boolean
}

export interface RoutingStep {
  id: number
  specification: number
  step_no: number
  operation: number
  operation_code: string
  operation_name: string
  department: string
  planned_minutes: number | null
  is_active: boolean
}

export interface RoutingStepPayload {
  specification: number
  step_no: number
  operation: number
  planned_minutes: number | null
  is_active: boolean
}

export async function listOperations() {
  const { data } = await http.get<PaginatedResponse<Operation>>("/operations/operations/", {
    params: { is_active: true, page_size: 200, ordering: "code" },
  })
  return data.results
}

export async function listRoutingSteps(specification: number) {
  const { data } = await http.get<PaginatedResponse<RoutingStep>>("/operations/routing-steps/", {
    params: { specification, page_size: 200, ordering: "step_no" },
  })
  return data.results
}

export async function createRoutingStep(payload: RoutingStepPayload) {
  const { data } = await http.post<RoutingStep>("/operations/routing-steps/", payload)
  return data
}

export async function updateRoutingStep(id: number, payload: RoutingStepPayload) {
  const { data } = await http.put<RoutingStep>(`/operations/routing-steps/${id}/`, payload)
  return data
}

export async function deleteRoutingStep(id: number) {
  await http.delete(`/operations/routing-steps/${id}/`)
}
