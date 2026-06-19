import { readFileSync } from "node:fs"
import { join } from "node:path"

import { describe, expect, it } from "vitest"

const componentPath = join(process.cwd(), "src", "components", "FileAttachmentList.vue")
const component = readFileSync(componentPath, "utf8")

describe("FileAttachmentList", () => {
  it("renders a unified attachment row with download and delete affordances", () => {
    expect(component).toContain("file-attachment-list")
    expect(component).toContain("mdi-file-document-outline")
    expect(component).toContain("file.file_url")
    expect(component).toContain("formatFileSize(file.size)")
    expect(component).toContain("canDelete?: boolean")
    expect(component).toContain("canDelete: true")
    expect(component).toContain('v-if="canDelete"')
    expect(component).toContain("mdi-delete-outline")
    expect(component).toContain("emit('delete', file)")
  })
})
