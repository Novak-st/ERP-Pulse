export type ReadinessStatus = "empty" | "new" | "active" | "mixed" | "done" | string

const readinessMap: Record<string, { dotClass: string; label: string }> = {
  empty: { dotClass: "readiness-dot--muted", label: "No lines" },
  new: { dotClass: "readiness-dot--muted", label: "New" },
  active: { dotClass: "readiness-dot--active", label: "In work" },
  mixed: { dotClass: "readiness-dot--mixed", label: "Mixed" },
  done: { dotClass: "readiness-dot--done", label: "All ready" },
}

export function getReadinessPresentation(status: ReadinessStatus) {
  return readinessMap[status] ?? { dotClass: "readiness-dot--muted", label: status || "Unknown" }
}

export function getReadinessCounter({ done, total }: { done: number; total: number }) {
  return `${done}/${total} ready`
}

export function canMarkOrderReady(order: { status: string; lines_readiness_status: string }) {
  return order.lines_readiness_status === "done" && !["ready", "shipped"].includes(order.status)
}

export function canShipOrder(order: { status: string }) {
  return order.status === "ready"
}
