import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios"

import { clearAuthTokens, getRefreshToken, storeAuthTokens } from "./authSession"

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

export const http = axios.create({
  baseURL: "/api",
  headers: {
    "Content-Type": "application/json",
  },
})

export const refreshHttp = axios.create({
  baseURL: "/api",
  headers: {
    "Content-Type": "application/json",
  },
})

let refreshRequest: Promise<string> | null = null

export function setAuthToken(token: string) {
  if (token) {
    http.defaults.headers.common.Authorization = `Bearer ${token}`
    return
  }

  delete http.defaults.headers.common.Authorization
}

async function refreshAccessToken() {
  if (!refreshRequest) {
    const refresh = getRefreshToken()
    refreshRequest = refreshHttp
      .post<{ access: string }>("/auth/token/refresh/", { refresh })
      .then(({ data }) => {
        storeAuthTokens({ access: data.access })
        setAuthToken(data.access)
        return data.access
      })
      .finally(() => {
        refreshRequest = null
      })
  }

  return refreshRequest
}

http.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as RetryableRequestConfig | undefined
    const status = error.response?.status
    const requestUrl = originalRequest?.url ?? ""

    if (
      status !== 401 ||
      !originalRequest ||
      originalRequest._retry ||
      requestUrl.includes("/auth/token/")
    ) {
      return Promise.reject(error)
    }

    const refresh = getRefreshToken()
    if (!refresh) {
      clearAuthTokens()
      setAuthToken("")
      return Promise.reject(error)
    }

    try {
      const access = await refreshAccessToken()
      originalRequest._retry = true
      originalRequest.headers.Authorization = `Bearer ${access}`
      return http(originalRequest)
    } catch {
      clearAuthTokens()
      setAuthToken("")
      if (typeof window !== "undefined" && window.location.pathname !== "/login") {
        window.location.assign("/login")
      }
      return Promise.reject(error)
    }
  },
)
