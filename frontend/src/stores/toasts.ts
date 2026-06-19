import { defineStore } from "pinia"

export type ToastType = "success" | "error" | "info" | "warning"

export interface AppToast {
  id: number
  message: string
  type: ToastType
}

export const useToastStore = defineStore("toasts", {
  state: () => ({
    nextId: 1,
    items: [] as AppToast[],
  }),
  actions: {
    show(message: string, type: ToastType = "info") {
      const toast = { id: this.nextId, message, type }
      this.nextId += 1
      this.items.push(toast)
      window.setTimeout(() => this.dismiss(toast.id), 4200)
    },
    success(message: string) {
      this.show(message, "success")
    },
    error(message: string) {
      this.show(message, "error")
    },
    dismiss(id: number) {
      this.items = this.items.filter((toast) => toast.id !== id)
    },
  },
})
