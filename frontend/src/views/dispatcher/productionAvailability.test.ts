import { describe, expect, it } from "vitest"

import {
  displayAvailabilityStatus,
  productionAvailabilityColor,
  productionAvailabilityLabel,
} from "./productionAvailability"

describe("production availability presentation", () => {
  it("marks stock orders as completed only when they are ready", () => {
    expect(displayAvailabilityStatus({
      availability_status: "shortage",
      production_type: "to_stock",
      status: "ready",
    })).toBe("completed")

    expect(displayAvailabilityStatus({
      availability_status: "shortage",
      production_type: "to_stock",
      status: "in_work",
    })).toBe("shortage")
  })

  it("marks customer orders as completed only when they are shipped", () => {
    expect(displayAvailabilityStatus({
      availability_status: "shortage",
      production_type: "to_order",
      status: "shipped",
    })).toBe("completed")

    expect(displayAvailabilityStatus({
      availability_status: "shortage",
      production_type: "to_order",
      status: "ready",
    })).toBe("shortage")
  })

  it("shows completed availability as fulfilled", () => {
    expect(productionAvailabilityLabel("completed")).toBe("Выполнен")
    expect(productionAvailabilityColor("completed")).toBe("success")
  })
})
