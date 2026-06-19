import type { AccessModule, AccessScope } from "./access"
import { http } from "./http"
import type { PaginatedResponse } from "./production"

export interface AccessGroupRule {
  id: number
  module: AccessModule | string
  module_label: string
  view_scope: AccessScope
  action_scope: AccessScope
  can_delete: boolean
}

export interface AccessGroup {
  id: number
  name: string
  code: string
  description: string
  is_active: boolean
  rules: AccessGroupRule[]
}

export interface UserAccessGroupSummary {
  id: number
  name: string
  code: string
  is_active: boolean
}

export interface UserAccessUser {
  id: number
  username: string
  full_name: string
  role: string
  roles: string[]
  is_active: boolean
  access_group_ids: number[]
  access_groups: UserAccessGroupSummary[]
}

export interface AccessGroupPayload {
  name?: string
  code?: string
  description?: string
  is_active?: boolean
  rules?: Array<{
    module: string
    view_scope: AccessScope
    action_scope: AccessScope
    can_delete: boolean
  }>
}

export async function listAccessGroups() {
  const { data } = await http.get<PaginatedResponse<AccessGroup>>("/auth/access-groups/", {
    params: { page_size: 500, ordering: "name" },
  })
  return data.results
}

export async function createAccessGroup(payload: AccessGroupPayload) {
  const { data } = await http.post<AccessGroup>("/auth/access-groups/", payload)
  return data
}

export async function updateAccessGroup(id: number, payload: AccessGroupPayload) {
  const { data } = await http.patch<AccessGroup>(`/auth/access-groups/${id}/`, payload)
  return data
}

export async function listUserAccessUsers(search = "") {
  const { data } = await http.get<PaginatedResponse<UserAccessUser>>("/auth/user-access/", {
    params: { page_size: 500, ordering: "full_name,username", search },
  })
  return data.results
}

export async function updateUserAccessGroups(userId: number, accessGroupIds: number[]) {
  const { data } = await http.patch<UserAccessUser>(`/auth/user-access/${userId}/`, {
    access_group_ids: accessGroupIds,
  })
  return data
}
