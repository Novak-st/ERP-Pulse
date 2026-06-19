import { describe, expect, it, vi } from "vitest"

import { http } from "./http"
import {
  createItem,
  deleteItemFile,
  listAllItems,
  listItemFiles,
  listItemWhereUsed,
  listItemsPage,
  updateItem,
  uploadItemFiles,
} from "./catalog"
import type { ItemPayload } from "./catalog"

describe("catalog API", () => {
  it("requests a paginated item page with search, category filter, and ordering", async () => {
    const response = {
      count: 125,
      next: "/api/catalog/items/?page=3",
      previous: "/api/catalog/items/",
      results: [],
    }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    const data = await listItemsPage({
      itemType: "material",
      page: 2,
      pageSize: 25,
      search: "steel",
      category: 7,
      ordering: "sku",
      producedInMicroelectronics: true,
    })

    expect(data).toEqual(response)
    expect(getSpy).toHaveBeenCalledWith("/catalog/items/", {
      params: {
        item_type: "material",
        page: 2,
        page_size: 25,
        search: "steel",
        category: 7,
        ordering: "sku",
        produced_in_microelectronics: "true",
      },
    })
  })

  it("keeps products on the same paginated item contract", async () => {
    const response = { count: 1, next: null, previous: null, results: [] }
    const getSpy = vi.spyOn(http, "get").mockResolvedValueOnce({ data: response })

    await listItemsPage({
      itemType: "product",
      page: 1,
      pageSize: 50,
      search: "табло",
      ordering: "name",
    })

    expect(getSpy).toHaveBeenCalledWith("/catalog/items/", {
      params: {
        item_type: "product",
        page: 1,
        page_size: 50,
        search: "табло",
        ordering: "name",
      },
    })
  })

  it("loads all item pages for long option lists", async () => {
    const firstPage = {
      count: 101,
      next: "/api/catalog/items/?page=2",
      previous: null,
      results: [{ id: 1, name: "First" }],
    }
    const secondPage = {
      count: 101,
      next: null,
      previous: "/api/catalog/items/",
      results: [{ id: 101, name: "Last" }],
    }
    const getSpy = vi.spyOn(http, "get")
    getSpy.mockResolvedValueOnce({ data: firstPage })
    getSpy.mockResolvedValueOnce({ data: secondPage })

    const items = await listAllItems({
      itemType: "product",
      ordering: "name",
    })

    expect(items).toEqual([...firstPage.results, ...secondPage.results])
    expect(getSpy).toHaveBeenNthCalledWith(1, "/catalog/items/", {
      params: {
        item_type: "product",
        page: 1,
        page_size: 100,
        ordering: "name",
      },
    })
    expect(getSpy).toHaveBeenNthCalledWith(2, "/catalog/items/", {
      params: {
        item_type: "product",
        page: 2,
        page_size: 100,
        ordering: "name",
      },
    })
  })

  it("sends minimum stock quantity when creating and updating items", async () => {
    const payload = {
      sku: "MAT-001",
      name: "Material",
      item_type: "material" as const,
      purchase_price: "10.000",
      minimum_stock_quantity: "5.000",
      notes: "Outdoor use",
      category: 1,
      base_unit: 2,
      produced_in_microelectronics: true,
    }
    const typedPayload = {
      ...payload,
      produced_in_microelectronics: false,
    } satisfies ItemPayload
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: { id: 1, ...payload } })
    const putSpy = vi.spyOn(http, "put").mockResolvedValueOnce({ data: { id: 1, ...payload } })

    await createItem(payload)
    await updateItem(1, typedPayload)

    expect(postSpy).toHaveBeenCalledWith("/catalog/items/", payload)
    expect(putSpy).toHaveBeenCalledWith("/catalog/items/1/", typedPayload)
  })

  it("requests item where-used rows and file attachments", async () => {
    const whereUsed = [{ id: 1, product_name: "Cabinet" }]
    const attachments = [{ id: 2, original_name: "drawing.pdf" }]
    const file = new File(["drawing"], "drawing.pdf", { type: "application/pdf" })
    const getSpy = vi.spyOn(http, "get")
      .mockResolvedValueOnce({ data: whereUsed })
      .mockResolvedValueOnce({ data: attachments })
    const postSpy = vi.spyOn(http, "post").mockResolvedValueOnce({ data: attachments })
    const deleteSpy = vi.spyOn(http, "delete").mockResolvedValueOnce({ data: null })

    const whereUsedRows = await listItemWhereUsed(10)
    const listed = await listItemFiles(10)
    const uploaded = await uploadItemFiles(10, [file])
    await deleteItemFile(10, 2)

    expect(whereUsedRows).toEqual(whereUsed)
    expect(listed).toEqual(attachments)
    expect(uploaded).toEqual(attachments)
    expect(getSpy).toHaveBeenNthCalledWith(1, "/catalog/items/10/where-used/")
    expect(getSpy).toHaveBeenNthCalledWith(2, "/catalog/items/10/files/")
    expect(postSpy).toHaveBeenCalledWith(
      "/catalog/items/10/files/",
      expect.any(FormData),
      {
        headers: { "Content-Type": "multipart/form-data" },
      },
    )
    expect((postSpy.mock.calls[0]?.[1] as FormData).getAll("files")).toEqual([file])
    expect(deleteSpy).toHaveBeenCalledWith("/catalog/items/10/files/2/")
  })
})
