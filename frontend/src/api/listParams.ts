export interface ListPageParams {
  page?: number
  pageSize?: number
  search?: string
  ordering?: string
  status?: string | string[] | null
  product?: number | null
  isActive?: boolean | null
  overdue?: boolean | null
  assignee?: number | null
  tag?: string | null
}

export function buildListParams(params: ListPageParams) {
  const requestParams: Record<string, string | number | boolean> = {}
  if (params.page) requestParams.page = params.page
  if (params.pageSize) requestParams.page_size = params.pageSize
  if (params.search?.trim()) requestParams.search = params.search.trim()
  if (params.ordering) requestParams.ordering = params.ordering
  if (Array.isArray(params.status)) {
    const statuses = params.status.filter((status) => status && status !== "all")
    if (statuses.length > 0) requestParams.status = statuses.join(",")
  } else if (params.status && params.status !== "all") {
    requestParams.status = params.status
  }
  if (params.product) requestParams.product = params.product
  if (params.isActive !== null && params.isActive !== undefined) requestParams.is_active = params.isActive
  if (params.overdue !== null && params.overdue !== undefined) requestParams.overdue = params.overdue
  if (params.assignee) requestParams.assignee = params.assignee
  if (params.tag && params.tag !== "all") requestParams.tag = params.tag
  return requestParams
}
