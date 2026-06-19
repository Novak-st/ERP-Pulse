import { describe, expect, it, vi } from "vitest"

import { emptyNumberToNull, numberOrNull, numberOrZero, selectInputText } from "./formInputs"

describe("form input helpers", () => {
  it("selects focused input text so numeric defaults can be overwritten", () => {
    const select = vi.fn()
    selectInputText({ target: { select } } as unknown as FocusEvent)

    expect(select).toHaveBeenCalledOnce()
  })

  it("ignores focus events from non-selectable targets", () => {
    expect(() => selectInputText({ target: {} } as unknown as FocusEvent)).not.toThrow()
  })

  it("maps zero numeric select values to an empty visible value", () => {
    expect(emptyNumberToNull(0)).toBeNull()
    expect(emptyNumberToNull(null)).toBeNull()
    expect(emptyNumberToNull(12)).toBe(12)
  })

  it("maps cleared numeric select values back to payload zero", () => {
    expect(numberOrZero(null)).toBe(0)
    expect(numberOrZero("")).toBe(0)
    expect(numberOrZero(12)).toBe(12)
    expect(numberOrZero("12")).toBe(12)
  })

  it("maps optional numeric input values to nullable numbers", () => {
    expect(numberOrNull(null)).toBeNull()
    expect(numberOrNull("")).toBeNull()
    expect(numberOrNull("25")).toBe(25)
    expect(numberOrNull(25)).toBe(25)
  })
})
