# WAL

## Update 2026-06-10: repair diagnostics act DOCX

- Added DOCX diagnostics act generation for repair requests.
- The generated act is saved as a request-level `FileAttachment` and appears in the repair drawer `Файлы` tab.
- Added repair history event `diagnostics_act_generated`.
- Added frontend repair API helper and drawer action `Акт диагностики`.
- Fresh verification:
  - `py -3 manage.py test apps.repairs.tests`: 40 tests passed;
  - `py -3 manage.py makemigrations --check --dry-run`: no changes detected;
  - `npm test -- repairs.test.ts RepairRequestsView.test.ts`: 13 tests passed;
  - `npm run build`: passed with the existing Vite chunk-size warning.

## Update 2026-06-09: repair module

- Adjusted repair request intake:
  - added manual non-unique `display_number` for the visible repair request number;
  - kept internal auto `RR-*` numbers in the database/API;
  - changed the create dialog to add multiple product lines;
  - removed model and serial number inputs from the repair intake UI;
  - repair quantity fields now select their current value on focus.
- Added `sales` as a supported user role for repair customer decisions and pickup communication.
- Added the repair domain:
  - numbered repair requests with multiple equipment lines;
  - line-level diagnostics, warranty status, failure reason, and customer decision;
  - repair tasks assigned to regular `employee` users;
  - repair task executions and repair request events.
- Added repair workflow API under `/api/repairs/`:
  - request CRUD and events;
  - line diagnostics and sales decision actions;
  - repair task list, current-user task list, and status action.
- Added `repair_request` object discussions:
  - participants include dispatchers, creator/acceptor, sales assignee, and assigned repair employees;
  - repair UI and employee repair rows use unread counts.
- Added dispatcher repair UI using the chosen logistics-style option:
  - table/list with search, status filter, pagination, and right drawer;
  - request creation dialog;
  - drawer tabs for information, equipment, tasks, files, history, and chat.
- Employee task table now combines production and repair tasks in one list with a `Тип` column.
- Fresh verification:
  - `py -3 manage.py test apps.repairs.tests apps.messaging.tests.MessagingApiTests`: 50 tests passed;
  - `py -3 manage.py makemigrations --check --dry-run`: no changes detected;
  - `npm test -- repairs.test.ts RepairRequestsView.test.ts MyTasksView.test.ts messaging.test.ts roles.test.ts`: 33 tests passed;
  - `npm test -- dispatcherRoutes.test.ts -t "routes sales users"`: 1 test passed, 1 unrelated test skipped;
  - frontend build passed with the existing Vite chunk-size warning.

## Update 2026-06-08: logistics task cards, tags, files, and discussions

- Expanded logistics tasks from a simple list into a drawer-based task card:
  - row click opens the task drawer;
  - drawer tabs: information, history, chat;
  - edit is available from the drawer and from the row `...` menu;
  - row-level edit icon was removed in favor of the `...` action menu.
- Added logistics task tags:
  - task payload/API includes `tag`;
  - frontend uses the same active `PurchaseTag` dictionary as purchases;
  - tag chips use purchase tag colors.
- Added duplicate-title handling for logistics task creation:
  - if `Яхрома` already exists, the next created task becomes `Яхрома (2)`, then `Яхрома (3)`, etc.
- Improved logistics table display and status flow:
  - table and drawer show user display names (`full_name` fallback to username) instead of raw logins;
  - delete action in the `...` menu is marked with error styling;
  - status actions are text buttons `В работу` and `Готово`;
  - delivered tasks can be moved back to `in_work`.
- Added logistics task history:
  - new `LogisticsTaskEvent` model;
  - `/api/logistics/tasks/{id}/events/` endpoint;
  - create/update/status-change events are recorded.
- Added logistics task files:
  - `/api/logistics/tasks/{id}/files/` endpoint reuses shared `FileAttachment`;
  - drawer can list and upload task files;
  - create/edit dialog can attach files immediately after saving the task.
- Added logistics object discussion:
  - `logistics_task` is a supported messaging target type;
  - logistics drawer chat uses shared `ObjectDiscussion`;
  - logistics list polls unread counts and clears the current task badge when chat is open.
- Fresh verification:
  - backend logistics suite passed: 11 tests;
  - logistics view targeted source tests passed: 6 tests;
  - API list-page targeted tests passed: 14 tests;
  - `py -3 manage.py makemigrations --check --dry-run`: no changes detected;
  - frontend build passed with the existing Vite chunk-size warning.

## Update 2026-06-08: production order discussions

- Added `production_order` as a supported messaging object-room target.
- Production order discussions can now be opened from the dispatcher production order card through the shared `ObjectDiscussion` component.
- The production order card chat entry shows the object-room unread count in the toolbar and refreshes it while the drawer is closed.
- Production and purchase object discussions now mount `ObjectDiscussion` lazily only after the user opens the chat, so empty object rooms are not created by simply viewing an order or purchase request.
- Purchase request details now expose discussion through a `Чат` drawer tab with an unread badge.
- Purchase request cards on the board show unread discussion counts so new messages are visible before opening a request.
- Employee and dispatcher production task rows now use the former notes/comment icon as a `production_task` chat entry with unread badges.
- Task notes UI was removed from employee task rows and from the dispatcher task comment dialog; discussion should happen through the task chat.
- Production task object-room titles now use the readable task label `Задание для <production order number>` instead of Django's technical `ProductionTask object (...)` string.
- Main chats and embedded object discussions send messages on `Ctrl+Enter`; plain `Enter` stays available for new lines in the textarea.
- Added the project rule that every new embedded chat entry point must include an unread-message indicator.
- Production order object-room access:
  - dispatchers can access the room;
  - the order author can access the room;
  - employees assigned to tasks on the order can access the room.
- New production order object rooms include active dispatchers, the order author, and assigned task employees as participants.
- Fresh verification:
  - backend messaging suite passed: 26 tests;
  - production order detail targeted tests passed: 39 tests after adding the toolbar unread badge;
  - employee task and production order detail targeted tests passed: 43 tests after replacing task notes with task chats;
  - purchase board targeted tests passed: 14 tests after adding the lazy chat tab and card unread badges;
  - chat shortcut targeted tests passed: `ChatsView` 7 tests and `ObjectDiscussion` 5 tests;
  - frontend build passed with the existing Vite chunk-size warning.

## Update 2026-06-08: documentation refresh for current code state

- Refreshed `SPEC.md` from the old 2026-05-27 production-only snapshot to the current code shape.
- Documented the multi-role access layer:
  - `UserRole`;
  - roles `dispatcher`, `employee`, `purchaser`, `logistics`;
  - role helper methods and employee-profile sync.
- Documented the purchasing module now present in code:
  - purchase board workflow;
  - `PurchaseRequest`, `PurchaseRequestLine`, `PurchaseTag`, `PurchaseRequestEvent`;
  - partial receipt flow through dispatcher-only `confirm_receipt`;
  - purchase files and event history;
  - inventory movement traceability through `purchase_request_line`.
- Documented the logistics module:
  - `LogisticsTask`;
  - statuses `assigned`, `in_work`, `delivered`;
  - overdue detection;
  - optional one-to-one purchase request link.
- Documented the shared messaging module:
  - `ChatRoom`, `ChatParticipant`, `ChatMessage`;
  - direct, group, and object-bound rooms;
  - unread counters, read state, file attachments, and supported target types.
- Documented the frontend additions now visible in code:
  - dispatcher nav entries for chats, purchases, and logistics;
  - `PurchaseBoardView`;
  - `LogisticsTasksView`;
  - `ChatsView`;
  - shared `ObjectDiscussion`.
- Verification for this documentation-only update:
  - read current backend models/routes for accounts, purchasing, logistics, messaging, and inventory movement links;
  - read current frontend nav/routes/views/API helpers for purchases, logistics, chats, and object discussions;
  - no backend/frontend runtime tests were run because no runtime code changed.

## Update 2026-05-27: production stability, materials, tasks, and fast list

- Fixed the production page and order creation regressions after material-line changes:
  - normalized the `ГП` warehouse code in production/inventory tests and seed data;
  - allowed material order lines without specifications;
  - fixed the production order create form so selected products/specifications stay visible and line fields do not fall back to `0`.
- Material lines now participate in production availability and reservation flows:
  - direct material from an order appears in assembly components;
  - material availability/reservation uses the main `ОСН` warehouse;
  - status-change preview shows material reservation effects.
- Improved production tasks:
  - tasks are ordered by production line number, then route step;
  - dispatcher can cancel a task from the order page;
  - cancelled tasks can be restored back to work.
- Improved production list performance:
  - list API now uses a lightweight order summary without `lines` or full availability recalculation;
  - order detail keeps the full serializer and exact availability analysis;
  - availability analysis is cached within one serializer response;
  - orders now store the last availability snapshot: `availability_status` and `availability_checked_at`;
  - running `Анализ` saves the snapshot, and editing order lines resets it to `not_checked`.
- Added `AGENTS.md` with the agreed test-scope preference: small UI changes get no long suites, workflow/API/stock changes get targeted tests, full suites are reserved for risky work or pre-commit checks.
- Fresh checks:
  - targeted backend production API tests passed: 5 tests
  - backend affected app suite passed: 112 tests
  - targeted frontend production detail tests passed: 15 tests
  - frontend build passed with the existing Vite chunk-size warning
  - production list local query check: 15 orders in 4 SQL queries

## Update 2026-05-27: documentation refresh and next stage

- Refreshed `SPEC.md` to match the current `main` state after merging `sub-production-work-orders`.
- Marked the sub-production implementation plan as completed/merged so its unchecked historical steps are not mistaken for active work.
- Current completed functional layer: status-driven production orders, reversible stock workflow, grouped stock history, manufacturable-shortage sub-production, routed specifications, dispatcher task assignment, and employee task execution history.
- Recommended next functional stage: production operation execution model.
- Goal of the next stage: promote route-step tasks into explicit operation instances per production order line, with operation dependencies, parallel employee execution, plan/fact time and quantity, and a dispatcher operation board.
- Rationale: order/status/stock workflow is now coherent; the next bottleneck is realistic shop-floor execution inside each production line.

## Update 2026-05-20 evening: end-to-end flow seed started

- Added backend command `py -3 backend\manage.py seed_demo_production_flow`.
- The command is idempotent and creates demo BOMs, routing steps, operations, 3 employee users, and 3 production orders from existing imported products/material stock.
- Local demo seed has been run successfully on `backend/db.sqlite3`.
- Frontend workspace `.page-wrap` now uses the full page width with small responsive gutters instead of the previous 1180px cap.
- Fresh checks: backend suite `59 tests OK`, frontend suite `6 tests OK`, `npm run build` OK, `py -3 backend\manage.py check` OK.

## Update 2026-05-20 evening: materials list controls

- Root cause of the 50-row materials/products limit: DRF global pagination returned 50 rows and frontend `listItems` only consumed `results`.
- Added `apps.common.pagination.StandardPageNumberPagination` with `page_size` query support capped at 100.
- Added paginated catalog API client `listItemsPage(...)`.
- Materials page now uses server-backed pagination, page size 25/50/100, search, category filter, and sorting. Unit filter was intentionally skipped.
- Fresh checks: backend suite `60 tests OK`, frontend suite `9 tests OK`, `npm run build` OK, `py -3 backend\manage.py check` OK.

## Update 2026-05-20 evening: list controls expanded

- Added reusable backend `apps.common.filters.CyrillicSearchFilter` and made it the default DRF search backend.
- Products now use the same server-backed pagination/search/category/sort controls as Materials.
- Production Orders now use server-backed pagination, page size, search, status filter, and sorting.
- Specifications now use server-backed pagination, page size, search, active filter, and sorting.
- Warehouses now use server-backed pagination, page size, search, and sorting.
- Fresh checks: backend suite `62 tests OK`, frontend suite `13 tests OK`, `npm run build` OK, `py -3 backend\manage.py check` OK.

## Update 2026-05-20: фактическое состояние MVP

Рабочая ветка: `feat/mini-erp-mvp`.

Последние зафиксированные этапы:

- `ad727a3 feat: expose mini erp rest api` - REST API поверх backend service layer.
- `0b361e8 feat: scaffold role based frontend` - frontend shell, login, роли dispatcher/employee.
- `49449ff fix: proxy frontend api requests to backend` - Vite proxy `/api` на Django backend.
- `1e42037 feat: add catalog bom and warehouse crud` - frontend CRUD для материалов, продуктов, спецификаций, складов, остатков и приходов.
- `c00d8d8 feat: register erp models in django admin` - Django admin для доменных моделей.
- `09b8f54 feat: add production order workspace` - рабочее место производственного заказа во frontend.

Текущие локальные URL:

- Frontend: `http://127.0.0.1:5174/`
- Backend API/admin: `http://127.0.0.1:8010/`
- Django admin: `http://127.0.0.1:8010/admin/`

Локальный пользователь для frontend/admin:

- логин: `admin`
- пароль: `admin`
- роль: `dispatcher`

Что уже реализовано во frontend:

- авторизация и ролевой редирект;
- рабочий контур диспетчера;
- справочники материалов и продуктов;
- спецификации/BOM;
- склады;
- остатки;
- ручной приход;
- список производственных заказов;
- карточка производственного заказа;
- строки заказа;
- анализ обеспеченности;
- генерация заданий;
- списание материалов по строке заказа;
- прием выпуска готовой продукции;
- базовый кабинет сотрудника со списком своих задач.

Что уже реализовано в Django admin:

- пользователи и профили сотрудников;
- номенклатура, категории, единицы измерения;
- спецификации и строки спецификаций;
- склады;
- остатки, движения, резервы;
- операции и маршрутные шаги;
- производственные заказы и строки;
- производственные задания и выполнения.

Импорт стартовых данных:

- источник: `docs/data_first/`
- файлы:
  - `catalog_itemcategory.csv`
  - `catalog_item.csv`
  - `inventory_stockbalance.csv`
  - `inventory_inventorymovement.csv`
- команда: `py -3 backend\manage.py import_initial_csv --source ..\..\docs\data_first`
- импортировано в локальную SQLite:
  - 34 категории;
  - 4 единицы измерения;
  - 435 позиций номенклатуры;
  - 3 склада;
  - 381 остаток.

Важно: исторические складские движения из `inventory_inventorymovement.csv` пока не импортируются в учетную историю, потому что текущая MVP-модель `InventoryMovement` проще старой ERP-модели и не хранит раздельные склады `from/to`, документ-основание и типы `transfer/adjustment` в полном виде. Файл оставлен как источник для следующего расширения складской трассировки.

Последние проверки:

- backend suite: `58 tests OK`;
- frontend suite: `5 tests OK`;
- `npm run build` OK;
- `py -3 backend\manage.py check` OK.

## Следующий крупный этап: сквозной производственный контур

Цель этапа: превратить текущие CRUD и карточку заказа в проверяемый сценарий "от заказа до выполнения сотрудником и складской трассировки".

Состав этапа:

1. Demo/seed-данные для полного сценария:
   - выбрать 2-3 продукта из импортированной номенклатуры;
   - создать BOM для этих продуктов;
   - создать операции и маршрутные шаги;
   - создать сотрудников-исполнителей;
   - создать 2-3 производственных заказа с реалистичными строками.

2. Диспетчерская доска заданий:
   - список всех производственных задач;
   - фильтры по заказу, статусу, операции, исполнителю;
   - назначение исполнителя;
   - изменение приоритета и статуса;
   - переход в заказ из задачи.

3. Кабинет сотрудника:
   - карточка задачи;
   - взять в работу;
   - поставить на паузу;
   - завершить;
   - ввести фактическое количество и комментарий;
   - создать `TaskExecution`.

4. Складская трассировка:
   - frontend-страница движений склада;
   - показывать движения, созданные приходом, списанием и выпуском;
   - расширить модель/serializer движений, если потребуется связать движение с заказом, строкой заказа и документом-основанием.

5. Сквозная проверка:
   - backend API test полного сценария;
   - frontend build/test;
   - ручной smoke через браузер:
     - создать заказ;
     - выполнить анализ;
     - создать задания;
     - назначить исполнителя;
     - выполнить задачу сотрудником;
     - списать материалы;
     - принять выпуск;
     - проверить изменение остатков и движений.

## Текущее состояние

Проект реализуется в isolated worktree:

- путь: `C:\Users\user\Desktop\CODE\ERP_Pulse\.worktrees\mini-erp-mvp`
- ветка: `feat/mini-erp-mvp`

Текущий локальный Django admin:

- `http://127.0.0.1:8010/admin/`

## Что уже сделано

### 1. Базовый backend

- поднят Django backend с `DRF`, `Simple JWT`, `django-filter`, `django-cors-headers`
- настроены:
  - `ru-ru`
  - `Europe/Moscow`
  - SQLite для локальной разработки
- реализованы:
  - кастомный `User`
  - `EmployeeProfile`
  - auth endpoints:
    - `/api/auth/token/`
    - `/api/auth/token/refresh/`
    - `/api/auth/me/`

### 2. Foundation-слой справочников и склада

- реализованы приложения:
  - `catalog`
  - `warehouses`
  - `inventory`
- реализованы модели:
  - `UnitOfMeasure`
  - `ItemCategory`
  - `Item`
  - `Warehouse`
  - `StockBalance`
  - `InventoryMovement`
  - `StockReservation`
- реализованы сервисы:
  - `receive_stock(...)`
  - `reserve_stock(...)`
- зафиксированы правила:
  - `quantity_available = quantity_on_hand - quantity_reserved`
  - отрицательный доступный остаток допустим
  - невалидные количества (`<= 0`) запрещены в сервисном слое
  - обновление складских остатков идет в `transaction.atomic` с lock-aware паттерном

### 3. Производственный домен

- реализованы приложения:
  - `bom`
  - `operations`
  - `production`
  - `tasks`
- реализованы модели:
  - `Specification`
  - `SpecificationLine`
  - `Operation`
  - `RoutingStep`
  - `ProductionOrder`
  - `ProductionOrderLine`
  - `ProductionTask`
  - `TaskExecution`
- добавлены статусы и связи по spec
- добавлены базовые доменные валидации для задач и исполнений

### 4. Сервисный слой производства

- реализованы сервисы:
  - `analyze_order_availability(order)`
  - `create_tasks_for_order(order)`
  - `issue_materials_for_order_line(order_line, issue_rows)`
  - `receive_finished_goods(order_line, quantity, unit_cost=...)`
- уже поддерживаются сценарии:
  - анализ обеспеченности заказа
  - генерация задач по маршруту
  - списание материалов
  - частичный и полный выпуск продукции
  - пересчет статусов строки и заказа

### 5. Админка

- Django admin поднята и доступна локально
- создан суперпользователь:
  - логин: `admin`
  - email: `novak@io-tech.ru`

## Ключевое уточнение по архитектуре

Основной рабочий контур системы должен идти через `frontend`.

Это означает:

- диспетчер работает через frontend-интерфейс
- сотрудники работают только через frontend-интерфейс
- производственные движения, резервирование, списания, выпуск, задачи и повседневные операции должны выполняться через frontend
- `backend` и `Django admin` нужны в первую очередь для:
  - суперадминистратора
  - диагностики
  - проверки состояния данных
  - ручной отладки, если что-то пошло не так

Сотрудники и обычные рабочие пользователи админкой пользоваться не будут.

## Что делать дальше

### Ближайший следующий шаг

1. Добавить REST API поверх уже готового backend service layer:
   - catalog
   - inventory
   - production
   - tasks

### После этого

2. Собрать frontend scaffold:
   - Vue 3
   - TypeScript
   - Vite
   - Vuetify
   - Pinia
   - router

3. Реализовать frontend как основной рабочий контур:
   - login
   - контур диспетчера
   - контур сотрудника

4. Реализовать базовые рабочие экраны:
   - ручной приход материалов
   - список и карточка производственных заказов
   - анализ обеспеченности
   - резервирование
   - списание
   - выпуск продукции
   - список задач сотрудника
   - карточка задачи сотрудника

## Минимум для следующей итерации

Если двигаться экономно по лимиту, самый ценный следующий инкремент:

- не трогать пока красивый UI
- сначала открыть backend через понятные API
- затем собрать минимальный frontend для диспетчера и сотрудника

Это даст рабочую систему быстрее, чем углубление в админку.

## 2026-05-21 - Stock balances controls and prices

- Added `purchase_price` to catalog items.
- Added stock balance API fields:
  - `item_type`
  - `unit_price`
  - `inventory_value`
- Materials use their catalog purchase price as `unit_price`.
- Products use calculated cost from the latest active BOM: sum of component quantity times component purchase price.
- Stock balances endpoint now supports server pagination, search, warehouse filter, item type filter, and ordering.
- Frontend stock page now has search, filters, sorting, page size, pagination, and price/value columns.
- Material catalog form now exposes purchase price for non-product items.
- Local migration `catalog.0004_item_purchase_price` was applied.
- Fresh verification:
  - backend inventory price tests passed
  - backend full suite passed: 64 tests
  - `manage.py check` passed
  - frontend tests passed: 14 tests
  - frontend production build passed

## 2026-05-21 - Imported real XLSX specification

- Added `import_specification_xlsx` management command for the exported specification layout.
- Imported `docs/specification/Спецификация - ИСС 1-100-О 12 24В  (Спецификация) - 21.05.2026.xlsx` into the local DB.
- Created active BOM `BOM-НФ-00000127-2026-05-21` for product `НФ-00000127`.
- Imported 13 composition lines and 8 routing steps.
- Created missing material item `SPEC-AUTO-E6300EF9` for `Светоотражающая лента`.
- Updated base units to `шт` for:
  - `НФ-00001371` / `Кронштейн крепления под большую закладную "Плоский"`
  - `НФ-00002928` / `Планка монтажная, под 3 винта`
- Kept product components as `product`, including:
  - `НФ-00000149` / `Светодиодный модуль СМ-100 12В`
  - `НФ-00000877` / `Модуль управления 2-12/24В 3А`
- Fresh verification:
  - backend full suite passed: 65 tests
  - `manage.py check` passed

## 2026-05-21 - Frontend token refresh

- Investigated intermittent frontend load errors after a few minutes of navigation.
- Root cause: API requests returned `401 Unauthorized` after SimpleJWT access token expiry; the frontend stored refresh tokens but did not use them.
- Added axios `401` interceptor that refreshes access tokens via `/auth/token/refresh/` and retries the original request once.
- Added shared token storage helpers in `frontend/src/api/authSession.ts`.
- Fresh verification:
  - frontend tests passed: 15 tests
  - frontend production build passed

## 2026-05-21 - Bulk imported real specifications

- Extended `import_specification_xlsx` to handle:
  - specifications without operation sections;
  - verbose product names from XLSX exports;
  - product name variants with suffixes like `-К`, `-Б-О`, voltage variants, and `TSN`;
  - missing products by creating `SPEC-PROD-*` items with `item_type=product`.
- Removed demo production orders `DEMO-MO-*` because they protected demo BOMs from deletion.
- Removed demo specifications and rebuilt the real specification set from `docs/specification/*.xlsx`.
- Imported all 97 XLSX files without failures.
- Current local DB state:
  - specifications: 96
  - specification lines: 789
  - routing steps: 85
  - demo specifications: 0
  - demo production orders: 0
  - product component lines: 91
  - product component lines with wrong component type: 0
  - created product: `SPEC-PROD-7A865F5D` / `Контроллер мобильного светофора СОЛО РМ`
- Note: two `СДЗ 4.2.1/2-П-700-С4 12/24В` XLSX files have the same product name in `D4`; the latest import leaves one active BOM for that product/version.
- Fresh verification:
  - backend full suite passed: 67 tests
  - `manage.py check` passed

## 2026-05-21 - Specification page editing UX

- Specification list now uses product nomenclature name as the primary visible column instead of BOM code.
- Added one-line ellipsis styling for long nomenclature/component names and narrowed product/version/action columns.
- Moved the `New` action into the specification list header.
- Added `copy/` API action for specifications; copied BOMs keep product, active dates, component rows, units, quantities, notes, and component types.
- Frontend actions now include `Copy` for a specification.
- New specification Product field uses searchable autocomplete.
- Composition Component field uses searchable autocomplete across catalog items, including Cyrillic names.
- New composition rows auto-fill line number, component type, and unit from the selected component.
- Fresh verification:
  - backend BOM tests passed: 11 tests
  - targeted frontend tests passed: 7 tests
  - frontend production build passed
  - browser visual check blocked locally because Playwright could not find Chrome at the configured path

## 2026-05-21 - Production dispatcher queue

- Added implementation plan `docs/superpowers/plans/2026-05-21-production-dispatcher-queue.md`.
- Production order API now exposes dispatcher queue summary fields:
  - `lines_count`
  - `planned_quantity_total`
  - `produced_quantity_total`
  - `availability_status`
  - `tasks_status`
  - `has_shortage`
- Added atomic `POST /api/production/orders/create_with_lines/` endpoint to create an order and all product lines together.
- Added frontend API client `createProductionOrderWithLines`.
- Added `/dispatcher/production/new` route and full-page new order form with product lines.
- Reworked `/dispatcher/production` into a full-width order queue with KPI strip, summary columns, and filters for order status, availability, and task status.
- Kept analysis, task generation, material issue, and finished-goods receipt in the existing order detail workflow.
- Fresh verification:
  - backend production tests passed: 14 tests
  - `manage.py check` passed
  - targeted frontend tests passed: 7 tests
  - frontend production build passed

## 2026-05-21 - Production order card edit flow

- Added atomic `PUT /api/production/orders/{id}/update_with_lines/` endpoint to update order header and product lines together.
- Added frontend API client `updateProductionOrderWithLines`.
- Added `/dispatcher/production/:id/edit` route using the same full-page order form as creation.
- The production order card now focuses on execution:
  - read-only header summary;
  - product lines table;
  - top actions in one row: edit, analysis, create tasks;
  - material issue and finished-goods receipt remain line actions.
- Removed the inline add/edit production line form from the order card.
- Fresh verification:
  - backend production tests passed: 16 tests
  - `manage.py check` passed
  - targeted frontend tests passed: 8 tests
  - frontend production build passed

## 2026-05-21 - Production status workflow

- Added design spec and implementation plan for dispatcher-owned production status transitions.
- Replaced production order workflow statuses with:
  - `new`
  - `in_work`
  - `ready`
  - `shipped`
- Replaced production order line statuses with:
  - `new`
  - `assigned`
  - `in_progress`
  - `done`
- Added status data migration from the previous production status values.
- Added order transition services and API actions:
  - `reserve/`
  - `mark_ready/`
  - `ship/`
  - order-line `status/`
- Reservation now sets the order to `in_work` and allows negative availability.
- Employee task status changes now synchronize the related order line without automatically changing the whole order to `ready`.
- Dispatcher task assignment now moves the task and line to assigned/in-work state.
- Production order serializers now expose line readiness summary:
  - `lines_done_count`
  - `lines_total_count`
  - `lines_readiness_status`
- Production queue now shows a colored readiness dot and done/total counter.
- Production order detail now shows readiness, manual ready/shipped actions, reservation action, and line status controls.
- Fresh verification:
  - backend production/tasks/inventory/accounts tests passed: 53 tests
  - frontend tests passed: 26 tests
  - frontend production build passed

## 2026-05-21 - Production status dropdowns and availability split

- Replaced manual order status buttons in the production order card with a compact status dropdown in the order header.
- Replaced per-line status buttons with a compact status dropdown in each production order line.
- Kept operational actions as buttons: reservation, analysis, task generation, material issue, and finished-goods receipt.
- Added `POST /api/production/orders/{id}/status/` for dispatcher order status updates from the dropdown.
- Extended production availability analysis to include finished-goods stock on the line warehouse:
  - planned finished goods quantity;
  - available finished goods quantity;
  - remaining finished goods shortage.
- Split the availability UI into:
  - finished goods on stock;
  - materials required for assembly.
- Fresh verification:
  - backend production/tasks tests passed: 36 tests
  - `manage.py check` passed
  - frontend tests passed: 26 tests
  - frontend production build passed

## 2026-05-22 - Status-driven stock workflow

- Added design spec and implementation plan for stock operations driven by production statuses.
- Extended stock reservations with production order/line traceability, reservation type, and closed flag.
- Added shipment inventory movement type for finished-goods shipment from reserved stock.
- Changed order status transitions to drive warehouse operations:
  - `in_work` reserves finished goods first, then reserves BOM materials only for the remaining shortage;
  - `ready` completes order lines, consumes reserved materials where production is needed, receives finished goods, and reserves them for the order;
  - `shipped` consumes reserved finished goods once and closes those reservations.
- Changed line status `done` to complete the line through the same stock workflow.
- Removed standalone material issue and finished-goods receipt actions from the dispatcher order card and frontend API.
- Routed legacy order action endpoints through the status transition service so they no longer bypass status-driven stock logic.
- Fresh verification:
  - backend production/inventory/tasks tests passed: 53 tests
  - frontend tests passed: 26 tests
  - frontend production build passed

## 2026-05-22 - Production status transition previews

- Availability analysis now separates finished-goods quantities:
  - physical stock on the FG warehouse;
  - reserved quantity;
  - free available quantity;
  - remaining shortage for the order line.
- Finished goods reserved for the current order line now count as covered in the shortage calculation.
- Added status transition preview services and API endpoints:
  - `POST /api/production/orders/{id}/status_preview/`;
  - `POST /api/production/order-lines/{id}/status_preview/`.
- The dispatcher order card now opens a confirmation dialog before changing an order or line status.
- The confirmation dialog shows expected stock effects:
  - `+` for finished-goods receipt;
  - `-` for material issue and finished-goods shipment;
  - neutral reserve rows for reservation-only status changes.
- After a confirmed status change, the open availability analysis refreshes automatically.
- Line status changes are now operational only and do not create reservations, material issues, or finished-goods receipts.
- The status confirmation dialog remains on order status changes only, where stock effects can occur.
- Fixed operation labels in the status confirmation dialog so they render as Russian text.
- Material reservations/issues now prefer a stocked warehouse outside the finished-goods warehouse for the production line.
- Added production order type:
  - `to_order` for production tied to an incoming/customer order;
  - `to_stock` for replenishing finished-goods stock.
- `to_stock` orders reserve only materials in `in_work`, receive finished goods without FG reservation in `ready`, and cannot move to `shipped`.
- Added `production.0003_production_order_type` migration and applied it to the local dev database.
- The production order create/edit form now has a `Тип производства` selector and hides customer fields for stock production.
- Fresh verification:
  - backend production/inventory/tasks tests passed: 62 tests
  - frontend tests passed: 26 tests
  - frontend production build passed

## 2026-05-22 - Production workflow cleanup

- Removed obsolete production service helpers that bypassed the current status-driven stock workflow:
  - `mark_order_ready`
  - `ship_order`
  - `issue_materials_for_order_line`
  - `receive_finished_goods`
- Removed the empty order-line status preview endpoint and frontend client helper.
- Removed frontend convenience wrappers for ready/reserve/ship status changes; callers now use the generic status transition client.
- Kept legacy order endpoints `reserve/`, `mark_ready/`, and `ship/` as compatibility actions because they route through the current status transition service.
- Fresh verification:
  - backend production tests passed: 36 tests
  - backend full app suite passed: 97 tests
  - `manage.py check` passed
  - frontend tests passed: 26 tests
  - frontend production build passed with the existing Vite chunk-size warning

## 2026-05-25 - Grouped stock balances and row stock actions

- Completed the grouped stock-by-item iteration from `docs/superpowers/plans/2026-05-22-grouped-stock-by-item.md`.
- Stock balances now expose grouped item rows through `/api/inventory/balances/grouped/` while keeping `StockBalance` accounting at `warehouse + item`.
- Grouped rows include total on-hand, reserved, available, unit price, inventory value, and per-warehouse breakdowns.
- Added item-wide movement history through `/api/inventory/balances/item-movements/?item=<id>` with optional warehouse filtering.
- Added row-scoped stock actions:
  - `POST /api/inventory/balances/{id}/receipt/`;
  - `POST /api/inventory/balances/{id}/adjust/`;
  - `GET /api/inventory/balances/{id}/movements/`.
- Inventory movements now carry before/after quantities, comments, created user, and optional production order references.
- Stock page now lists one row per item, opens a dialog with warehouse breakdown, supports receipt/adjustment for a selected warehouse balance, and shows item-wide or warehouse-filtered movement history.
- Fresh verification:
  - `py manage.py test apps.inventory.tests`: 18 tests passed
  - `py manage.py test apps.production.tests apps.tasks.tests apps.inventory.tests`: 67 tests passed
  - `py manage.py makemigrations --check --dry-run`: no changes detected
  - `py manage.py check`: passed
  - backend full suite `py manage.py test`: 105 tests passed
  - `npm test -- --run src/api/inventory.test.ts`: 4 tests passed
  - frontend full suite `npm test -- --run`: 29 tests passed
  - `npm run build`: passed with the existing Vite chunk-size warning

## 2026-05-26 - Production availability and reversible status workflow

- Fixed dispatcher table overflow on the Specifications page by aligning it with the Products page layout.
- Standardized action columns so icon actions stay in one row across dispatcher tables.
- Production order availability now treats final statuses as completed:
  - `ready` completes stock-production orders;
  - `shipped` completes customer-order production.
- Availability analysis now uses the correct supply warehouse:
  - materials and semi-finished components from `ОСН`;
  - finished product components from `ГП`.
- Added production-order shortage actions from the assembly components section:
  - material receipt;
  - material balance adjustment;
  - sub-production for manufacturable components;
  - specification creation when a manufacturable component has no active BOM.
- Added order-specific reservation visibility:
  - component table separates `Резерв заказа`;
  - component `Осталось` now shows the balance after the requirement, including positive leftovers and negative shortages;
  - actions remain driven by the real remaining shortage.
- Added the production workflow strip: `Анализ -> Резерв -> Производство -> Готово/Отгружено`.
- Hid the assembly components section when finished goods already cover the order.
- Added reversible status transitions:
  - `В работе -> Новая` cancels open reservations;
  - `Готово -> В работе` reverses production receipt/material issue and reserves materials again;
  - `Отгружено -> Готово` reverses shipment and restores finished-goods reservation.
- Status-change previews now show `Было`, `Операция`, and `Станет` for each stock effect.
- Fresh verification:
  - `py -3 manage.py test apps.inventory apps.production`: 65 tests passed
  - `npm test`: 49 tests passed
  - `npm run build`: passed with the existing Vite chunk-size warning

## 2026-05-26 - Production work orders merged to main

- Added specification routing operations managed from the frontend, including route-step minutes per product specification.
- Added sub-production support for manufacturable shortages and copied matching operation routes to similar products in the local working database.
- Added employee production tasks:
  - dispatcher can assign employees and add task comments;
  - employee task page is table-based, shows active/completed tasks, status actions, execution history, comments, and long-comment expansion;
  - completed tasks can be returned to work, clearing finish time and opening a new execution interval.
- Added production-order table tabs: all, customer-order production, and stock production.
- Added stock history basis visibility:
  - movements and reservations expose the production order number;
  - Stock page movements/reservations have independent pagination and a `Заявка` column.
- Merged `sub-production-work-orders` into `main` after committing the stock-history work.
- Restored the working SQLite database from the feature worktree into `backend/db.sqlite3`; the previous main database was saved as `backend/db.sqlite3.before-restore-worktree-20260526-234346.bak`.
- Removed the Git worktree registration and deleted the merged branch; only a Windows-locked empty `.worktrees/sub-production-work-orders/backend` directory remained temporarily.
- Fresh verification after merge:
  - `python manage.py test apps.inventory apps.tasks apps.production`: 97 tests passed
  - frontend targeted tests: 36 tests passed
  - `npm run build`: passed with the existing Vite chunk-size warning
