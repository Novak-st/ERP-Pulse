import type { UserRole } from "@/api/auth"

export interface NavItem {
  title: string
  to: string
  icon: string
  module?: string
  role?: UserRole | UserRole[]
  group?: string
}

export const allNavItems: NavItem[] = [
  { title: "Рабочий стол", to: "/dispatcher", icon: "mdi-view-dashboard-outline", module: "production", group: "Обзор" },
  { title: "Мои задачи", to: "/employee", icon: "mdi-clipboard-account-outline", role: "employee", group: "Обзор" },
  { title: "Чаты", to: "/employee/chats", icon: "mdi-message-text-outline", module: "chats", group: "Обзор" },
  { title: "Производство", to: "/dispatcher/production", icon: "mdi-factory", module: "production", group: "Операции" },
  { title: "Работы", to: "/dispatcher/works", icon: "mdi-clipboard-list-outline", module: "production", group: "Операции" },
  { title: "Микроэлектроника", to: "/dispatcher/microelectronics", icon: "mdi-memory", module: "microelectronics", group: "Операции" },
  { title: "Закупки", to: "/employee/purchases", icon: "mdi-cart-arrow-down", module: "purchases", group: "Операции" },
  { title: "Ремонт", to: "/employee/repairs", icon: "mdi-tools", module: "repairs", group: "Операции" },
  { title: "Логистика", to: "/employee/logistics", icon: "mdi-truck-outline", module: "logistics", group: "Операции" },
  { title: "Приемки", to: "/dispatcher/receipts", icon: "mdi-tray-arrow-down", module: "receipts", group: "Склад" },
  { title: "Остатки", to: "/dispatcher/stock", icon: "mdi-clipboard-list-outline", module: "inventory", group: "Склад" },
  { title: "Склады", to: "/dispatcher/warehouses", icon: "mdi-warehouse", module: "warehouses", group: "Склад" },
  { title: "Номенклатура", to: "/dispatcher/nomenclature", icon: "mdi-shape-outline", module: "catalog", group: "Справочники" },
  { title: "Спецификации", to: "/dispatcher/specifications", icon: "mdi-file-tree-outline", module: "specifications", group: "Справочники" },
  { title: "Права доступа", to: "/dispatcher/users-access", icon: "mdi-account-key-outline", module: "users_access", group: "Администрирование" },
]

export const dispatcherNavItems = allNavItems
