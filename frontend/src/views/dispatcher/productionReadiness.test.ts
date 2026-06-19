import { describe, expect, it } from "vitest"

import { getReadinessPresentation, getReadinessCounter } from "./productionReadiness"

describe("production readiness presentation", () => {
  it("maps readiness states to dot colors", () => {
    expect(getReadinessPresentation("empty").dotClass).toBe("readiness-dot--muted")
    expect(getReadinessPresentation("new").dotClass).toBe("readiness-dot--muted")
    expect(getReadinessPresentation("active").dotClass).toBe("readiness-dot--active")
    expect(getReadinessPresentation("mixed").dotClass).toBe("readiness-dot--mixed")
    expect(getReadinessPresentation("done").dotClass).toBe("readiness-dot--done")
  })

  it("formats done and total lines as a compact counter", () => {
    expect(getReadinessCounter({ done: 2, total: 3 })).toBe("2/3 ready")
    expect(getReadinessCounter({ done: 0, total: 0 })).toBe("0/0 ready")
  })
})
