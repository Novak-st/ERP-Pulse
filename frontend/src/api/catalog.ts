import { http } from "./http"
import type { FileAttachment } from "./purchasing"
import type { PaginatedResponse } from "./production"

export type ItemType = "material" | "semi_finished" | "product"

export interface UnitOfMeasure {
  id: number
  name: string
  symbol: string
}

export interface ItemCategory {
  id: number
  name: string
}

export interface Item {
  id: number
  sku: string
  name: string
  item_type: ItemType
  produced_in_microelectronics: boolean
  purchase_price: string
  minimum_stock_quantity: string
  minimum_production_quantity: string
  notes: string
  category: number
  category_name: string
  base_unit: number
  base_unit_symbol: string
}

export interface ItemPayload {
  sku: string
  name: string
  item_type: ItemType
  produced_in_microelectronics?: boolean
  purchase_price?: string
  minimum_stock_quantity?: string
  minimum_production_quantity?: string
  notes?: string
  category: number
  base_unit: number
}

export interface ItemWhereUsed {
  id: number
  specification: number
  specification_code: string
  specification_version: string
  product: number
  product_sku: string
  product_name: string
  product_unit_symbol: string
  product_quantity_on_hand: string
  line_no: number
  quantity: string
  unit: number | null
  unit_symbol: string | null
  note: string
}

export interface ItemListParams {
  itemType?: ItemType
  page?: number
  pageSize?: number
  search?: string
  category?: number | null
  ordering?: string
  producedInMicroelectronics?: boolean
}

export async function listItemsPage(params: ItemListParams = {}) {
  const requestParams: Record<string, string | number> = {}
  if (params.itemType) requestParams.item_type = params.itemType
  if (params.page) requestParams.page = params.page
  if (params.pageSize) requestParams.page_size = params.pageSize
  if (params.search?.trim()) requestParams.search = params.search.trim()
  if (params.category) requestParams.category = params.category
  if (params.ordering) requestParams.ordering = params.ordering
  if (params.producedInMicroelectronics !== undefined) {
    requestParams.produced_in_microelectronics = String(params.producedInMicroelectronics)
  }

  const { data } = await http.get<PaginatedResponse<Item>>("/catalog/items/", {
    params: requestParams,
  })
  return data
}

export async function listAllItems(params: Omit<ItemListParams, "page" | "pageSize"> = {}) {
  const pageSize = 100
  let page = 1
  const items: Item[] = []

  while (true) {
    const data = await listItemsPage({
      ...params,
      page,
      pageSize,
    })
    items.push(...data.results)
    if (!data.next || items.length >= data.count) break
    page += 1
  }

  return items
}

export async function listItems(itemType?: ItemType) {
  const data = await listItemsPage({ itemType })
  return data.results
}

export async function createItem(payload: ItemPayload) {
  const { data } = await http.post<Item>("/catalog/items/", payload)
  return data
}

export async function updateItem(id: number, payload: ItemPayload) {
  const { data } = await http.put<Item>(`/catalog/items/${id}/`, payload)
  return data
}

export async function deleteItem(id: number) {
  await http.delete(`/catalog/items/${id}/`)
}

export async function listItemWhereUsed(id: number) {
  const { data } = await http.get<ItemWhereUsed[]>(`/catalog/items/${id}/where-used/`)
  return data
}

export async function listItemFiles(id: number) {
  const { data } = await http.get<FileAttachment[]>(`/catalog/items/${id}/files/`)
  return data
}

export async function uploadItemFiles(id: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<FileAttachment[]>(`/catalog/items/${id}/files/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function deleteItemFile(itemId: number, fileId: number) {
  await http.delete(`/catalog/items/${itemId}/files/${fileId}/`)
}

export async function listCategories() {
  const { data } = await http.get<PaginatedResponse<ItemCategory>>("/catalog/categories/")
  return data.results
}

export async function listUnits() {
  const { data } = await http.get<PaginatedResponse<UnitOfMeasure>>("/catalog/units/")
  return data.results
}
