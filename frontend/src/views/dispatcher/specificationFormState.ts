import type { Item } from "@/api/catalog"
import type { Specification, SpecificationLinePayload } from "@/api/bom"

export function nextLineNo(specification: Pick<Specification, "lines"> | null) {
  const maxLineNo = specification?.lines.reduce((max, line) => Math.max(max, line.line_no), 0) ?? 0
  return maxLineNo + 10
}

export function applyComponentDefaults(payload: SpecificationLinePayload, component: Item | undefined) {
  if (!component) return
  payload.component = component.id
  payload.unit = component.base_unit
  payload.component_type = component.item_type
}

export function specificationCode(product: Item | undefined, version: string) {
  const sku = product?.sku || "NEW"
  return `BOM-${sku}-${version || "v1"}`.slice(0, 50)
}
