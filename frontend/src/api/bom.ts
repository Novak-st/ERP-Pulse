import { http } from "./http"
import type { Item } from "./catalog"
import { buildListParams, type ListPageParams } from "./listParams"
import type { FileAttachment } from "./purchasing"
import type { PaginatedResponse } from "./production"

export interface SpecificationLine {
  id: number
  specification: number
  line_no: number
  component: number
  component_sku: string
  component_name: string
  component_purchase_price: string
  quantity: string
  unit: number
  unit_symbol: string
  component_type: string
  note: string
  created_at?: string
  updated_at?: string
}

export interface Specification {
  id: number
  code: string
  product: number
  product_sku: string
  product_name: string
  version: string
  is_active: boolean
  has_materials: boolean
  effective_from: string | null
  effective_to: string | null
  lines: SpecificationLine[]
  created_at?: string
  updated_at?: string
}

export interface SpecificationPayload {
  code: string
  product: number
  version: string
  is_active: boolean
  effective_from: string | null
  effective_to: string | null
}

export interface SpecificationLinePayload {
  specification: number
  line_no: number
  component: number
  quantity: string
  unit: number
  component_type: string
  note: string
}

export async function listSpecifications(product?: Item["id"]) {
  const data = await listSpecificationsPage({ product })
  return data.results
}

export async function listSpecificationsPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<Specification>>("/bom/specifications/", {
    params: buildListParams(params),
  })
  return data
}

export async function createSpecification(payload: SpecificationPayload) {
  const { data } = await http.post<Specification>("/bom/specifications/", payload)
  return data
}

export async function updateSpecification(id: number, payload: SpecificationPayload) {
  const { data } = await http.put<Specification>(`/bom/specifications/${id}/`, payload)
  return data
}

export async function deleteSpecification(id: number) {
  await http.delete(`/bom/specifications/${id}/`)
}

export async function copySpecification(id: number) {
  const { data } = await http.post<Specification>(`/bom/specifications/${id}/copy/`)
  return data
}

export async function createSpecificationLine(payload: SpecificationLinePayload) {
  const { data } = await http.post<SpecificationLine>("/bom/specification-lines/", payload)
  return data
}

export async function updateSpecificationLine(id: number, payload: SpecificationLinePayload) {
  const { data } = await http.put<SpecificationLine>(`/bom/specification-lines/${id}/`, payload)
  return data
}

export async function deleteSpecificationLine(id: number) {
  await http.delete(`/bom/specification-lines/${id}/`)
}

export async function listSpecificationFiles(id: number) {
  const { data } = await http.get<FileAttachment[]>(`/bom/specifications/${id}/files/`)
  return data
}

export async function uploadSpecificationFiles(id: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<FileAttachment[]>(`/bom/specifications/${id}/files/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function deleteSpecificationFile(specificationId: number, fileId: number) {
  await http.delete(`/bom/specifications/${specificationId}/files/${fileId}/`)
}
