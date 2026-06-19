import type { AccessScope, EffectiveAccess } from "@/api/access"
import { hasRole, type UserRoleInput } from "./roles"

const moduleHomePaths: Record<string, string> = {
  production: "/dispatcher/production",
  microelectronics: "/dispatcher/microelectronics",
  purchases: "/employee/purchases",
  logistics: "/employee/logistics",
  repairs: "/employee/repairs",
  inventory: "/dispatcher/stock",
  catalog: "/dispatcher/nomenclature",
  specifications: "/dispatcher/specifications",
  warehouses: "/dispatcher/warehouses",
  receipts: "/dispatcher/receipts",
  users_access: "/dispatcher/users-access",
}

const homePriority = [
  "production",
  "microelectronics",
  "purchases",
  "logistics",
  "repairs",
  "inventory",
  "catalog",
  "specifications",
  "warehouses",
  "receipts",
  "users_access",
]

export type { EffectiveAccess }

export function canViewModule(access: EffectiveAccess | null | undefined, module: string) {
  return access?.[module]?.view_scope !== undefined && access[module].view_scope !== "none"
}

export function canActInModule(access: EffectiveAccess | null | undefined, module: string) {
  return access?.[module]?.action_scope !== undefined && access[module].action_scope !== "none"
}

export function moduleActionScope(access: EffectiveAccess | null | undefined, module: string): AccessScope {
  return access?.[module]?.action_scope ?? "none"
}

export function isModuleReadOnly(access: EffectiveAccess | null | undefined, module: string) {
  return canViewModule(access, module) && moduleActionScope(access, module) === "none"
}

export function canDeleteInModule(access: EffectiveAccess | null | undefined, module: string) {
  return Boolean(access?.[module]?.can_delete)
}

export function moduleHomePath(access: EffectiveAccess | null | undefined, roles?: UserRoleInput) {
  if (hasRole(roles, "employee") && !hasRole(roles, "dispatcher")) return "/employee"

  for (const module of homePriority) {
    if (canViewModule(access, module)) return moduleHomePaths[module]
  }
  if (canViewModule(access, "chats")) return "/employee/chats"
  return "/login"
}
