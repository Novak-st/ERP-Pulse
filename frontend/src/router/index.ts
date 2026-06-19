import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router"

import { useAuthStore } from "@/stores/auth"
import ChatsView from "@/views/ChatsView.vue"
import ProfileView from "@/views/ProfileView.vue"
import DispatcherDashboardView from "@/views/dispatcher/DashboardView.vue"
import ItemCatalogView from "@/views/dispatcher/ItemCatalogView.vue"
import LogisticsTasksView from "@/views/dispatcher/LogisticsTasksView.vue"
import MicroelectronicsView from "@/views/dispatcher/MicroelectronicsView.vue"
import ProductionOrderCreateView from "@/views/dispatcher/ProductionOrderCreateView.vue"
import ProductionOrderDetailView from "@/views/dispatcher/ProductionOrderDetailView.vue"
import ProductionOrderPrintView from "@/views/dispatcher/ProductionOrderPrintView.vue"
import ProductionOrdersView from "@/views/dispatcher/ProductionOrdersView.vue"
import PurchaseBoardView from "@/views/dispatcher/PurchaseBoardView.vue"
import ReceiptsView from "@/views/dispatcher/ReceiptsView.vue"
import RepairRequestsView from "@/views/dispatcher/RepairRequestsView.vue"
import SpecificationsView from "@/views/dispatcher/SpecificationsView.vue"
import StockView from "@/views/dispatcher/StockView.vue"
import UserAccessView from "@/views/dispatcher/UserAccessView.vue"
import WarehousesView from "@/views/dispatcher/WarehousesView.vue"
import WorksView from "@/views/dispatcher/WorksView.vue"
import MicroelectronicsQueueView from "@/views/employee/MicroelectronicsQueueView.vue"
import EmployeeTasksView from "@/views/employee/MyTasksView.vue"
import LoginView from "@/views/auth/LoginView.vue"
import WorkspaceLayout from "@/layouts/WorkspaceLayout.vue"

import { canViewModule, moduleHomePath } from "./access"
import { hasRequiredRole } from "./roles"

const routes: RouteRecordRaw[] = [
  {
    path: "/",
    redirect: "/login",
  },
  {
    path: "/login",
    name: "login",
    component: LoginView,
  },
  {
    path: "/profile",
    component: WorkspaceLayout,
    children: [
      {
        path: "",
        name: "profile",
        component: ProfileView,
      },
    ],
  },
  {
    path: "/dispatcher/production/:id/print",
    name: "dispatcher-production-print",
    component: ProductionOrderPrintView,
    meta: { module: "production" },
  },
  {
    path: "/dispatcher",
    component: WorkspaceLayout,
    meta: { role: "dispatcher" },
    children: [
      {
        path: "",
        name: "dispatcher-dashboard",
        component: DispatcherDashboardView,
        meta: { module: "production" },
      },
      {
        path: "chats",
        name: "dispatcher-chats",
        component: ChatsView,
        meta: { module: "chats" },
      },
      {
        path: "nomenclature",
        name: "dispatcher-nomenclature",
        component: ItemCatalogView,
        meta: { itemType: "all", module: "catalog" },
      },
      {
        path: "materials",
        name: "dispatcher-materials",
        component: ItemCatalogView,
        meta: { itemType: "material", module: "catalog" },
      },
      {
        path: "products",
        name: "dispatcher-products",
        component: ItemCatalogView,
        meta: { itemType: "product", module: "catalog" },
      },
      {
        path: "specifications",
        name: "dispatcher-specifications",
        component: SpecificationsView,
        meta: { module: "specifications" },
      },
      {
        path: "production",
        name: "dispatcher-production",
        component: ProductionOrdersView,
        meta: { module: "production" },
      },
      {
        path: "works",
        name: "dispatcher-works",
        component: WorksView,
        meta: { module: "production" },
      },
      {
        path: "microelectronics",
        name: "dispatcher-microelectronics",
        component: MicroelectronicsView,
        meta: { module: "microelectronics", role: ["dispatcher", "employee"] },
      },
      {
        path: "production/new",
        name: "dispatcher-production-new",
        component: ProductionOrderCreateView,
        meta: { module: "production" },
      },
      {
        path: "production/:id/edit",
        name: "dispatcher-production-edit",
        component: ProductionOrderCreateView,
        meta: { module: "production" },
      },
      {
        path: "production/:id",
        name: "dispatcher-production-detail",
        component: ProductionOrderDetailView,
        meta: { module: "production" },
      },
      {
        path: "purchases",
        name: "dispatcher-purchases",
        component: PurchaseBoardView,
        meta: { module: "purchases" },
      },
      {
        path: "repairs",
        name: "dispatcher-repairs",
        component: RepairRequestsView,
        meta: { module: "repairs" },
      },
      {
        path: "logistics",
        name: "dispatcher-logistics",
        component: LogisticsTasksView,
        meta: { module: "logistics" },
      },
      {
        path: "warehouses",
        name: "dispatcher-warehouses",
        component: WarehousesView,
        meta: { module: "warehouses" },
      },
      {
        path: "stock",
        name: "dispatcher-stock",
        component: StockView,
        meta: { module: "inventory" },
      },
      {
        path: "receipts",
        name: "dispatcher-receipts",
        component: ReceiptsView,
        meta: { module: "receipts" },
      },
      {
        path: "users-access",
        name: "dispatcher-users-access",
        component: UserAccessView,
        meta: { module: "users_access" },
      },
    ],
  },
  {
    path: "/employee",
    component: WorkspaceLayout,
    meta: { role: "employee" },
    children: [
      {
        path: "",
        name: "employee-tasks",
        component: EmployeeTasksView,
      },
      {
        path: "chats",
        name: "employee-chats",
        component: ChatsView,
        meta: { module: "chats", role: ["dispatcher", "employee"] },
      },
      {
        path: "microelectronics",
        name: "employee-microelectronics",
        component: MicroelectronicsQueueView,
        meta: { module: "microelectronics" },
      },
      {
        path: "purchases",
        name: "employee-purchases",
        component: PurchaseBoardView,
        meta: { module: "purchases", role: ["dispatcher", "employee", "purchaser"] },
      },
      {
        path: "logistics",
        name: "employee-logistics",
        component: LogisticsTasksView,
        meta: { module: "logistics", role: ["dispatcher", "employee", "logistics"] },
      },
      {
        path: "repairs",
        name: "employee-repairs",
        component: RepairRequestsView,
        meta: { module: "repairs", role: ["dispatcher", "employee", "sales"] },
      },
    ],
  },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.initialize()

  if (to.name === "login") {
    return auth.currentUser ? moduleHomePath(auth.moduleAccess, auth.currentUser.roles ?? auth.currentUser.role) : true
  }

  if (!auth.currentUser) {
    return { name: "login" }
  }

  const requiredModule = typeof to.meta.module === "string" ? to.meta.module : ""
  if (requiredModule && !canViewModule(auth.moduleAccess, requiredModule)) {
    return moduleHomePath(auth.moduleAccess, auth.currentUser.roles ?? auth.currentUser.role)
  }
  if (requiredModule) return true

  if (!hasRequiredRole(auth.currentUser.roles ?? auth.currentUser.role, to.meta.role)) {
    return moduleHomePath(auth.moduleAccess, auth.currentUser.roles ?? auth.currentUser.role)
  }

  return true
})
