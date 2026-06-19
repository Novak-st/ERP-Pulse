import { afterEach, describe, expect, it, vi } from "vitest"

import { http } from "./http"
import {
  createBalanceAdjustment,
  createBalanceReceipt,
  listAllGroupedStockBalances,
  listBalanceMovements,
  listGroupedStockBalancesPage,
  listInventoryMovementsPage,
  listItemMovements,
  listStockReservationsPage,
  listStockBalancesPage,
} from "./inventory"

describe("inventory API", () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it("requests stock balances with pagination, search, warehouse, type, and ordering", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listStockBalancesPage({
      page: 2,
      pageSize: 100,
      search: "маска",
      warehouse: 3,
      itemType: "material",
      ordering: "-quantity_on_hand",
    })

    expect(getSpy).toHaveBeenCalledWith("/inventory/balances/", {
      params: {
        page: 2,
        page_size: 100,
        search: "маска",
        warehouse: 3,
        item__item_type: "material",
        ordering: "-quantity_on_hand",
      },
    })
  })

  it("calls row-scoped stock actions and movements endpoint", async () => {
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({
      data: { count: 0, next: null, previous: null, results: [] },
    })
    const postSpy = vi.spyOn(http, "post")
      .mockResolvedValueOnce({ data: {} })
      .mockResolvedValueOnce({ data: {} })

    await createBalanceReceipt(10, { quantity: "3.000", comment: "Purchase" })
    await createBalanceAdjustment(10, { actual_quantity: "2.000", comment: "Count" })
    await listBalanceMovements(10, 15)

    expect(postSpy).toHaveBeenNthCalledWith(1, "/inventory/balances/10/receipt/", {
      quantity: "3.000",
      comment: "Purchase",
    })
    expect(postSpy).toHaveBeenNthCalledWith(2, "/inventory/balances/10/adjust/", {
      actual_quantity: "2.000",
      comment: "Count",
    })
    expect(getSpy).toHaveBeenCalledWith("/inventory/balances/10/movements/", {
      params: { page_size: 15 },
    })
  })

  it("requests grouped stock balances with filters and ordering", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listGroupedStockBalancesPage({
      page: 3,
      pageSize: 50,
      search: "маска",
      warehouse: 4,
      itemType: "material",
      category: 7,
      ordering: "-quantity_on_hand",
      nonzero: true,
      belowMinimum: true,
      producedInMicroelectronics: true,
      includePrices: false,
    })

    expect(getSpy).toHaveBeenCalledWith("/inventory/balances/grouped/", {
      params: {
        page: 3,
        page_size: 50,
        search: "маска",
        warehouse: 4,
        item__item_type: "material",
        item__category: 7,
        ordering: "-quantity_on_hand",
        nonzero: "true",
        below_minimum: "true",
        produced_in_microelectronics: "true",
        include_prices: "false",
      },
    })
  })

  it("loads all grouped stock balance pages for summaries", async () => {
    const getSpy = vi.spyOn(http, "get")
      .mockResolvedValueOnce({
        data: {
          count: 101,
          next: "next",
          previous: null,
          results: Array.from({ length: 100 }, (_, index) => ({ item: index + 1 })),
        },
      })
      .mockResolvedValueOnce({
        data: {
          count: 101,
          next: null,
          previous: "previous",
          results: [{ item: 101 }],
        },
      })

    const rows = await listAllGroupedStockBalances({
      search: "profile",
      category: 7,
      itemType: "all",
      ordering: "item__name",
      includePrices: false,
    })

    expect(rows).toHaveLength(101)
    expect(getSpy).toHaveBeenNthCalledWith(1, "/inventory/balances/grouped/", {
      params: {
        page: 1,
        page_size: 100,
        search: "profile",
        item__category: 7,
        ordering: "item__name",
        include_prices: "false",
      },
    })
    expect(getSpy).toHaveBeenNthCalledWith(2, "/inventory/balances/grouped/", {
      params: {
        page: 2,
        page_size: 100,
        search: "profile",
        item__category: 7,
        ordering: "item__name",
        include_prices: "false",
      },
    })
  })

  it("requests item-wide movements with optional warehouse filter", async () => {
    const response = { count: 0, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listItemMovements(12, { warehouse: 5, pageSize: 30 })

    expect(getSpy).toHaveBeenCalledWith("/inventory/balances/item-movements/", {
      params: {
        item: 12,
        warehouse: 5,
        page_size: 30,
      },
    })
  })

  it("requests movements and reservations pages with pagination params", async () => {
    const response = { count: 125, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get")
      .mockResolvedValueOnce({ data: response })
      .mockResolvedValueOnce({ data: response })

    await listInventoryMovementsPage({ page: 3, pageSize: 25 })
    await listStockReservationsPage({ page: 2, pageSize: 100 })

    expect(getSpy).toHaveBeenNthCalledWith(1, "/inventory/movements/", {
      params: { page: 3, page_size: 25 },
    })
    expect(getSpy).toHaveBeenNthCalledWith(2, "/inventory/reservations/", {
      params: { page: 2, page_size: 100 },
    })
  })

  it("requests all movements for a production order", async () => {
    const response = { count: 1, next: null, previous: null, results: [{ id: 1 }] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const { listProductionOrderMovements } = await import("./inventory")
    const rows = await listProductionOrderMovements(42)

    expect(rows).toEqual([{ id: 1 }])
    expect(getSpy).toHaveBeenCalledWith("/inventory/movements/", {
      params: { page: 1, page_size: 100, production_order: 42 },
    })
  })
})
