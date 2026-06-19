import { readdirSync, readFileSync, statSync } from "node:fs"
import { join, relative } from "node:path"
import { describe, expect, it } from "vitest"

const viewsRoot = join(process.cwd(), "src", "views")

function vueFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((entry) => {
    const path = join(dir, entry)
    if (statSync(path).isDirectory()) return vueFiles(path)
    return path.endsWith(".vue") ? [path] : []
  })
}

function autocompleteTags(source: string) {
  return source.match(/<v-autocomplete\b[\s\S]*?(?:\/>|>)/g) ?? []
}

function zeroBackedFieldNames(source: string) {
  return new Set([...source.matchAll(/\b([A-Za-z_$][\w$]*)\s*:\s*0(?:[,}\n\r])/g)].map((match) => match[1]))
}

function modelExpression(tag: string) {
  return tag.match(/\bv-model(?:\.[\w-]+)?="([^"]+)"/)?.[1] ?? null
}

function modelValueExpression(tag: string) {
  return tag.match(/:model-value="([^"]+)"/)?.[1] ?? null
}

function fieldName(expression: string) {
  const parts = expression.trim().split(".")
  return parts[parts.length - 1]
}

function isZeroBacked(expression: string, fields: Set<string>) {
  return fields.has(fieldName(expression))
}

describe("autocomplete zero-id display guard", () => {
  it("does not bind zero-backed numeric ids directly to v-autocomplete", () => {
    const violations: string[] = []

    for (const file of vueFiles(viewsRoot)) {
      const source = readFileSync(file, "utf8")
      const zeroFields = zeroBackedFieldNames(source)
      if (zeroFields.size === 0) continue

      for (const tag of autocompleteTags(source)) {
        const model = modelExpression(tag)
        if (model && isZeroBacked(model, zeroFields)) {
          violations.push(
            `${relative(process.cwd(), file)} uses v-model="${model}" on a zero-backed autocomplete; use emptyNumberToNull(...) with @update:model-value.`,
          )
        }

        const modelValue = modelValueExpression(tag)
        if (modelValue && isZeroBacked(modelValue, zeroFields) && !modelValue.includes("emptyNumberToNull(")) {
          violations.push(
            `${relative(process.cwd(), file)} uses :model-value="${modelValue}" on a zero-backed autocomplete without emptyNumberToNull(...).`,
          )
        }
      }
    }

    expect(violations).toEqual([])
  })
})
