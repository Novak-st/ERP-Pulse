import { http } from "./http"

export type AccessScope = "none" | "own" | "all"

export type AccessModule =
  | "production"
  | "microelectronics"
  | "purchases"
  | "logistics"
  | "repairs"
  | "inventory"
  | "catalog"
  | "specifications"
  | "warehouses"
  | "receipts"
  | "chats"
  | "users_access"

export interface ModuleAccess {
  module: AccessModule | string
  view_scope: AccessScope
  action_scope: AccessScope
  can_delete: boolean
}

export type EffectiveAccess = Record<string, ModuleAccess>

export interface AccessResponse {
  modules: EffectiveAccess
}

export async function getAccessRequest() {
  const { data } = await http.get<AccessResponse>("/auth/access/")
  return data.modules
}
