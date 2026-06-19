# Project Instructions

## Test Scope Preference

Keep verification proportional to the change:

- For small UI-only changes such as layout, icons, labels, and copy, do not run long test suites. Use no test run or a quick targeted check when useful.
- For API, task status, stock reservation, inventory balance, and production workflow changes, run focused targeted tests for the touched behavior.
- Run full backend or frontend suites only when the change is risky, touches broad shared behavior, or before committing.

## Browser Verification

- Do not run browser or in-app browser checks automatically. Use tests, build/type checks, and static inspection by default.
- Open or automate the browser only when the user explicitly asks for a browser check, visual check, screenshot, or interactive verification.
- If a frontend change would normally benefit from browser verification, mention it as an optional follow-up instead of doing it automatically.

## Visual Mockups

- When the user asks to see or discuss a visual UI direction, create a static HTML mockup immediately, preferably in `docs/mockups/`.
- Do not try to start a browser-based visual companion before creating a mockup unless the user explicitly asks for that workflow.
- Keep mockups self-contained and easy to open locally; browser automation is still only for explicit browser checks.

## Frontend Color Tokens

- New user-facing UI should use semantic project color tokens from `frontend/src/styles/main.css` or Vuetify theme colors instead of hardcoded hex/rgb light-theme values.
- Prefer tokens named by role and intent, such as surface, text, muted text, border, hover, selected, danger, warning, success, and info, instead of names tied to a specific shade.
- If a repeated UI color does not have an appropriate token yet, add or extend a token first, then use that token in components.
- Hardcoded colors are acceptable for intentionally fixed artifacts such as print layouts, document/PDF previews, barcodes, logos, and one-off status markers whose meaning depends on the exact color.
- When touching existing frontend files, opportunistically replace nearby hardcoded light UI colors with semantic tokens if it stays within the task scope.

## Agent Coding Discipline

- State assumptions when requirements are ambiguous.
- Prefer the smallest change that solves the requested behavior.
- Avoid speculative abstractions and unrelated refactors.
- Match existing project style.
- Every changed line should trace to the task.
- Define verification proportional to risk before claiming completion.

## User Display Names

- In user-facing UI, display `full_name` instead of `username` whenever `full_name` is available.
- Keep `username` as a fallback and for authentication/search/internal identifiers only.
- New frontend views should use `userDisplayName` or `userDisplayNameFromFields` from `frontend/src/utils/users.ts` instead of open-coding `full_name || username`.
- API serializers that expose user references should include a matching `*_full_name` or `*_display_name` field alongside existing `*_username` fields.

## File Attachments

- New user-facing file attachment areas should reuse `frontend/src/components/FileAttachmentList.vue` for display and deletion instead of creating per-page attachment markup.
- Attachment APIs should follow the existing entity-level pattern: list/upload files on `/{entity}/{id}/files/` and delete a file on `/{entity}/{id}/files/{file_id}/`.
- Prefer attaching files to the whole business object unless the user explicitly asks for per-position or per-line attachments.

## Drawer Detail Pages

- Object details opened from dispatcher lists, boards, and tables should use `frontend/src/components/DetailDrawer.vue`. Do not hand-roll page-level `v-navigation-drawer` shells for object cards unless the drawer is a specialized utility drawer such as history-only or chat-only.
- Drawer tabs should follow the shared object order: Info, object-specific read-only tabs, Управление, Files, History, Chat. Omit tabs that do not apply, but keep the relative order of the remaining tabs.
- Drawer headers should contain the object type eyebrow, primary title as the human-readable name, the object number/code as a smaller subtitle under the title, compact metadata chips/text, an edit action when editing is supported, and a close icon. Prefer routing to an existing edit page/dialog over creating a second inline edit surface.
- Keep `Информация` read-only except for the standardized delete area at the bottom. Put status changes, movement/receipt forms, assignment actions, and generation actions in `Управление` or another object-specific work tab instead of mixing them into the information tab.
- When an object supports deletion, put the delete button at the bottom of the `Информация` tab inside `drawer-danger-zone`, style it as destructive, and keep a confirmation/guard where the flow already has one. Other destructive or cancel actions should live in a guarded drawer area or overflow menu, not as prominent row/card actions.
- History tabs must reuse the shared history components instead of hand-built per-page tables: `BusinessEventHistoryList` for business events, `InventoryMovementHistoryList` for stock movements, and `ProductionOrderHistoryList` for production/WIP history. History rows should keep the shared timeline pattern: left marker plus bordered body card. Use `HistoryDrawer` when history is opened as a separate drawer from a page toolbar.
- File tabs must use `FileAttachmentList` and the entity-level file API pattern from the File Attachments section.
- Chat tabs must mount `ObjectDiscussion` lazily only when the chat tab is active/open. Any visible chat entry point should show unread count when the API exposes it.
- Drawer layouts should use the existing project visual pattern: compact tabs, un-nested content sections, 8px-or-less radii, stable responsive grids, and no bespoke decorative card shells around the whole drawer. Drawer tab visuals are owned by `DetailDrawer`; do not add per-page tab skins. The selected tab should use the shared brand-color accent.
- Drawer information facts should use the compact fieldset-style pattern: `drawer-info-grid` for two-column responsive grids and `drawer-info-field` for single/wide text facts. Use `drawer-info-list` inside a wide field for compact repeated rows such as request positions. Labels sit on the top border and values stay inside the bordered field; avoid large card-like info blocks for simple facts.
- Drawer standards are enforced by `frontend/src/components/drawerStandards.test.ts`. Update that allowlist only for intentional utility drawers such as app navigation, history-only drawers, chat-only drawers, or narrow operation drawers that are not object detail cards.
