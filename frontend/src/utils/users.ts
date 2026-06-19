export interface UserNameParts {
  full_name?: string | null
  username?: string | null
}

export function userDisplayName(user: UserNameParts | null | undefined, fallback = "-") {
  return user?.full_name || user?.username || fallback
}

export function userDisplayNameFromFields(
  fullName?: string | null,
  username?: string | null,
  fallback = "-",
) {
  return userDisplayName({ full_name: fullName, username }, fallback)
}
