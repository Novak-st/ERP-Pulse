import { http } from "./http"
import { buildListParams, type ListPageParams } from "./listParams"
import type { ItemType } from "./catalog"
import type { FileAttachment } from "./purchasing"

export interface PaginatedResponse<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export type ProductionArea = "general" | "microelectronics"
export type ProductionType = "to_order" | "to_stock"

export interface MicroelectronicsTag {
  id: number
  name: string
  color: string
  is_active: boolean
  sort_order: number
  created_at: string
  updated_at: string
}

export type MicroelectronicsStage =
  | "plan"
  | "smt"
  | "manual_assembly"
  | "flashing"
  | "qc"
  | "ready_for_stock"
  | "rework"
  | "scrap"

export type MicroelectronicsMovementStage = MicroelectronicsStage | "stock"

export type MicroelectronicsStartStage = Extract<
  MicroelectronicsStage,
  "smt" | "manual_assembly" | "flashing" | "qc"
>

export type MicroelectronicsActiveStage = Extract<
  MicroelectronicsStage,
  "smt" | "manual_assembly" | "flashing" | "qc" | "ready_for_stock" | "rework"
>

export type MicroelectronicsWipBalances = Partial<Record<MicroelectronicsStage, string>>

export interface MicroelectronicsAssignmentAssignee {
  id: number
  username: string
  full_name: string
}

export interface MicroelectronicsStageAssignment {
  id: number
  stage: MicroelectronicsMovementStage
  quantity: string
  assignees: MicroelectronicsAssignmentAssignee[]
  comment: string
}

export type MicroelectronicsWipAssignments = Partial<Record<MicroelectronicsMovementStage, MicroelectronicsStageAssignment[]>>

export interface ProductionOrdersPageParams extends ListPageParams {
  productionArea?: ProductionArea
  productionType?: ProductionType
}

export interface ProductionOrderLine {
  id: number
  order: number
  line_no: number
  item: number
  item_sku: string
  item_name: string
  specification: number | null
  specification_code: string
  specification_version: string
  warehouse: number
  warehouse_code: string
  unit: number | null
  unit_symbol: string
  planned_quantity: string
  unit_cost: string
  sale_price: string
  profitability_percent: string
  produced_quantity: string
  scrapped_quantity: string
  shipped_quantity: string
  has_open_reservations: boolean
  status: string
  notes: string
}

export interface ProductionOrder {
  id: number
  number: string
  customer_order_number: string
  customer_name: string
  company: string
  delivery: string
  responsible: string
  packaging: string
  source_order: number | null
  source_order_number: string
  source_order_line: number | null
  source_order_line_no: number | null
  source_component: number | null
  source_component_name: string
  source_component_sku: string
  source_shortage_quantity: string
  status: string
  production_type: string
  author_username: string
  author_full_name: string
  planned_start_at: string | null
  planned_finish_at: string | null
  actual_shipped_at: string | null
  places_count: number | null
  notes: string
  lines: ProductionOrderLine[]
  lines_count: number
  primary_item_name: string
  primary_unit_symbol: string
  planned_quantity_total: string
  produced_quantity_total: string
  shipped_quantity_total: string
  availability_status: string
  availability_checked_at: string | null
  tasks_status: string
  has_shortage: boolean
  has_unready_lines: boolean
  has_open_material_reservations: boolean
  open_material_reservations_count: number
  lines_done_count: number
  lines_total_count: number
  lines_readiness_status: string
  production_area: ProductionArea
  pcb_revision: string
  firmware_version: string
  defect_notes: string
  microelectronics_tags: number[]
  wip_balances: MicroelectronicsWipBalances
  wip_assignments: MicroelectronicsWipAssignments
  created_at: string
}

export type ProductionOrderSummary = Omit<ProductionOrder, "lines">

export interface ProductionOrderKpis {
  in_work: number
  company_io_technology: number
  company_io_solar: number
  overdue: number
  ready: number
  shipped: number
  shipped_late: number
}

export interface ProductionOrderPayload {
  number: string
  customer_order_number: string
  customer_name: string
  company: string
  delivery: string
  responsible: string
  packaging: string
  status: string
  production_type: string
  production_area?: ProductionArea
  pcb_revision?: string
  firmware_version?: string
  defect_notes?: string
  microelectronics_tags?: number[]
  planned_start_at: string | null
  planned_finish_at: string | null
  notes: string
}

export interface ProductionOrderLinePayload {
  order: number
  line_no: number
  item: number
  specification: number | null
  warehouse: number
  planned_quantity: string
  sale_price: string
  unit: number | null
  status: string
  notes: string
}

export interface ProductionOrderWithLinesPayload extends ProductionOrderPayload {
  lines: Omit<ProductionOrderLinePayload, "order">[]
}

export interface AvailabilityRequirement {
  item_id: number
  item_sku: string
  item_name: string
  item_type: ItemType
  supply_warehouse_id: number
  supply_warehouse_code: string
  supply_balance_id: number | null
  is_manufacturable: boolean
  active_specification_id: number | null
  needed_quantity: string
  on_hand_quantity: string
  available_quantity: string
  reserved_for_order_quantity: string
  remaining_shortage_quantity: string
  shortage_quantity: string
  production_shortage_quantity: string
  suggested_production_quantity: string
  supply_status: "not_needed" | "available" | "needs_supply" | "partially_reserved" | "reserved"
}

export interface SubProductionPayload {
  source_order_line: number
  component: number
  specification: number
  warehouse: number
  shortage_quantity: string
  planned_quantity: string
  notes: string
}

export interface AvailabilityLine {
  line_id: number
  planned_quantity: string
  finished_good_on_hand_quantity: string
  finished_good_reserved_quantity: string
  finished_good_available_quantity: string
  finished_good_shortage_quantity: string
  required: AvailabilityRequirement[]
}

export interface AvailabilityReport {
  lines: AvailabilityLine[]
  missing_specifications: number[]
  missing_routing: number[]
}

export interface StockTransitionOperation {
  direction: "in" | "out" | "reserve"
  operation: string
  item_id: number
  item_name: string
  warehouse_code: string
  quantity: string
  quantity_before: string
  quantity_after: string
}

export interface StatusTransitionPreview {
  status: string
  operations: StockTransitionOperation[]
}

export interface ProductionLineActionPreview {
  action: string
  operations: StockTransitionOperation[]
}

export interface ProductionShipmentLine {
  id: number
  order_line: number
  order_line_no: number
  item: number
  item_sku: string
  item_name: string
  warehouse: number
  warehouse_code: string
  quantity: string
}

export interface ProductionShipment {
  id: number
  number: string
  order: number
  status: string
  shipped_at: string | null
  notes: string
  lines: ProductionShipmentLine[]
  created_at: string
  updated_at: string
}

export interface MicroelectronicsStartPayload {
  target_stage: MicroelectronicsStartStage
  comment?: string
  assignees?: number[]
}

export interface MicroelectronicsTransferPayload {
  source_stage: MicroelectronicsActiveStage
  target_stage: MicroelectronicsActiveStage
  quantity: string
  comment?: string
  assignees?: number[]
}

export interface MicroelectronicsReceiptPayload {
  quantity: string
  comment?: string
}

export interface MicroelectronicsScrapPayload {
  source_stage: MicroelectronicsActiveStage
  quantity: string
  reason: string
}

export interface MicroelectronicsDefectReportRow {
  order_id: number
  order_number: string
  order_line_id: number
  item_id: number
  item_sku: string
  item_name: string
  rework_quantity: string | number
  scrap_quantity: string | number
  latest_defect_reason: string
}

export interface MicroelectronicsWipMovement {
  id: number
  order: number
  order_line: number
  order_line_no: number
  item_name: string
  source_stage: MicroelectronicsMovementStage
  target_stage: MicroelectronicsMovementStage
  quantity: string
  actor: number | null
  actor_username: string | null
  actor_full_name: string | null
  assignees: MicroelectronicsAssignmentAssignee[]
  comment: string
  defect_reason: string
  created_at: string
  updated_at: string
}

function buildProductionOrderListParams(params: ProductionOrdersPageParams) {
  const requestParams = buildListParams(params)
  if (params.productionArea) requestParams.production_area = params.productionArea
  if (params.productionType) requestParams.production_type = params.productionType
  return requestParams
}

function withProductionOrderDefaults<T extends ProductionOrderPayload>(payload: T): T & { production_area: ProductionArea } {
  return {
    ...payload,
    production_area: payload.production_area ?? "general",
  }
}

export async function listProductionOrders() {
  const data = await listProductionOrdersPage()
  return data.results
}

export async function listProductionOrdersPage(params: ProductionOrdersPageParams = {}) {
  const { data } = await http.get<PaginatedResponse<ProductionOrderSummary>>("/production/orders/", {
    params: buildProductionOrderListParams(params),
  })
  return data
}

export async function getProductionOrderKpis() {
  const { data } = await http.get<ProductionOrderKpis>("/production/orders/kpis/")
  return data
}

export async function listMicroelectronicsTags() {
  const { data } = await http.get<PaginatedResponse<MicroelectronicsTag>>("/production/microelectronics-tags/", {
    params: { is_active: true, page_size: 200, ordering: "sort_order" },
  })
  return data.results
}

export async function getProductionOrder(id: number) {
  const { data } = await http.get<ProductionOrder>(`/production/orders/${id}/`)
  return data
}

export async function createProductionOrder(payload: ProductionOrderPayload) {
  const { data } = await http.post<ProductionOrder>("/production/orders/", withProductionOrderDefaults(payload))
  return data
}

export async function createProductionOrderWithLines(payload: ProductionOrderWithLinesPayload) {
  const { data } = await http.post<ProductionOrder>(
    "/production/orders/create_with_lines/",
    withProductionOrderDefaults(payload),
  )
  return data
}

export async function updateProductionOrderWithLines(id: number, payload: ProductionOrderWithLinesPayload) {
  const { data } = await http.put<ProductionOrder>(
    `/production/orders/${id}/update_with_lines/`,
    payload,
  )
  return data
}

export async function updateProductionOrder(id: number, payload: ProductionOrderPayload) {
  const { data } = await http.put<ProductionOrder>(`/production/orders/${id}/`, payload)
  return data
}

export async function updateProductionOrderStatus(id: number, status: string) {
  const { data } = await http.post<ProductionOrder>(`/production/orders/${id}/status/`, { status })
  return data
}

export async function previewProductionOrderStatus(id: number, status: string) {
  const { data } = await http.post<StatusTransitionPreview>(
    `/production/orders/${id}/status_preview/`,
    { status },
  )
  return data
}

export async function deleteProductionOrder(id: number) {
  await http.delete(`/production/orders/${id}/`)
}

export async function listProductionOrderFiles(id: number) {
  const { data } = await http.get<FileAttachment[]>(`/production/orders/${id}/files/`)
  return data
}

export async function uploadProductionOrderFiles(id: number, files: File[]) {
  const formData = new FormData()
  files.forEach((file) => formData.append("files", file))
  const { data } = await http.post<FileAttachment[]>(`/production/orders/${id}/files/`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  })
  return data
}

export async function deleteProductionOrderFile(orderId: number, fileId: number) {
  await http.delete(`/production/orders/${orderId}/files/${fileId}/`)
}

export async function createProductionOrderLine(payload: ProductionOrderLinePayload) {
  const { data } = await http.post<ProductionOrderLine>("/production/order-lines/", payload)
  return data
}

export async function updateProductionOrderLine(id: number, payload: ProductionOrderLinePayload) {
  const { data } = await http.put<ProductionOrderLine>(`/production/order-lines/${id}/`, payload)
  return data
}

export async function updateProductionOrderLineStatus(id: number, status: string) {
  const { data } = await http.post<ProductionOrderLine>(`/production/order-lines/${id}/status/`, { status })
  return data
}

export async function reserveProductionOrderLine(id: number) {
  const { data } = await http.post<ProductionOrderLine>(`/production/order-lines/${id}/reserve/`)
  return data
}

export async function previewProductionOrderLineReserve(id: number) {
  const { data } = await http.post<ProductionLineActionPreview>(`/production/order-lines/${id}/reserve_preview/`)
  return data
}

export async function cancelProductionOrderLineReserve(id: number) {
  const { data } = await http.post<ProductionOrderLine>(`/production/order-lines/${id}/cancel_reserve/`)
  return data
}

export async function previewProductionOrderLineCancelReserve(id: number) {
  const { data } = await http.post<ProductionLineActionPreview>(`/production/order-lines/${id}/cancel_reserve_preview/`)
  return data
}

export async function markProductionOrderLineReady(id: number, payload: { quantity?: string | null; places_count?: number | null } = {}) {
  const { data } = await http.post<ProductionOrderLine>(`/production/order-lines/${id}/mark_ready/`, payload)
  return data
}

export async function previewProductionOrderLineReady(id: number, payload: { quantity?: string | null } = {}) {
  const { data } = await http.post<ProductionLineActionPreview>(`/production/order-lines/${id}/mark_ready_preview/`, payload)
  return data
}

export async function reverseProductionOrderLineReady(id: number) {
  const { data } = await http.post<ProductionOrderLine>(`/production/order-lines/${id}/reverse_ready/`)
  return data
}

export async function previewProductionOrderLineReverseReady(id: number) {
  const { data } = await http.post<ProductionLineActionPreview>(`/production/order-lines/${id}/reverse_ready_preview/`)
  return data
}

export async function generateProductionOrderLineTasks(id: number) {
  const { data } = await http.post<{ created: number }>(`/production/order-lines/${id}/generate_tasks/`)
  return data
}

export async function shipProductionOrderLine(id: number, payload: { quantity?: string | null; notes?: string }) {
  const { data } = await http.post<ProductionShipment>(`/production/order-lines/${id}/ship/`, payload)
  return data
}

export async function deleteProductionOrderLine(id: number) {
  await http.delete(`/production/order-lines/${id}/`)
}

export async function analyzeProductionOrder(id: number) {
  const { data } = await http.post<AvailabilityReport>(`/production/orders/${id}/analyze/`)
  return data
}

export async function getProductionOrderMaterialRequirements(id: number) {
  const { data } = await http.get<AvailabilityReport>(`/production/orders/${id}/material_requirements/`)
  return data
}

export async function generateProductionTasks(id: number) {
  const { data } = await http.post<{ created: number }>(`/production/orders/${id}/generate_tasks/`)
  return data
}

export async function createSubProduction(orderId: number, payload: SubProductionPayload) {
  const { data } = await http.post<ProductionOrder>(
    `/production/orders/${orderId}/create_sub_production/`,
    payload,
  )
  return data
}

export async function listSubProductions(orderId: number) {
  const { data } = await http.get<ProductionOrderSummary[]>(
    `/production/orders/${orderId}/sub_productions/`,
  )
  return data
}

export async function startMicroelectronicsBatch(id: number, payload: MicroelectronicsStartPayload) {
  const { data } = await http.post<ProductionOrder>(`/production/orders/${id}/microelectronics_start/`, payload)
  return data
}

export async function transferMicroelectronicsWip(id: number, payload: MicroelectronicsTransferPayload) {
  const { data } = await http.post<ProductionOrder>(`/production/orders/${id}/microelectronics_transfer/`, payload)
  return data
}

export async function receiveMicroelectronicsReadyQuantity(id: number, payload: MicroelectronicsReceiptPayload) {
  const { data } = await http.post<ProductionOrder>(`/production/orders/${id}/microelectronics_receive/`, payload)
  return data
}

export async function scrapMicroelectronicsQuantity(id: number, payload: MicroelectronicsScrapPayload) {
  const { data } = await http.post<ProductionOrder>(`/production/orders/${id}/microelectronics_scrap/`, payload)
  return data
}

export async function listMicroelectronicsDefects() {
  const { data } = await http.get<MicroelectronicsDefectReportRow[]>("/production/orders/microelectronics_defects/")
  return data
}

export async function listMicroelectronicsWipHistory(id: number) {
  const { data } = await http.get<MicroelectronicsWipMovement[]>(`/production/orders/${id}/microelectronics_history/`)
  return data
}
