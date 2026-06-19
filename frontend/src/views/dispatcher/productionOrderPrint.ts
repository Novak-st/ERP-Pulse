import ioTechPrintLogoUrl from "@/assets/brand/io-tech-print-logo.png"
import ioSolarLogoUrl from "@/assets/brand/io-solar-logo.png"

const printDateFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
})

const mainDateFormatter = new Intl.DateTimeFormat("ru-RU", {
  day: "2-digit",
  month: "2-digit",
  year: "2-digit",
})

const quantityFormatter = new Intl.NumberFormat("ru-RU", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 3,
})

function parseDate(value: string | null | undefined) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function productionPrintCompanyKey(company: string | null | undefined) {
  const normalizedCompany = (company ?? "").trim().toLocaleLowerCase("ru-RU")
  return normalizedCompany.includes("ио солар") ? "io-solar" : "io-tech"
}

export function formatProductionPrintDate(value: string | null | undefined) {
  const date = parseDate(value)
  return date ? printDateFormatter.format(date) : ""
}

export function formatProductionPrintMainDate(value: string | null | undefined) {
  const date = parseDate(value)
  return date ? mainDateFormatter.format(date) : ""
}

export function formatProductionPrintQuantity(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") return ""
  const numberValue = Number(value)
  return Number.isFinite(numberValue) ? quantityFormatter.format(numberValue) : ""
}

export function productionPrintLogoForCompany(company: string | null | undefined) {
  return productionPrintCompanyKey(company) === "io-solar" ? ioSolarLogoUrl : ioTechPrintLogoUrl
}
