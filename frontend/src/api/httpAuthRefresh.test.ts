import type { AxiosAdapter, AxiosError, AxiosResponse, InternalAxiosRequestConfig } from "axios"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { clearAuthTokens, storeAuthTokens } from "./authSession"
import { http, refreshHttp, setAuthToken } from "./http"

function response(config: InternalAxiosRequestConfig, status: number, data: unknown): AxiosResponse {
  return {
    config,
    data,
    headers: {},
    status,
    statusText: String(status),
  }
}

describe("http auth refresh", () => {
  const originalAdapter = http.defaults.adapter
  const originalRefreshAdapter = refreshHttp.defaults.adapter

  beforeEach(() => {
    clearAuthTokens()
    setAuthToken("")
  })

  afterEach(() => {
    http.defaults.adapter = originalAdapter
    refreshHttp.defaults.adapter = originalRefreshAdapter
    clearAuthTokens()
    setAuthToken("")
  })

  it("refreshes an expired access token and retries the original request", async () => {
    storeAuthTokens({ access: "expired-access", refresh: "valid-refresh" })
    setAuthToken("expired-access")
    const calls: Array<{ url?: string; authorization?: unknown }> = []

    refreshHttp.defaults.adapter = (async (config) => {
      calls.push({
        url: config.url,
        authorization: config.headers.Authorization,
      })

      return response(config, 200, { access: "fresh-access" })
    }) as AxiosAdapter

    http.defaults.adapter = (async (config) => {
      calls.push({
        url: config.url,
        authorization: config.headers.Authorization,
      })

      if (calls.filter((call) => call.url === "/warehouses/warehouses/").length === 1) {
        const error = new Error("Unauthorized") as AxiosError
        error.config = config
        error.response = response(config, 401, { detail: "token expired" })
        throw error
      }

      return response(config, 200, { count: 0, results: [] })
    }) as AxiosAdapter

    const result = await http.get("/warehouses/warehouses/")

    expect(result.status).toBe(200)
    expect(calls).toEqual([
      { url: "/warehouses/warehouses/", authorization: "Bearer expired-access" },
      { url: "/auth/token/refresh/", authorization: undefined },
      { url: "/warehouses/warehouses/", authorization: "Bearer fresh-access" },
    ])
    expect(localStorage.getItem("erp_pulse_access_token")).toBe("fresh-access")
  })
})
