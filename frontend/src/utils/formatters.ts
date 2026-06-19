const quantityFormatter = new Intl.NumberFormat("ru-RU", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 3,
})

const moneyFormatter = new Intl.NumberFormat("ru-RU", {
  style: "currency",
  currency: "RUB",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

function parseDisplayNumber(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") return null
  const numberValue = Number(value)
  return Number.isFinite(numberValue) ? numberValue : null
}

export function formatQuantity(value: string | number | null | undefined, fallback = "-") {
  const numberValue = parseDisplayNumber(value)
  return numberValue === null ? fallback : quantityFormatter.format(numberValue)
}

export function formatMoney(value: string | number | null | undefined, fallback = "-") {
  const numberValue = parseDisplayNumber(value)
  return numberValue === null ? fallback : moneyFormatter.format(numberValue)
}

export function formatSignedQuantity(direction: string, value: string | number | null | undefined) {
  const formatted = formatQuantity(value)
  if (direction === "in") return `+${formatted}`
  if (direction === "out") return `-${formatted}`
  return formatted
}
