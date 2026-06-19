import type { UserRole } from "@/api/auth"

export type UserRoleInput = UserRole | UserRole[] | string | string[] | null | undefined

export function normalizeRoles(roles: UserRoleInput): string[] {
  if (!roles) return []
  return Array.isArray(roles) ? roles : [roles]
}

export function hasRole(roles: UserRoleInput, role: UserRole) {
  return normalizeRoles(roles).includes(role)
}

export function preferredHomePath(roles: UserRoleInput) {
  if (hasRole(roles, "dispatcher")) return "/dispatcher"
  if (hasRole(roles, "employee")) return "/employee"
  if (hasRole(roles, "purchaser")) return "/employee/purchases"
  if (hasRole(roles, "logistics")) return "/employee/logistics"
  if (hasRole(roles, "sales")) return "/employee/repairs"
  return "/login"
}

export function hasRequiredRole(userRoles: UserRoleInput, requiredRole: unknown) {
  const acceptedRoles = Array.isArray(requiredRole) ? requiredRole : [requiredRole]
  return (
    !requiredRole ||
    acceptedRoles.some((role) => typeof role === "string" && normalizeRoles(userRoles).includes(role))
  )
}
