import { defineStore } from "pinia"

import { getAccessRequest, type EffectiveAccess } from "@/api/access"
import { currentUserRequest, loginRequest, type CurrentUser } from "@/api/auth"
import {
  ACCESS_TOKEN_KEY,
  REFRESH_TOKEN_KEY,
  clearAuthTokens,
  storeAuthTokens,
} from "@/api/authSession"
import { setAuthToken } from "@/api/http"
import { userDisplayName } from "@/utils/users"

interface AuthState {
  accessToken: string
  refreshToken: string
  currentUser: CurrentUser | null
  access: EffectiveAccess
  isLoading: boolean
}

export const useAuthStore = defineStore("auth", {
  state: (): AuthState => ({
    accessToken: localStorage.getItem(ACCESS_TOKEN_KEY) ?? "",
    refreshToken: localStorage.getItem(REFRESH_TOKEN_KEY) ?? "",
    currentUser: null,
    access: {},
    isLoading: false,
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.accessToken && state.currentUser),
    moduleAccess: (state) => state.currentUser?.access ?? state.access,
    userDisplayName: (state) =>
      userDisplayName(state.currentUser, "Пользователь"),
  },
  actions: {
    async loadEffectiveAccess() {
      const access = this.currentUser?.access ?? await getAccessRequest()
      this.access = access
      if (this.currentUser) {
        this.currentUser = { ...this.currentUser, access }
      }
    },
    async initialize() {
      if (!this.accessToken || this.currentUser) return

      setAuthToken(this.accessToken)
      try {
        this.currentUser = await currentUserRequest()
        await this.loadEffectiveAccess()
      } catch {
        this.logout()
      }
    },
    async login(username: string, password: string) {
      this.isLoading = true
      try {
        const token = await loginRequest(username, password)
        this.accessToken = token.access
        this.refreshToken = token.refresh
        storeAuthTokens(token)
        setAuthToken(token.access)
        this.currentUser = await currentUserRequest()
        try {
          await this.loadEffectiveAccess()
        } catch (error) {
          this.logout()
          throw error
        }
      } finally {
        this.isLoading = false
      }
    },
    logout() {
      this.accessToken = ""
      this.refreshToken = ""
      this.currentUser = null
      this.access = {}
      clearAuthTokens()
      setAuthToken("")
    },
  },
})
