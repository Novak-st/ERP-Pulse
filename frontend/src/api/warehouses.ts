import { http } from "./http"
import { buildListParams, type ListPageParams } from "./listParams"
import type { PaginatedResponse } from "./production"

export interface Warehouse {
  id: number
  code: string
  name: string
}

export interface WarehousePayload {
  code: string
  name: string
}

export async function listWarehouses() {
  const data = await listWarehousesPage()
  return data.results
}

export async function listWarehousesPage(params: ListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<Warehouse>>("/warehouses/warehouses/", {
    params: buildListParams(params),
  })
  return data
}

export async function createWarehouse(payload: WarehousePayload) {
  const { data } = await http.post<Warehouse>("/warehouses/warehouses/", payload)
  return data
}

export async function updateWarehouse(id: number, payload: WarehousePayload) {
  const { data } = await http.put<Warehouse>(`/warehouses/warehouses/${id}/`, payload)
  return data
}

export async function deleteWarehouse(id: number) {
  await http.delete(`/warehouses/warehouses/${id}/`)
}
