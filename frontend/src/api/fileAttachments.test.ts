import { describe, expect, it, vi } from "vitest"

import { deleteSpecificationFile } from "./bom"
import { deleteLogisticsTaskFile } from "./logistics"
import { http } from "./http"
import { deletePurchaseFile, deletePurchaseRequest } from "./purchasing"
import { deleteProductionOrderFile } from "./production"
import { deleteRepairRequestFile } from "./repairs"

describe("file attachment API helpers", () => {
  it("deletes files from purchase, logistics, repair, production, and specification targets", async () => {
    const deleteSpy = vi.spyOn(http, "delete").mockResolvedValue({ data: null })

    await deletePurchaseFile(10, 101)
    await deleteLogisticsTaskFile(20, 202)
    await deleteRepairRequestFile(30, 303)
    await deleteProductionOrderFile(40, 404)
    await deleteSpecificationFile(50, 505)

    expect(deleteSpy).toHaveBeenNthCalledWith(1, "/purchasing/requests/10/files/101/")
    expect(deleteSpy).toHaveBeenNthCalledWith(2, "/logistics/tasks/20/files/202/")
    expect(deleteSpy).toHaveBeenNthCalledWith(3, "/repairs/requests/30/files/303/")
    expect(deleteSpy).toHaveBeenNthCalledWith(4, "/production/orders/40/files/404/")
    expect(deleteSpy).toHaveBeenNthCalledWith(5, "/bom/specifications/50/files/505/")
  })

  it("deletes a purchase request through the request endpoint", async () => {
    const deleteSpy = vi.spyOn(http, "delete").mockResolvedValue({ data: null })

    await deletePurchaseRequest(12)

    expect(deleteSpy).toHaveBeenCalledWith("/purchasing/requests/12/")
  })
})
