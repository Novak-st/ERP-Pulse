import { readdirSync, readFileSync, statSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const cssPath = join(process.cwd(), "src", "styles", "main.css")
const css = readFileSync(cssPath, "utf8")
const srcPath = join(process.cwd(), "src")
const sharedTokenizedUiFiles = [
  join(process.cwd(), "src", "layouts", "WorkspaceLayout.vue"),
  join(process.cwd(), "src", "components", "FileAttachmentList.vue"),
  join(process.cwd(), "src", "components", "ObjectDiscussion.vue"),
  join(process.cwd(), "src", "components", "BusinessEventHistoryList.vue"),
  join(process.cwd(), "src", "components", "InventoryMovementHistoryList.vue"),
  join(process.cwd(), "src", "components", "ProductionOrderHistoryList.vue"),
]

function sourceFiles(directory: string): string[] {
  return readdirSync(directory).flatMap((entry) => {
    const path = join(directory, entry)
    return statSync(path).isDirectory() ? sourceFiles(path) : [path]
  })
}

describe("workspace page layout", () => {
  it("prefers the San Francisco family before cross-platform fallbacks", () => {
    expect(css).toContain('font-family: "SF Pro Text", "SF Pro Display", -apple-system, BlinkMacSystemFont, Inter, system-ui, Roboto, "Segoe UI", Arial, sans-serif')
  })

  it("lets workspace content use the full page width", () => {
    const pageWrapRule = css.match(/\.page-wrap\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""

    expect(pageWrapRule).toContain("width: calc(100% - 32px)")
    expect(pageWrapRule).not.toContain("1180px")
  })

  it("keeps table action buttons on one line without resizing them", () => {
    const tableActionsRule = css.match(/\.table-actions\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""

    expect(tableActionsRule).toContain("white-space: nowrap")
    expect(tableActionsRule).not.toContain("font-size")
    expect(tableActionsRule).not.toContain("transform")
    expect(tableActionsRule).not.toContain("scale")
  })

  it("defines operational KPI cards with icon and state accents without footer deltas", () => {
    const operationalRule = css.match(/\.metric-card--operational\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""

    expect(css).toContain(".metric-card--operational")
    expect(operationalRule).toContain("background: var(--erp-surface) !important")
    expect(operationalRule).toContain("border: 1px solid var(--erp-border) !important")
    expect(operationalRule).toContain("box-shadow: var(--erp-shadow-xs) !important")
    expect(operationalRule).toContain("overflow: hidden")
    expect(css).toContain(".metric-card__top")
    expect(css).toContain(".metric-card__icon")
    expect(css).not.toContain(".metric-card__detail")
    expect(css).not.toContain(".metric-card__delta")
    expect(css).toContain(".metric-card--danger")
    expect(css).toContain(".metric-card--warning")
    expect(css).toContain(".metric-card--success")
  })

  it("defines semantic tokens for recurring UI colors", () => {
    expect(css).toContain("--erp-text-strong: #101828")
    expect(css).toContain("--erp-text-soft: #344054")
    expect(css).toContain("--erp-text-muted: #667085")
    expect(css).toContain("--erp-surface-muted: #f8fafc")
    expect(css).toContain("--erp-border-muted: #eaecf0")
    expect(css).toContain("--erp-shadow-brand:")
    expect(css).toContain("--erp-shadow-drawer:")
  })

  it("defines dark theme semantic tokens from the approved palette", () => {
    expect(css).toContain(':root[data-erp-theme="dark"]')
    expect(css).toContain("color-scheme: dark")
    expect(css).toContain("--erp-background: #1e1e1e")
    expect(css).toContain("--erp-surface: #262626")
    expect(css).toContain("--erp-text: #e7e7e7")
    expect(css).toContain("--erp-foreground: var(--erp-text)")
  })

  it("keeps shared UI surfaces on semantic color tokens", () => {
    const hardcodedColorPattern = /#[0-9a-fA-F]{3,8}|rgba?\((?!var\(--v-theme-)/
    const offenders = sharedTokenizedUiFiles
      .flatMap((path) =>
        readFileSync(path, "utf8")
          .split(/\r?\n/)
          .map((line, index) => ({ line, lineNumber: index + 1, path }))
          .filter(({ line }) => hardcodedColorPattern.test(line))
          .map(({ line, lineNumber, path }) => `${path.replace(process.cwd() + "\\", "").replace(/\\/g, "/")}:${lineNumber}: ${line.trim()}`),
      )

    expect(offenders).toEqual([])
  })

  it("defines KPI-style board column headers without table header overrides", () => {
    const headerRule = css.match(/\.board-column-header--operational\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""
    const counterRule = css.match(/\.board-column-header--operational > strong\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""

    expect(css).toContain(".board-column-header--operational")
    expect(headerRule).toContain("background: var(--erp-surface) !important")
    expect(headerRule).toContain("border: 1px solid var(--erp-border) !important")
    expect(headerRule).toContain("border-bottom: 2px solid var(--erp-brand) !important")
    expect(headerRule).toContain("border-radius: 7px")
    expect(counterRule).toContain("font-weight: 500")
    expect(css).not.toContain(".dashboard-table-headers")
  })

  it("defines compact fieldset-style drawer information fields", () => {
    const fieldRule = css.match(/\.drawer-info-grid > div,\s*\n\.drawer-info-field\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""
    const labelRule = css.match(/\.drawer-info-grid > div > span,\s*\n\.drawer-info-field > span\s*\{(?<body>[^}]*)\}/)?.groups?.body ?? ""

    expect(css).toContain(".drawer-info-grid")
    expect(fieldRule).toContain("border: 1px solid var(--erp-border)")
    expect(fieldRule).toContain("border-radius: 6px")
    expect(labelRule).toContain("position: absolute")
    expect(labelRule).toContain("top: -7px")
    expect(css).toContain(".drawer-danger-zone")
  })

  it("removes the hidden drawer offset when tablet navigation moves to the top", () => {
    const tabletMediaRule = css.match(/@media \(max-width: 860px\)\s*\{(?<body>[\s\S]*?)\n\}/)?.groups?.body ?? ""

    expect(tabletMediaRule).toContain(".workspace-main .v-main")
    expect(tabletMediaRule).toContain("--v-layout-left: 0px")
  })

  it("does not render page subtitles or page header eyebrows", () => {
    const combinedSource = sourceFiles(srcPath)
      .filter((path) => /\.(vue|css)$/.test(path))
      .map((path) => readFileSync(path, "utf8"))
      .join("\n")
    const pageHeaderTags = combinedSource.match(/<PageHeader[\s\S]*?>/g)?.join("\n") ?? ""

    expect(combinedSource).not.toContain("page-subtitle")
    expect(combinedSource).not.toContain("page-header__eyebrow")
    expect(pageHeaderTags).not.toContain("eyebrow=")
    expect(pageHeaderTags).not.toContain("subtitle=")
  })
})
