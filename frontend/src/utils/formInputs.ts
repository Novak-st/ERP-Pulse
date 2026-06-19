type SelectableTarget = EventTarget & {
  select?: () => void
}

export function selectInputText(event: FocusEvent) {
  const target = event.target as SelectableTarget | null
  target?.select?.()
}

export function emptyNumberToNull(value: number | null | undefined) {
  return value ? value : null
}

export function numberOrZero(value: unknown) {
  if (value === null || value === undefined || value === "") return 0

  const numericValue = Number(value)
  return Number.isFinite(numericValue) ? numericValue : 0
}

export function numberOrNull(value: unknown) {
  if (value === null || value === undefined || value === "") return null

  const numericValue = Number(value)
  return Number.isFinite(numericValue) ? numericValue : null
}
