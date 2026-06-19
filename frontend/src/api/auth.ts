import { http } from "./http"
import type { EffectiveAccess } from "./access"

export type UserRole = "dispatcher" | "employee" | "purchaser" | "logistics" | "sales"

export interface CurrentUser {
  id: number
  username: string
  full_name: string
  role: UserRole
  roles?: UserRole[]
  is_active: boolean
  access?: EffectiveAccess
}

export interface TokenResponse {
  access: string
  refresh: string
}

export interface CurrentUserUpdatePayload {
  username: string
  full_name: string
}

export interface PasswordChangePayload {
  current_password: string
  new_password: string
}

export async function loginRequest(username: string, password: string) {
  const { data } = await http.post<TokenResponse>("/auth/token/", { username, password })
  return data
}

export async function currentUserRequest() {
  const { data } = await http.get<CurrentUser>("/auth/me/")
  return data
}

export async function updateCurrentUserRequest(payload: CurrentUserUpdatePayload) {
  const { data } = await http.patch<CurrentUser>("/auth/me/", payload)
  return data
}

export async function changePasswordRequest(payload: PasswordChangePayload) {
  await http.post("/auth/me/password/", payload)
}
