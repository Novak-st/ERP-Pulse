import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

import {
  formatProductionPrintDate,
  formatProductionPrintMainDate,
  formatProductionPrintQuantity,
  productionPrintCompanyKey,
  productionPrintLogoForCompany,
} from "./productionOrderPrint"

describe("productionOrderPrint", () => {
  it("selects the IO Solar logo only for IO Solar orders", () => {
    expect(productionPrintLogoForCompany("ИО Солар")).toContain("io-solar-logo")
    expect(productionPrintLogoForCompany("ООО ИО Солар")).toContain("io-solar-logo")
    expect(productionPrintLogoForCompany("ИО Технолоджи")).toContain("io-tech-print-logo")
    expect(productionPrintLogoForCompany("ООО ИО Технолоджи")).toContain("io-tech-print-logo")
    expect(productionPrintLogoForCompany("")).toContain("io-tech-print-logo")
  })

  it("selects the print layout key from the order company", () => {
    expect(productionPrintCompanyKey("ИО Солар")).toBe("io-solar")
    expect(productionPrintCompanyKey("ООО ИО Солар")).toBe("io-solar")
    expect(productionPrintCompanyKey("ИО Технолоджи")).toBe("io-tech")
    expect(productionPrintCompanyKey("")).toBe("io-tech")
  })

  it("formats print dates from order fields", () => {
    expect(formatProductionPrintDate("2026-05-29T13:42:01.465Z")).toBe("29.05.2026")
    expect(formatProductionPrintMainDate("2026-06-19T00:00:00.000Z")).toBe("19.06.26")
    expect(formatProductionPrintDate(null)).toBe("")
    expect(formatProductionPrintMainDate(null)).toBe("")
  })

  it("formats production quantities without trailing decimal zeros", () => {
    expect(formatProductionPrintQuantity("30.000")).toBe("30")
    expect(formatProductionPrintQuantity("12.500")).toBe("12,5")
    expect(formatProductionPrintQuantity(null)).toBe("")
  })

  it("wires the print view route and detail action", () => {
    const router = readFileSync(join(process.cwd(), "src", "router", "index.ts"), "utf8")
    const detailView = readFileSync(join(process.cwd(), "src", "views", "dispatcher", "ProductionOrderDetailView.vue"), "utf8")

    expect(router).toContain("ProductionOrderPrintView")
    expect(router).toContain('path: "/dispatcher/production/:id/print"')
    expect(router).toContain('name: "dispatcher-production-print"')
    expect(detailView).toContain("printOrder")
    expect(detailView).toContain('mdi-printer-outline')
  })

  it("maps production order fields into the print template", () => {
    const printView = readFileSync(join(process.cwd(), "src", "views", "dispatcher", "ProductionOrderPrintView.vue"), "utf8")

    expect(printView).toContain("formatProductionPrintDate(order.value?.created_at")
    expect(printView).toContain("formatProductionPrintMainDate(order.value?.planned_finish_at")
    expect(printView).toContain("IoTechProductionOrderPrintLayout")
    expect(printView).toContain("IoSolarProductionOrderPrintLayout")
    expect(printView).toContain("productionPrintCompanyKey(order.value.company)")
    expect(printView).not.toContain("planned_start_at")
  })

  it("keeps IO Tech and IO Solar print layouts separate", () => {
    const ioTechLayout = readFileSync(join(process.cwd(), "src", "views", "dispatcher", "IoTechProductionOrderPrintLayout.vue"), "utf8")
    const ioSolarLayout = readFileSync(join(process.cwd(), "src", "views", "dispatcher", "IoSolarProductionOrderPrintLayout.vue"), "utf8")

    expect(ioTechLayout).toContain("production-print-page--io-tech")
    expect(ioTechLayout).toContain("order.responsible")
    expect(ioTechLayout).toContain("order.packaging")

    expect(ioSolarLayout).toContain("production-print-page--io-solar")
    expect(ioSolarLayout).toContain("production-print-watermark")
    expect(ioSolarLayout).toContain("ИО СОЛАР")
    expect(ioSolarLayout).toContain("production-print-main-date")
    expect(ioSolarLayout).toContain("production-print-logo-wrap")
  })

  it("keeps the IO Solar logo prominent and watermark inside the page", () => {
    const ioSolarLayout = readFileSync(join(process.cwd(), "src", "views", "dispatcher", "IoSolarProductionOrderPrintLayout.vue"), "utf8")

    expect(ioSolarLayout).toContain("grid-template-columns: 48mm 1fr 42mm")
    expect(ioSolarLayout).toContain("max-height: 22mm")
    expect(ioSolarLayout).toContain("max-width: 40mm")
    expect(ioSolarLayout).toContain("bottom: 62mm")
    expect(ioSolarLayout).toContain("font-size: 40mm")
    expect(ioSolarLayout).toContain("left: 8mm")
    expect(ioSolarLayout).toContain("transform-origin: center center")
    expect(ioSolarLayout).toContain("width: 185mm")
    expect(ioSolarLayout).not.toContain("left: -15mm")
    expect(ioSolarLayout).not.toContain("font-size: 52mm")
    expect(ioSolarLayout).not.toContain("transform-origin: left bottom")
  })
})
