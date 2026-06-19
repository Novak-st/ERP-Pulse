import { http } from "./http"
import type { PaginatedResponse } from "./production"

export interface Employee {
  id: number
  username: string
  full_name: string
  role: string
  roles: string[]
  is_active: boolean
}

export interface EmployeeListParams {
  moduleAction?: string
}

export async function listEmployees(options?: EmployeeListParams) {
  const params: Record<string, string | number | boolean> = {
    is_active: true,
    page_size: 200,
    ordering: "full_name,username",
  }
  if (options?.moduleAction) params.module_action = options.moduleAction
  const { data } = await http.get<PaginatedResponse<Employee>>("/auth/employees/", { params })
  return data.results
}

export interface UserListParams {
  role?: string
  primaryRole?: string
}

export async function listUsers(roleOrParams?: string | UserListParams) {
  const params: Record<string, string | number | boolean> = {
    is_active: true,
    page_size: 200,
    ordering: "full_name,username",
  }
  if (typeof roleOrParams === "string") {
    params.role = roleOrParams
  } else if (roleOrParams) {
    if (roleOrParams.role) params.role = roleOrParams.role
    if (roleOrParams.primaryRole) params.primary_role = roleOrParams.primaryRole
  }
  const { data } = await http.get<PaginatedResponse<Employee>>("/auth/users/", { params })
  return data.results
}
