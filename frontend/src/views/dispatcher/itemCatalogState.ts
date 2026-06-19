import { ref } from "vue"

import type { ItemType } from "@/api/catalog"
import type { StockBalanceListParams } from "@/api/inventory"

export function createItemCatalogQueryState() {
  const page = ref(1)
  const pageSize = ref(25)
  const search = ref("")
  const category = ref<number | null>(null)
  const ordering = ref("item__name")
  const nonzeroOnly = ref(false)
  const belowMinimumOnly = ref(false)

  function resetPage() {
    page.value = 1
  }

  function setSearch(value: string) {
    search.value = value
    resetPage()
  }

  function setCategory(value: number | null) {
    category.value = value
    resetPage()
  }

  function setPageSize(value: number) {
    pageSize.value = value
    resetPage()
  }

  function setOrdering(value: string) {
    ordering.value = value
    resetPage()
  }

  function setNonzeroOnly(value: boolean) {
    nonzeroOnly.value = value
    resetPage()
  }

  function setBelowMinimumOnly(value: boolean) {
    belowMinimumOnly.value = value
    resetPage()
  }

  function requestParams(itemType: ItemType | "all"): StockBalanceListParams {
    return {
      itemType,
      page: page.value,
      pageSize: pageSize.value,
      search: search.value,
      category: category.value,
      ordering: ordering.value,
      nonzero: nonzeroOnly.value,
      belowMinimum: belowMinimumOnly.value,
    }
  }

  return {
    page,
    pageSize,
    search,
    category,
    ordering,
    nonzeroOnly,
    belowMinimumOnly,
    setSearch,
    setCategory,
    setPageSize,
    setOrdering,
    setNonzeroOnly,
    setBelowMinimumOnly,
    requestParams,
  }
}
