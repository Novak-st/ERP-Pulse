type ProductionAvailabilityInput = {
  availability_status: string
  production_type: string
  status: string
}

export function displayAvailabilityStatus(order: ProductionAvailabilityInput) {
  if (order.production_type === "to_stock" && order.status === "ready") return "completed"
  if (order.production_type === "to_order" && order.status === "shipped") return "completed"
  return order.availability_status
}

export function productionAvailabilityLabel(value: string) {
  const labels: Record<string, string> = {
    no_lines: "Без строк",
    not_checked: "Не проверено",
    available: "Обеспечен",
    shortage: "Дефицит",
    completed: "Выполнен",
  }
  return labels[value] ?? value
}

export function productionAvailabilityColor(value: string) {
  if (value === "shortage") return "error"
  if (value === "available" || value === "completed") return "success"
  return "default"
}
