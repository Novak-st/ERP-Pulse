import { http } from "./http"
import type { ItemType } from "./catalog"
import type { PaginatedResponse } from "./production"

export interface StockBalance {
  id: number
  warehouse: number
  warehouse_code: string
  warehouse_name: string
  item: number
  item_sku: string
  item_name: string
  item_type: ItemType
  quantity_on_hand: string
  quantity_reserved: string
  quantity_available: string
  unit_price: string
  inventory_value: string
}

export interface StockBalanceWarehouse {
  id: number
  warehouse: number
  warehouse_code: string
  warehouse_name: string
  quantity_on_hand: string
  quantity_reserved: string
  quantity_available: string
}

export interface GroupedStockBalance {
  item: number
  item_sku: string
  item_name: string
  item_type: ItemType
  produced_in_microelectronics: boolean
  category: number
  category_name: string
  base_unit: number
  base_unit_symbol: string
  purchase_price: string
  notes: string
  quantity_on_hand: string
  quantity_reserved: string
  quantity_available: string
  minimum_stock_quantity: string
  minimum_production_quantity: string
  unit_price: string
  inventory_value: string
  warehouses: StockBalanceWarehouse[]
}

export async function listStockBalances() {
  const data = await listStockBalancesPage()
  return data.results
}

export interface StockBalanceListParams {
  page?: number
  pageSize?: number
  search?: string
  warehouse?: number | null
  itemType?: ItemType | "all"
  category?: number | null
  ordering?: string
  nonzero?: boolean
  belowMinimum?: boolean
}

export interface GroupedStockBalanceListParams extends StockBalanceListParams {
  producedInMicroelectronics?: boolean
  includePrices?: boolean
}

export async function listStockBalancesPage(params: StockBalanceListParams = {}) {
  const requestParams: Record<string, string | number> = {}
  if (params.page) requestParams.page = params.page
  if (params.pageSize) requestParams.page_size = params.pageSize
  if (params.search?.trim()) requestParams.search = params.search.trim()
  if (params.warehouse) requestParams.warehouse = params.warehouse
  if (params.itemType && params.itemType !== "all") requestParams.item__item_type = params.itemType
  if (params.category) requestParams.item__category = params.category
  if (params.ordering) requestParams.ordering = params.ordering

  const { data } = await http.get<PaginatedResponse<StockBalance>>("/inventory/balances/", {
    params: requestParams,
  })
  return data
}

export async function listGroupedStockBalancesPage(params: GroupedStockBalanceListParams = {}) {
  const requestParams: Record<string, string | number> = {}
  if (params.page) requestParams.page = params.page
  if (params.pageSize) requestParams.page_size = params.pageSize
  if (params.search?.trim()) requestParams.search = params.search.trim()
  if (params.warehouse) requestParams.warehouse = params.warehouse
  if (params.itemType && params.itemType !== "all") requestParams.item__item_type = params.itemType
  if (params.category) requestParams.item__category = params.category
  if (params.ordering) requestParams.ordering = params.ordering
  if (params.nonzero) requestParams.nonzero = "true"
  if (params.belowMinimum) requestParams.below_minimum = "true"
  if (params.producedInMicroelectronics !== undefined) {
    requestParams.produced_in_microelectronics = String(params.producedInMicroelectronics)
  }
  if (params.includePrices !== undefined) requestParams.include_prices = String(params.includePrices)

  const { data } = await http.get<PaginatedResponse<GroupedStockBalance>>("/inventory/balances/grouped/", {
    params: requestParams,
  })
  return data
}

export async function listAllGroupedStockBalances(params: Omit<GroupedStockBalanceListParams, "page" | "pageSize"> = {}) {
  const pageSize = 100
  let page = 1
  const rows: GroupedStockBalance[] = []

  while (true) {
    const data = await listGroupedStockBalancesPage({
      ...params,
      page,
      pageSize,
    })
    rows.push(...data.results)
    if (!data.next || rows.length >= data.count) break
    page += 1
  }

  return rows
}

export interface InventoryMovement {
  id: number
  warehouse: number
  item: number
  warehouse_code: string
  item_sku: string
  item_name: string
  movement_type: string
  quantity: string
  quantity_before: string | null
  quantity_after: string | null
  comment: string
  created_by: number | null
  created_by_username: string | null
  created_by_full_name: string | null
  production_order: number | null
  production_order_number: string | null
  production_order_line: number | null
  production_order_line_no: number | null
  purchase_request_line: number | null
  purchase_request_number: string | null
  created_at: string
}

export interface StockReservation {
  id: number
  warehouse_code: string
  item_name: string
  quantity: string
  production_order: number | null
  production_order_number: string | null
  production_order_line: number | null
  created_at: string
}

export interface StockReceiptPayload {
  warehouse: number
  item: number
  quantity: string
  comment?: string
}

export interface BalanceReceiptPayload {
  quantity: string
  comment?: string
}

export interface BalanceAdjustPayload {
  actual_quantity: string
  comment: string
}

export async function listInventoryMovements() {
  const data = await listInventoryMovementsPage()
  return data.results
}

export async function listStockReservations() {
  const data = await listStockReservationsPage()
  return data.results
}

export interface InventoryListPageParams {
  page?: number
  pageSize?: number
  productionOrder?: number
}

function inventoryListParams(params: InventoryListPageParams = {}) {
  const requestParams: Record<string, number> = {}
  if (params.page) requestParams.page = params.page
  if (params.pageSize) requestParams.page_size = params.pageSize
  if (params.productionOrder) requestParams.production_order = params.productionOrder
  return requestParams
}

export async function listInventoryMovementsPage(params: InventoryListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<InventoryMovement>>("/inventory/movements/", {
    params: inventoryListParams(params),
  })
  return data
}

export async function listProductionOrderMovements(productionOrder: number) {
  const results: InventoryMovement[] = []
  let page = 1

  while (true) {
    const response = await listInventoryMovementsPage({
      page,
      pageSize: 100,
      productionOrder,
    })
    results.push(...response.results)
    if (!response.next) break
    page += 1
  }

  return results
}

export async function listStockReservationsPage(params: InventoryListPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<StockReservation>>("/inventory/reservations/", {
    params: inventoryListParams(params),
  })
  return data
}

export async function createStockReceipt(payload: StockReceiptPayload) {
  const { data } = await http.post<StockBalance>("/inventory/receipts/", payload)
  return data
}

export async function createBalanceReceipt(balanceId: number, payload: BalanceReceiptPayload) {
  const { data } = await http.post<StockBalance>(`/inventory/balances/${balanceId}/receipt/`, payload)
  return data
}

export async function createBalanceAdjustment(balanceId: number, payload: BalanceAdjustPayload) {
  const { data } = await http.post<StockBalance>(`/inventory/balances/${balanceId}/adjust/`, payload)
  return data
}

export async function listBalanceMovements(balanceId: number, pageSize = 20) {
  const { data } = await http.get<PaginatedResponse<InventoryMovement>>(
    `/inventory/balances/${balanceId}/movements/`,
    { params: { page_size: pageSize } },
  )
  return data.results
}

export interface ItemMovementParams {
  warehouse?: number | null
  pageSize?: number
}

export async function listItemMovements(itemId: number, params: ItemMovementParams = {}) {
  const requestParams: Record<string, string | number> = { item: itemId }
  if (params.warehouse) requestParams.warehouse = params.warehouse
  if (params.pageSize) requestParams.page_size = params.pageSize

  const { data } = await http.get<PaginatedResponse<InventoryMovement>>(
    "/inventory/balances/item-movements/",
    { params: requestParams },
  )
  return data.results
}
