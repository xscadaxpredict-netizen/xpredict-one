# xpredict-one — Software Architecture & Development Context

> **Live since 2026-12-24:** `main` (`bb7e12b`) runs on xpredictdigital.com with a fresh database. Deploy rules: `deploy/README.md`.

> **Last updated:** 2026-12-24  
> **Active branch:** `nishanth/app-boundaries-techno-commercial` (pushed 2026-12-24 at `514d8af`)

This file captures the full architecture, conventions, database ownership, app/module map, and implementation status of **xpredict-one** so any developer or AI session can continue building without re-exploring the codebase.

---

## 1. Core Architectural Rules & Standards

### A. Multi-Tenancy & Databases (Backend)
- **Control plane (`default` DB):** Users, organizations, territories, memberships, roles, app subscriptions (`AppCode` in `backend/core/permissions/models.py`). Migrated with `python manage.py migrate`.
- **Tenant databases (`xpredict_<org_slug>`):** Business data (labels `shared`, `dms_sales`, `sms_services`, `dms_tools`, `dms_tech_support`, `product_accounts`, etc. in `TENANT_APPS` in `backend/config/settings/base.py`).
  - **CRITICAL:** Always run `python manage.py migrate_all_tenants` (in addition to `manage.py migrate`) whenever a tenant app adds a migration.
  - All tenant models inherit `TerritoryScopedModel` (`shared/base_models.py`) and use `@tenant_atomic` (`config.transactions.tenant_atomic`) for atomic writes.

### B. Single Source of Truth vs. App Ownership
- **Every table lives with the app that makes it, and is named after it (2026-12-24):**
  - **`backend/products/shared/`** (`shared_...`): `Customer`, `Contact`, `Vendor`, `VendorContact`, `ProductCatalog` (items), `BankAccount`, `SalesOrder`, `PurchaseOrder` (with
    lines and history), `ConfirmedSite`, `AmcPlanType`, and `RecordFile` (every file kept with a record). One file per subject in `models/`, `services/`, `selectors/`.
  - **DMS** (`dms_...`): enquiries, quotations, techno-commercial, tech support, tools. **SMS** (`sms_...`): assets, requests, work orders, appointments, reports, AMC plans, schedules.
  - **Accounts** (`accounts_...`): invoices, payments received, commissions (`products/accounts/receivables/`), returns, credit notes, bills, payments made.
  - **Inventory** (`inventory_...`): packages (`products/inventory/packages/`, server and screens), shipments, receives, stock. **Procurement**: vendor ratings.
- **A shared record says which app it was made in (`source_app`, "Created in")**: filled by the server from the address. `products/shared/source.py` also says which app's lists show
  it. A script that makes one wraps it in `app_scope("<app>")`.
- **App-Owned Code, Views, Permissions & New Models:**
  - Each product app (`dms`, `sms`, `ecommerce`, `accounts`, `inventory`, `procurement`, `crm`, and since 2026-12-21 `hr`, `administration`, `mis`, `rnd`) owns its own `api/views.py`, `api/serializers.py`, `api/urls.py`, `selectors.py`, `services.py`, and **any new models specific to that app** (e.g. `SalesReturn`, `CreditNote`, `Bill` in `backend/products/accounts/models/`, label `product_accounts`).
  - Do **not** dynamically wrap DMS views inside other apps when that app needs its own permissions/roles—define explicit `TenantAPIView` subclasses in that app's `api/views.py` with explicit `required_permissions` and `method_permissions`.
  - `TenantAPIView` enforces `undeclared_writes`: any view with `POST`/`PUT`/`PATCH`/`DELETE` must explicitly declare `method_permissions` (even if `{ "POST": [], ... }`), or it raises `ImproperlyConfigured` (500).
  - Owner validation (`products/shared/owners.py`) and territory filing (`home_for`) resolve against `AppCode.DMS` when sharing DMS's territory tree (`app_code = AppCode.DMS`), with a fallback to `Territory.objects.root_for(organization, AppCode.DMS).id` for non-DMS users without a DMS territory placement.

- **What belongs to a territory (Rahul's R3 / R4, merged 2026-12-24) -- in EVERY app:**
  - Items: `territory_id` NULL = the organisation's; `ProductCatalog.shared` shows an organisation item everywhere. File a new one with `filing_place(self, request, data.pop("territory", None), what="an item")`; pop `territory` on PATCH; pickers narrow with `picker_fit()` (`?territory=`). Lines go through `assert_lines_fit(ids, territory_id, kept=...)`.
  - Bank accounts: each territory's own. `list_banks_at()` for a record's form; money going OUT uses `accounts/selectors.paying_places()` (`accounts/banks/?paying=<territory>`).
  - AMC types: `AmcPlanType.shared`; an AMC quote or order needs `amc_type_id`.
  - Scripts and tests: wrap item reads in `item_scope(None)`, beside `territory_scope(None)` and `people_scope(None)`.

### C. Backend Code Structure (per product app)
```text
backend/products/<app>/
  __init__.py
  apps.py            # AppConfig (label = "product_<app>")
  models.py          # App-owned models (if any)
  migrations/
  exceptions.py
  selectors.py       # Read queries
  services.py        # @tenant_atomic write business logic + next_number()
  api/
    serializers.py
    views.py         # Explicit TenantAPIView subclasses
    urls.py          # Mounted at /api/v1/orgs/<org_slug>/<app>/ in config/urls.py
```

### D. Frontend Conventions & UI Theme (Must Follow Everywhere)
- **Strict Shell/Product Boundary (`frontend/apps/web/eslint.config.js`):**
  - `src/shell/**` must never import from `src/products/**`. Products are lazy-loaded only in `src/router.tsx`.
  - Never call raw TanStack Query hooks (`useQuery`, `useMutation`, `useQueryClient`) in `src/products/**`. Always use `@xpredict/api-client`: `useOrgQuery`, `useOrgMutation`, and `useOrgQueryClient()` (note: call `qc.invalidate(key)`).
- **List Pages (`listPageStyles` from `@xpredict/ui` + `Sales.module.css`):**
  - Layout: `listStyles.page` → `listStyles.heading` → `listStyles.toolbar` (`ListFilter` + count + `listStyles.spacer` + `listStyles.primaryButton`) → `listStyles.split` (`data-detail={selected ? "" : undefined}`) → `listStyles.listArea` + `DetailPanel`.
  - **Table wrapper:** Always wrap `<table className={listStyles.table}>` inside `<div className={listStyles.tableWrap}>`.
  - Rows use `className={listStyles.row}`, `data-open={isOpen || undefined}`, `listStyles.stack` + `listStyles.sub` for two-line cells, `listStyles.primary` for primary link, `listStyles.actions` for `RowMenu` (`⋮`).
- **Big Form Pages (`formPageStyles` from `@xpredict/ui`):**
  - Structure: `page.page` → `page.header` (`page.headerRow` + `page.back` + `page.title`/`page.subtitle`) → `<form id="..." className={page.body}>` (`page.banner`, `page.card`, `page.cardHeader`, `page.cardTitle`, `page.pair`, `page.field`, `page.fieldWide`, `page.label`, `page.required`, `page.input`/`select`/`textarea`) → `<footer className={page.footer}>` (`page.btnPrimary` with `form="..."`, `page.btnSecondary`).
- **Search-and-Pick & Inline Create (No Plain `<select>` for Masters):**
  - Customers: `CustomerPicker` + `CustomerFormDialog` (`+ Add new customer` inline).
  - Items: `ItemSearch` + `NewItemDialog` (`+ Add new item` inline).
  - Invoices / Orders / Returns: `SearchPicker` (search by number/customer, `noun: { one, many }`).
  - Confirmations: `ConfirmDialog` uses `intent="danger"` (not `tone` or `pending`).
  - `Item` / `InvoiceItem` HSN field on the frontend is `hsn` (not `hsn_code` or `hsn_sac`); `BankAccount` has `bank_name` and `account_no` (not `account_name`).

---

## 2. Apps, Modules & Current Status

### 1. DMS (`dms`) — Dealership Management System
- **Live Modules:**
  - `Home` (`Dashboard`, `Getting Started`)
  - `Items` (`Items`)
  - `Sales` (`Customers`, `Enquiries`, `Quotations`, `Sales Orders`, `Techno-Commercial`) -- Invoices, Payments Received, Commissions moved to Accounts and Packaging to Inventory (2026-12-17)
  - `Purchase` (`Vendors`, `Purchase Orders`)
  - `Installation & Commissioning` (`Documents`)
  - ~~`Services`~~ — MOVED TO SMS ONLY (owner, 2026-12-16); old `/dms/services/...` links redirect to SMS. Frontend code: `products/sms/services/`.
  - `Tech Support` (`Request for Call`)
  - `Help` (`User Manuals`, `Machine Videos`)
  - `Tools` (`EC Dosing Calculator`, `EC Dosing Chart`, `Feasibility`)
- **DMS Settings (gear):** `Users & Roles` (`Users`, `Roles`), `Security & Controls` (`Territory Management`, `Position and Sharing`), `Masters` (`Bank Accounts`, `AMC Types`, `Calculator Constants`). AMC Types has DMS's OWN views (`/dms/amc-types/`, `dms.amc_type.*`) and SMS has its own copy -- one table (2026-12-17).

### 2. SMS (`sms`) — Service Management System
- **Purpose:** OWNS Services (2026-12-16; DMS no longer has it). Backend: models/rules in `products/sms/site_services` (Django label **`sms_services`**, tables `sms_services_*` since 2026-12-17 -- renamed in place by `apply_label_renames()` inside `manage.py migrate`); SMS's OWN views are `Sms*` classes on `SmsAPIView` in `products/sms/api/views.py` -- no DMS view wrapped. Permissions not built yet (`required_permissions = []`, empty `method_permissions`: slots for future `sms.*`). Records still file in DMS's territory tree (`app_code = AppCode.DMS`). Frontend: `products/sms/services/` (own `SignaturePad`), `products/sms/settings/` (Masters → AMC Types). General helpers live in `src/shared/`. **The old Site Services is gone** (code, endpoints and its 6 tables, 2026-12-17). Still borrowed from DMS: customers/items screens and sales line items (owner: later).
- **Live Modules:**
  - `Dashboard` (`dashboard`)
  - `Items` (`items` — full CRUD via `/api/v1/orgs/<org>/sms/items/`)
  - `Customers` (`customers` — full CRUD via `/api/v1/orgs/<org>/sms/customers/`)
  - `Services` (`Assets`, `Requests`, `Work Orders`, `Service Appointments`, `Service Reports`, `AMC Plans`, `Scheduled Maintenance` via `/api/v1/orgs/<org>/sms/...`)
- **Settings (gear):** `Users & Roles` (`Users`, `Roles`).

### 3. E-commerce (`ecommerce`)
- **Live Modules:** `Stores` (`Store Catalog` reading `ProductCatalog`, inline Add Item), `Orders` (`My Orders`, `Purchase Orders` raised via cart checkout).
- **Placeholder:** `Customer Portal` (`portal`). `Home` (`dashboard`) is BUILT (2026-12-16): company-wise receivables / payables for a date range, each customer opening its statement (passbook) at `dashboard/statement/<key>`.
- **Settings (gear):** `Users & Roles` (`Users`, `Roles`).

### 4. Accounts (`accounts`) — *Currently Active Focus*
- **Live Modules (Working End-to-End, Connected & Standalone):**
  - **Sales:**
    - `Customers` (`sales/customers` — shared `Customer` table)
    - `Items` (`sales/items` — shared `ProductCatalog` table)
    - `Sales Orders` (`sales/orders` — shared `SalesOrder` table)
    - `Invoices` (`sales/invoices` — shared `Invoice` table; `⋮` menu has **Create sales return** & **Create credit note**)
    - `Payments Received` (`sales/payments` — shared `PaymentReceived` table)
    - `Sales Returns` (`sales/returns` — `product_accounts.SalesReturn` + `SalesReturnItem`; `DRAFT` → `RECEIVED` (Mark received raises its credit note and tags the invoice Returned / Partially returned; qty capped by the invoice), or standalone)
    - `Credit Notes` (`sales/credit-notes` — `product_accounts.CreditNote` + `CreditNoteItem` + `CreditNoteApplication`; GST calculation, **Apply to invoice** (same customer's unpaid invoices; moves the invoice like a payment), **Record refund**, **Void** with a reason; a **History** tab is its passbook (raised, adjusted, refunded, balance after each))
  - **Payables:**
    - `Vendors` (`payables/vendors` — shared `Vendor` table)
    - `Purchase Orders` (`payables/purchase-orders` — shared `PurchaseOrder` table via Accounts' own endpoints; **Create bill** on a Sent order, **Open bill** once billed; Cancel refused while billed)
    - `Bills` (`payables/bills` — `product_accounts.Bill` + `BillItem`, 2026-12-15; from a Sent PO (lines locked, one live bill per PO) or standalone; vendor's bill no. + ours `BL/<code>/<FY4>/<NNNN>`; Open → Partially paid → Paid (via Payments Made) / Void; ⋮ Record payment; View & Confirm via `bills/preview/`. Detail: `context/11-PLAN-ACCOUNTS-BILLS.md`)
    - `Payments Made` (`payables/payments` — `product_accounts.PaymentMade` + `PaymentMadeAllocation`, 2026-12-15; one vendor, against their open bills, parts = amount; `PM/<code>/<FY4>/<NNNN>`; void puts bills back)
    - ~~`Expenses`~~ — REMOVED 2026-12-19 (owner); `product_accounts/0008` drops its tables.
  - **Dealer Payouts:**
    - `Commissions` (`payouts/commissions` — shared `AgentPayout` table)
  - **Banking & Accounting:**
    - `Bank Accounts` (`banking/accounts` — shared `BankAccount` table)
- **Home** (`dashboard`, BUILT 2026-12-16): company-wise receivables / payables for a date range; a customer opens its statement (passbook) at `dashboard/statement/<key>`. Money pages have date + company filters (`shared/components/PeriodFilter.tsx`).
- **Placeholders Remaining in Accounts:**
  - `Banking & Accounting`: `Chart of Accounts`, `GST & Tax Reports`
- **Settings (gear):** `Users & Roles` (`Users`, `Roles`).

### 5. Inventory (`inventory`)
- **Live Modules (2026-12-23):** `Home`; `Catalog` → `Items` (with stock); `Stock Control` → `Stock Ledger`, `Stock Adjustments`; `Inbound` → `Purchase Receives (GRN)`; `Logistics` → `Packaging`, `Shipments & Delivery`; `Reports` → `Stock Summary`.
- **Placeholders:** `Catalog` → `Kits`.
- **Settings (gear):** `Users & Roles` (`Users`, `Roles`), `Stock` → `Adjustment Reasons`.
- **Stock moves only through `inventory.services.post_movement()`:** IN at a goods receive (or the bill, when nobody received), OUT at the invoice, back IN at a received sales return.

### 6. Procurement (`procurement`)
- **Live Modules:** `Suppliers` → `Vendors`; `Buying` → `Purchase Orders`.
- **Placeholders:** `Home`, `Buying` (`Purchase Indents`, `Vendor Credits`).
- **Settings (gear):** `Users & Roles` (`Users`, `Roles`).

### 7. HR (`hr`), Administration (`administration`), MIS (`mis`), Research & Development (`rnd`) — 2026-12-21
- **Empty apps, structure only** (owner). Each: `backend/products/<code>/` (label `product_<code>`, empty models /
  services / selectors / exceptions, `api/manage/base.py` = `<Code>BaseView` with its OWN `app_code` and empty
  permission slots, one `GET dashboard/` endpoint, `tests/test_wiring.py`) and `frontend/.../products/<code>/`
  (`routes.tsx`, `screens/<Code>HomeScreen.tsx`, `api/`, `hooks/`). Home only + Settings → Users & Roles.
- **Administration = the business's day-to-day running** (help desk, reception, visitors, the office) -- NOT the
  Admin panel (`admin`), whose `App` row was renamed "Administration" → "Admin panel" by `permissions/0053`.
- Seeded + subscribed for every organisation by `permissions/0053_seed_hr_administration_mis_rnd_apps` (control
  plane, plain `migrate`). No tenant tables, no permissions, no roles. Plan: `context/14-PLAN-NEW-APPS.md`.

### 8. CRM (`crm`) & Admin (`admin`)
- `crm`: `Settings` (`Users & Roles`) wired; product modules pending.
- `admin`: Organization profile, Applications, Users, Admins & Roles.

---

## 2a. Every App Stays In Its Own App (2026-12-24)
A page links only to its own app and asks only its own app's endpoints; another app's record is named, not linked. An action that hands
work to another app (Receive goods, Convert to package) uses `pathInApp()` in `shared/otherApp.ts`, which gives nothing to somebody who
cannot open that app. `shell/__tests__/appBoundaries.test.tsx` fails on a new crossing. Exception: Users & Roles settings (DMS's endpoints).

## 3. App Settings Architecture (Users & Roles Across All Apps)
- **Shell (`frontend/apps/web/src/shell/navigation.ts`):** Every product app (`dms`, `crm`, `ecommerce`, `accounts`, `inventory`, `procurement`, `sms`) defines `settings` with `Users & Roles` (`users`, `roles`), enabling the topbar gear icon (`canOpenAppSettings()`).
- **Router (`ProductSettingsRoutes.tsx`):** Mounted at `settings/*` in every non-DMS product's `routes.tsx`, reusing `DmsUsersScreen`, `DmsRolesScreen`, and `DmsRoleFormScreen`.
- **Permissions helper (`settingsAccess.ts`):** `useSettingsAccess()` uses the active app's access in DMS and falls back to `accessFor(membership, "dms")` inside other apps so **Add User**, **New Role**, and row actions are enabled for owners across all apps.

---

## 4. Key Files Modified / Created Recently

### Backend
- `backend/core/permissions/models.py` (`AppCode.SMS`) & `0045_seed_sms_app.py`
- `backend/products/sms/` (`apps.py`, `models.py`, `selectors.py`, `services.py`, `api/{serializers.py, views.py, urls.py}`)
- `backend/products/accounts/models.py` (`SalesReturn`, `SalesReturnItem`, `CreditNote`, `CreditNoteItem`, `CreditNoteApplication`) + `migrations/0001_initial.py`
- `backend/products/accounts/selectors.py`, `services.py`, `api/{serializers.py, views.py, urls.py}` (explicit `AccountsBaseView` classes + Items, Customers, Vendors, Sales Returns, Credit Notes)
- `backend/config/settings/base.py` & `backend/config/urls.py`

### Frontend
- `frontend/apps/web/src/shell/{api/auth.ts, components/AppIcon.tsx, navigation.ts}` & `src/router.tsx`
- `frontend/apps/web/src/products/dms/services/serviceAppContext.ts` (`isSmsRoute`, `isAccountsRoute`, `isOpenAppRoute`, `useServiceAccess`)
- `frontend/apps/web/src/products/dms/app-settings/{ProductSettingsRoutes.tsx, settingsAccess.ts, DmsUsersScreen.tsx, DmsUserActions.tsx, DmsRolesScreen.tsx, DmsRolePanel.tsx, DmsRoleFormScreen.tsx}`
- `frontend/apps/web/src/products/dms/sales/screens/InvoicesScreen.tsx` (added `Create sales return` & `Create credit note` in Accounts mode)
- `frontend/apps/web/src/products/sms/` (`routes.tsx`, `screens/ServicesScreens.tsx`, `api/`, `hooks/`)
- `frontend/apps/web/src/products/accounts/` (`routes.tsx`, `api/{types.ts, keys.ts, accounts.ts}`, `hooks/useAccounts.ts`, `components/{SalesReturnPanel.tsx, CreditNotePanel.tsx}`, `screens/{SalesReturnsScreen.tsx, SalesReturnFormScreen.tsx, CreditNotesScreen.tsx, CreditNoteFormScreen.tsx, CustomersScreen.tsx, CustomerFormScreen.tsx, ItemsScreen.tsx, ItemFormScreen.tsx, VendorsScreen.tsx, VendorFormScreen.tsx}`)

---

## 5. Verification Commands
- **Backend lint:** `cd backend; .venv\Scripts\ruff.exe check products/accounts/ products/sms/`
- **Control-plane migrations:** `cd backend; .venv\Scripts\python.exe manage.py migrate`
- **Tenant migrations:** `cd backend; .venv\Scripts\python.exe manage.py migrate_all_tenants`
- **Frontend typecheck:** `cd frontend; npm run typecheck -w web`

---

## 6. Next Planned Work (In Sequence)
1. **Accounts — Payables:** ~~Bills, Payments Made~~ — built 2026-12-15; Expenses removed 2026-12-19.
2. **Accounts — Accounting & Tax:** `Chart of Accounts`, `GST & Tax Reports`. (Dashboards: built in Accounts, Inventory, Procurement, E-commerce and SMS -- 2026-12-24.)
3. **Inventory:** ~~stock ledger, receives, adjustments, shipments, reports~~ — built 2026-12-22/23; `Kits` left.
4. **Procurement:** `Purchase Indents`, `Vendor Credits`.
5. **E-commerce & CRM:** `Customer Portal` and CRM modules.
