import type { Specification } from "@/api/bom"
import type { Item } from "@/api/catalog"
import type { ProductionOrderLinePayload } from "@/api/production"

type CostedSpecificationLine = {
  quantity: string | number
  component_purchase_price: string | number
}

type CostedSpecification = {
  lines: CostedSpecificationLine[]
}

export function nextProductionLineNo(lines: Array<Pick<ProductionOrderLinePayload, "line_no">>) {
  const maxLineNo = lines.reduce((max, line) => Math.max(max, line.line_no), 0)
  return maxLineNo + 10
}

export function applyProductionLineDefaults(
  payload: ProductionOrderLinePayload,
  product: Item | undefined,
  specifications: Specification[],
) {
  if (!product) return
  payload.item = product.id
  payload.unit = product.base_unit
  if (product.item_type === "material") {
    payload.specification = null
    return
  }
  const activeSpecification =
    specifications.find((specification) => specification.product === product.id && specification.is_active) ??
    specifications.find((specification) => specification.product === product.id)
  payload.specification = activeSpecification?.id ?? null
}

export function canAddProductionLine(
  payload: Pick<ProductionOrderLinePayload, "item" | "specification" | "warehouse" | "planned_quantity">,
  item: Item | undefined,
) {
  if (!item || !payload.item || !payload.warehouse || Number(payload.planned_quantity) <= 0) return false
  if (item.item_type === "material") return true
  return Boolean(payload.specification)
}

export function specificationUnitCost(specification: CostedSpecification | undefined) {
  if (!specification) return 0
  return specification.lines.reduce(
    (total, line) => total + Number(line.quantity) * Number(line.component_purchase_price),
    0,
  )
}

export function profitabilityPercent(salePrice: string | number, unitCost: string | number) {
  const price = Number(salePrice)
  const cost = Number(unitCost)
  if (!Number.isFinite(price) || !Number.isFinite(cost) || price <= 0 || cost <= 0) return null
  return ((price - cost) / cost) * 100
}

export function normalizeOptionalId(value: unknown) {
  const id = Number(value)
  return Number.isFinite(id) && id > 0 ? id : 0
}

export function mergeUniqueById<T extends { id: number }>(rows: T[], preservedRows: T[]) {
  const ids = new Set(rows.map((row) => row.id))
  return [...rows, ...preservedRows.filter((row) => !ids.has(row.id))]
}

export function defaultOrderNumber(totalOrders: number) {
  const date = new Date().toISOString().slice(0, 10).replaceAll("-", "")
  return `MO-${date}-${totalOrders + 1}`
}
