import { describe, expect, it } from "vitest"

import { createItemCatalogQueryState } from "./itemCatalogState"

describe("item catalog query state", () => {
  it("resets to the first page when search, category, or page size changes", () => {
    const state = createItemCatalogQueryState()
    state.page.value = 4

    state.setSearch("steel")
    expect(state.page.value).toBe(1)

    state.page.value = 3
    state.setCategory(12)
    expect(state.page.value).toBe(1)

    state.page.value = 2
    state.setPageSize(100)
    expect(state.page.value).toBe(1)

    state.page.value = 5
    state.setNonzeroOnly(true)
    expect(state.page.value).toBe(1)

    state.page.value = 6
    state.setBelowMinimumOnly(true)
    expect(state.page.value).toBe(1)
  })

  it("sorts by item name by default", () => {
    const state = createItemCatalogQueryState()

    expect(state.ordering.value).toBe("item__name")
  })

  it("builds material list request params without unit filtering", () => {
    const state = createItemCatalogQueryState()
    state.setSearch("panel")
    state.setCategory(7)
    state.setOrdering("-name")
    state.setNonzeroOnly(true)
    state.setBelowMinimumOnly(true)
    state.page.value = 2

    expect(state.requestParams("material")).toEqual({
      itemType: "material",
      page: 2,
      pageSize: 25,
      search: "panel",
      category: 7,
      ordering: "-name",
      nonzero: true,
      belowMinimum: true,
    })
  })
})
