import { describe, expect, it } from "vitest"
import { readFileSync } from "node:fs"
import { join } from "node:path"

describe("Vite dev server", () => {
  it("proxies API calls to the local Django backend", () => {
    const configPath = join(process.cwd(), "vite.config.ts")
    const config = readFileSync(configPath, "utf8")

    expect(config).toContain("proxy")
    expect(config).toContain("\"/api\"")
    expect(config).toContain("http://127.0.0.1:8010")
  })
})
