export interface BusinessHistoryEvent {
  id: number | string
  actorName: string
  createdAt: string
  summary: string
  detail?: string
}

export function formatHistoryDateTime(value: string | null | undefined) {
  if (!value) return "-"
  return new Date(value).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  })
}

export function historyActorName(
  fullName: string | null | undefined,
  username: string | null | undefined,
  fallback = "Система",
) {
  return fullName || username || fallback
}
