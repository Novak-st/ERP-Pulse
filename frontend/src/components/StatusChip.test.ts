import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

describe("StatusChip", () => {
  it("derives status presentation reactively from the value prop", () => {
    const source = readFileSync(join(process.cwd(), "src/components/StatusChip.vue"), "utf8")

    expect(source).toContain("computed")
    expect(source).toContain("const status = computed(() =>")
    expect(source).not.toContain("const status = statusMap[props.value]")
  })

  it("uses the agreed production status colors", () => {
    const source = readFileSync(join(process.cwd(), "src/components/StatusChip.vue"), "utf8")

    expect(source).toContain('new: { label: "\\u041d\\u043e\\u0432\\u044b\\u0439", color: "error" }')
    expect(source).toContain('in_work: { label: "\\u0412 \\u0440\\u0430\\u0431\\u043e\\u0442\\u0435", color: "info" }')
    expect(source).toContain('ready: { label: "\\u0413\\u043e\\u0442\\u043e\\u0432\\u043e", color: "success" }')
    expect(source).toContain('partially_shipped: { label: "\\u0427\\u0430\\u0441\\u0442\\u0438\\u0447\\u043d\\u043e \\u043e\\u0442\\u0433\\u0440\\u0443\\u0436\\u0435\\u043d\\u043e", color: "secondary" }')
    expect(source).toContain('shipped: { label: "\\u041e\\u0442\\u0433\\u0440\\u0443\\u0436\\u0435\\u043d\\u043e", color: "grey" }')
    expect(source).toContain('assigned: { label: "\\u041d\\u0430\\u0437\\u043d\\u0430\\u0447\\u0435\\u043d\\u043e", color: "error" }')
    expect(source).toContain('in_progress: { label: "\\u0412\\u044b\\u043f\\u043e\\u043b\\u043d\\u044f\\u0435\\u0442\\u0441\\u044f", color: "info" }')
    expect(source).not.toContain('assigned: { label: "\\u0412 \\u0440\\u0430\\u0431\\u043e\\u0442\\u0435"')
  })
})
