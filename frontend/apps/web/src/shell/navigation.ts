/**
 * What is in the suite, what each app's sidebar holds, and who may see what.
 *
 * TWO SOURCES, ON PURPOSE.
 *
 *   This file — copy and structure. Names, one-line descriptions, sidebar
 *   links. Facts that are the same for every customer.
 *
 *   `/api/v1/me` — entitlement. Which apps this organisation pays for and
 *   which ones this person may enter. Never decided here.
 *
 * Getting that split wrong in either direction hurts. Hardcoding entitlement
 * means shipping a release to change who can see Administration. Asking the
 * server for the word "Dealership management" means a copy fix becomes a
 * backend deploy.
 *
 * NOTHING HERE IS A CONTROL. Hiding a tile or a link is a courtesy; the
 * backend rejects the request regardless of what was drawn. The URL is always
 * typeable.
 */

import { allows, type Access, type Gate } from "./access";
import type { AppAccess, AppKey, Membership } from "./api/auth";
import type { NavIconName } from "./components/NavIcon";

/**
 * One link in an app's sidebar, and the GATE that decides whether it shows:
 * `section` (an app on the section tree, C79), `permission` or `module` (DMS)
 * -- see `Gate` in `access.ts`.
 *
 * THE GATE IS REQUIRED, not optional, and that is the point. An optional field
 * is one a developer adding a screen at 5pm does not notice; a required one is
 * a compile error. `module: null` is allowed but has to be typed deliberately,
 * so it shows up in a diff as a decision rather than an omission.
 */
export type NavItem = NavItemFields & Gate;

interface NavItemFields {
  /** Sidebar label. */
  label: string;
  /** Path relative to `/:orgSlug/<app key>/`. Empty string means the app root. */
  path: string;
  /**
   * The icon beside the label, and the only thing left once the rail is
   * collapsed to 64px.
   *
   * Required, like the gate — a new screen has to choose one, and a
   * missing icon is a compile error rather than a blank square nobody spots.
   * Icons are named by what they draw, so picking one is not a claim that no
   * other module may use it.
   */
  icon: NavIconName;

  /**
   * What the topbar's search box searches while this page is open, as a
   * plural noun: "applications" makes the box say "Search applications" and
   * the page filters by what is typed (C78, `pageSearchStore`). Left out, the
   * box is the general search it always was.
   *
   * A PAGE WITH TABS gives a function of the address below the item's own
   * path ("app-admins", "" for the first tab), so the box searches whichever
   * tab is open. Each tab is its own address, so switching tab empties the box
   * like switching page does.
   */
  search?: string | ((rest: string) => string);

  /**
   * THE TABS OF THIS SUB-MODULE (C79), when it has any: the bottom level of
   * the owner's structure, module -> sub-module -> tab, the same tree `/me`
   * sends. In order. The page draws its tab row from here, so the tabs are
   * written once, beside the sub-module they belong to.
   */
  tabs?: NavTab[];
}

/** One tab of a sub-module's page (C79). Each is its own address. */
export interface NavTab {
  label: string;
  /** Below the sub-module's path: "" for the first tab, which is the page's own address. */
  path: string;
  /** Its section in the tree: drawn only if `/me`'s tree has it. */
  section: string;
  /** Planned, not built: drawn greyed out, never opened (App Admins, Q63). */
  comingSoon?: true;
}

/**
 * A heading in the sidebar with its screens underneath.
 *
 * DMS is two levels because a module is not a screen: Sales is a module that
 * owns Enquiries, Quotations, Confirmed orders and Follow-ups. Flattening them
 * into one list was the confusion behind Q19 — the two competing module lists
 * were never competing, they were different levels of the same tree.
 */
export interface NavGroup {
  /** Shown above the group. A single unnamed group renders without a heading. */
  label: string | null;
  /**
   * The MODULE's own icon, drawn on its accordion row (C78): a group is a row
   * you open and close, and its items are the sub-modules underneath. Every
   * sidebar is that accordion since 2026-11-25 (the owner), products included.
   */
  icon?: NavIconName;
  /**
   * Shown greyed out with "Soon", and cannot be opened: a module that is
   * planned but not built (the Admin panel's Dashboard). Kept even with no
   * items, so the plan is visible.
   */
  comingSoon?: boolean;
  /**
   * A module with exactly one page (DMS's Home): drawn as a plain link to that
   * page with the module's icon and name, not a row that opens and closes. It
   * links to the FIRST item and counts as "here" on every item: when the
   * page's tabs have addresses of their own (`/dms/dashboard`,
   * `/dms/getting-started`, 2026-11-26), each tab is listed as an item.
   */
  single?: boolean;
  items: NavItem[];
}

export interface AppDefinition {
  key: AppKey;
  name: string;
  /** One line under the name in the launcher. Copy, not data. */
  description: string;
  /** Two letters for the launcher tile. */
  initials: string;
  /**
   * The heading this app sits under in the topbar's apps panel. Copy, not data
   * --- the same kind of string as `description`, and grouping changes nothing
   * about whether the app can be opened.
   */
  section: AppSection;
  /**
   * A PRODUCT is something you work in: it has a tile in the launcher and a
   * row in the apps panel. A SETTINGS area is somewhere you go to configure
   * things: no tile and no row, reached from its own button in the topbar
   * (C78).
   *
   * Required, like `module` on a nav item: a new app has to say which it is.
   */
  kind: "product" | "settings";
  nav: NavGroup[];
  /**
   * THE APP'S OWN SETTINGS (C78), reached from the gear in the topbar: a full
   * page at `/<org>/<app>/settings` whose sidebar is this accordion of modules
   * instead of the app's `nav`. Paths are relative to that address. Left out,
   * the app has no settings and no gear.
   */
  settings?: NavGroup[];
}

/** The path segment every app's settings live under (C78): `/<org>/<app>/settings`. */
export const APP_SETTINGS_SEGMENT = "settings";

/**
 * The panel's headings, in the order they are shown. A list rather than the
 * order apps happen to appear in the catalogue, so adding an app to an
 * existing section cannot reorder the headings.
 */
export const APP_SECTIONS = ["Operations", "Sales & marketing", "Platform"] as const;
export type AppSection = (typeof APP_SECTIONS)[number];

/**
 * Every app the suite knows how to draw — including ones this organisation has
 * not bought. A tile cannot be shown disabled if the frontend has never heard
 * of the app, so E-commerce is listed here despite being deferred. Deferred
 * means nobody is building it, not that nobody may know it exists.
 */
export const APP_CATALOG: AppDefinition[] = [
  {
    key: "dms",
    name: "DMS",
    description: "Dealer Management System (DMS)",
    // TWO LETTERS like every app badge (merge, 2026-11-23): `main`'s "DMS"
    // repeated the app's own name beside it.
    initials: "DM",
    section: "Operations",
    kind: "product",
    /*
     * Q19 answered 2026-09-26 from the owner's UI mock: Sales, Service and
     * Tech support are the MODULES; enquiries, quotations and the rest are
     * screens inside them. Org-level dealer management lives in Administration
     * (C3), which is why there is no Dealers entry here.
     *
     * Only the module roots exist as routes today. The screens under them are
     * listed so the three developers building those modules agree on the names
     * before they each invent their own.
     */
    nav: [
      /*
       * ONE unlabelled group, not three of one item each — three groups render
       * as three separate lists, which a screen reader announces as "list, 1
       * item" three times over.
       *
       * When the screens inside a module exist, this becomes one group per
       * module with a heading:
       *   { label: "Sales", items: [Enquiries, Quotations, Confirmed orders, Follow-ups] }
       *   { label: "Service", items: [Appointments, Job cards] }
       * A module the person's role excludes is dropped from this list by the
       * backend's answer, never hidden by a check written here.
       */
      {
        // HOME (the owner, 2026-11-25; was "Overview" -> Welcome Hub): a module
        // with one page, so a plain link, not an accordion row. Its page has two
        // tabs, each at DMS's top level (the owner, 2026-11-26): Dashboard
        // (`dashboard`, where the link goes) and Getting Started (`getting-started`).
        // Both are listed so the link reads "here" on either.
        label: "Home",
        icon: "home",
        single: true,
        items: [
          // DMS's section tree (`permissions/0029`): the Dashboard is `dms.dashboard.view`.
          { label: "Home", path: "dashboard", icon: "home", section: "dashboard" },
          { label: "Getting Started", path: "getting-started", icon: "home", module: null },
        ],
      },
      // ITEMS (the owner, 2026-11-27): the master list of everything DMS sells,
      // its own section like Zoho's, right after Home. A MODULE with sub-modules
      // (the owner, 2026-11-27: "items module and sub-module items, like Zoho"):
      // an accordion row, today with one sub-module, Items.
      {
        label: "Items",
        icon: "package",
        items: [
          { label: "Items", path: "items", icon: "package", section: "item", search: "items" },
        ],
      },
      // No "Configuration" group: Load Master Data moved behind the gear as
      // DMS settings -> Masters (the owner, 2026-11-25).
      {
        label: "Sales",
        icon: "tag",
        items: [
          // First (the owner, 2026-11-26): a customer comes before their enquiries.
          // Each on DMS's section tree (`permissions/0029`): shown with its `view`.
          // One Customer with its contact persons (2026-12-01, Zoho Inventory's kind).
          { label: "Customers", path: "sales/customers", icon: "building", section: "customer", search: "customers" },
          { label: "Enquiries", path: "sales/enquiries", icon: "users", section: "enquiry", search: "enquiries" },
          { label: "Quotations", path: "sales/quotations", icon: "file-text", section: "quotation", search: "quotations" },
          { label: "Sales Orders", path: "sales/orders", icon: "clipboard-check", section: "order", search: "sales orders" },
          // Packaging (Inventory), Invoices, Payments Received and Commissions
          // (Accounts) left DMS on 2026-12-17 (the owner).
          { label: "Techno-Commercial", path: "sales/techno-commercial", icon: "file-text", section: "techno_commercial", search: "documents" },
        ],
      },
      {
        label: "Purchase",
        icon: "store",
        items: [
          // Its own section since `permissions/0044` (2026-12-11); it borrowed Sales Orders' before.
          { label: "Purchase Orders", path: "purchase/orders", icon: "file-text", section: "purchase_order", search: "purchase orders" },
        ],
      },
      // SERVICES LIVES IN SMS ONLY (the owner, 2026-12-16): Assets, Requests, Work
      // Orders, Appointments, Service Reports, AMC Plans and Scheduled Maintenance
      // were taken out of DMS. Old `/dms/services/...` links land on SMS.
      {
        label: "Installation & Commissioning",
        icon: "wrench",
        items: [
          {
            label: "Documents",
            path: "installation/commissioning-documents",
            icon: "file-text",
            section: "asset",
            search: "documents",
          },
        ],
      },

      {
        label: "Tech Support",
        icon: "headset",
        items: [
          { label: "Request for Call", path: "tech-support/calls", icon: "phone-call", module: "tech-support" },
        ],
      },

      {
        label: "Help",
        icon: "book-open",
        items: [
          { label: "User Manuals", path: "tech-support/manuals", icon: "book-open", module: "tech-support" },
          { label: "Machine Videos", path: "tech-support/videos", icon: "video", module: "tech-support" },
        ],
      },

      {
        label: "Tools",
        icon: "calculator",
        items: [
          { label: "Marketing Kit", path: "tools/marketing", icon: "tag", module: "tools" },
          { label: "Capacity Calculator", path: "tools/calculator", icon: "calculator", module: "tools" },
          { label: "EC Dosing & HRT", path: "tools/ec-dosing", icon: "zap", module: "tools" },
          { label: "Feasibility", path: "tools/feasibility", icon: "compass", module: "tools" },
        ],
      },
      /*
       * NO dealer-settings group, deliberately. A dealer admin manages their
       * own dealer's people in the Administration app, narrowed to their
       * dealership — C23, which superseded C21's separate area in here.
       * None of the six DMS roles carries such a module, so a group here would
       * render for nobody while telling everybody who reads this file the
       * opposite of how the product works.
       */
    ],
    /*
     * DMS SETTINGS, behind the gear (C78, C82; the owner 2026-11-23). EACH
     * PAGE IS GATED BY ITS OWN PERMISSION (TC2, the owner 2026-12-16): the gear
     * opens for the owner and for anybody whose DMS role holds one of them --
     * `canOpenAppSettings()` -- and the sidebar shows only those pages.
     */
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", permission: "dms.user.view", search: "users" },
          { label: "Roles", path: "roles", icon: "key", permission: "dms.role.view", search: "roles" },
        ],
      },
      {
        label: "Security & Controls",
        icon: "shield-check",
        items: [
          {
            // A pointer to the Admin panel since T2b (2026-12-14): nothing to search here.
            label: "Territory Management",
            path: "territories",
            icon: "compass",
            permission: "dms.user.view",
          },
          // Position and Sharing went to the Admin panel (Position) and was
          // retired (Sharing) -- the owner, 2026-12-17.
        ],
      },
      {
        // What was DMS's "Load Master Data" page; each sub-module is one of its
        // old tabs (the owner, 2026-11-25). Owner only, like the rest of the gear.
        label: "Masters",
        icon: "database",
        items: [
          { label: "Bank Accounts", path: "bank-accounts", icon: "card", permission: "dms.bank_account.view", search: "bank accounts" },
          // The organisation's own AMC types, with clauses and documents (2026-12-07).
          { label: "AMC Types", path: "amc-types", icon: "shield-check", permission: "dms.amc_type.view", search: "AMC types" },
          { label: "Calculator Constants", path: "calculator-constants", icon: "calculator", permission: "dms.calculator.manage" },
        ],
      },
    ],
  },
  {
    key: "crm",
    name: "CRM",
    description: "Leads & marketing",
    initials: "CR",
    section: "Sales & marketing",
    kind: "product",
    // Built after DMS ships. An empty sidebar is honest; invented links are not.
    nav: [],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    key: "ecommerce",
    name: "E-commerce",
    description: "Storefront & orders",
    initials: "EC",
    section: "Sales & marketing",
    kind: "product",
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
      {
        label: "Stores",
        icon: "store",
        items: [
          { label: "Store Catalog", path: "stores/catalog", icon: "store", module: null, search: "products" },
        ],
      },
      {
        label: "Orders",
        icon: "clipboard-check",
        items: [
          { label: "My Orders", path: "orders/online-orders", icon: "package", module: null, search: "orders" },
          { label: "Purchase Orders", path: "orders/purchase-orders", icon: "file-text", module: null, search: "purchase orders" },
        ],
      },
      {
        label: "Customer Portal",
        icon: "users",
        single: true,
        items: [
          { label: "Customer Portal", path: "portal", icon: "users", module: null },
        ],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    key: "accounts",
    name: "Accounts",
    description: "Invoices, payments, banking & GST",
    initials: "AC",
    section: "Operations",
    kind: "product",
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
      {
        label: "Sales",
        icon: "file-text",
        items: [
          { label: "Customers", path: "sales/customers", icon: "building", module: null, search: "customers" },
          { label: "Items", path: "sales/items", icon: "package", module: null, search: "items" },
          { label: "Sales Orders", path: "sales/orders", icon: "clipboard-check", module: null, search: "sales orders" },
          { label: "Invoices", path: "sales/invoices", icon: "file-text", module: null, search: "invoices" },
          { label: "Payments Received", path: "sales/payments", icon: "card", module: null, search: "payments" },
          { label: "Sales Returns", path: "sales/returns", icon: "history", module: null, search: "sales returns" },
          { label: "Credit Notes", path: "sales/credit-notes", icon: "file-text", module: null, search: "credit notes" },
        ],
      },
      {
        label: "Payables",
        icon: "clipboard-check",
        items: [
          { label: "Vendors", path: "payables/vendors", icon: "building", module: null, search: "vendors" },
          { label: "Purchase Orders", path: "payables/purchase-orders", icon: "clipboard-check", module: null, search: "purchase orders" },
          { label: "Bills", path: "payables/bills", icon: "file-text", module: null, search: "bills" },
          { label: "Payment Planner", path: "payables/planner", icon: "calendar", module: null, search: "payment planner due bills" },
          { label: "Payments Made", path: "payables/payments", icon: "card", module: null, search: "payments" },
        ],
      },
      {
        label: "Dealer Payouts",
        icon: "percent",
        items: [
          { label: "Commissions", path: "payouts/commissions", icon: "percent", module: null, search: "commissions" },
        ],
      },
      {
        // Chart of Accounts and GST & Tax Reports hidden until built (the owner, 2026-12-16).
        label: "Banking",
        icon: "building",
        items: [
          { label: "Bank Accounts", path: "banking/accounts", icon: "card", module: null, search: "bank accounts" },
        ],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    key: "inventory",
    name: "Inventory",
    description: "Items, stock, packaging & delivery",
    initials: "IN",
    section: "Operations",
    kind: "product",
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
      {
        label: "Catalog",
        icon: "package",
        items: [
          { label: "Items", path: "catalog/items", icon: "package", module: null, search: "items" },
          { label: "Kits", path: "catalog/kits", icon: "grid", module: null, search: "kits" },
        ],
      },
      {
        label: "Stock Control",
        icon: "database",
        items: [
          { label: "Stock Ledger", path: "stock/ledger", icon: "file-text", module: null, search: "stock ledger" },
          { label: "Stock Adjustments", path: "stock/adjustments", icon: "wrench", module: null, search: "adjustments" },
        ],
      },
      {
        label: "Inbound",
        icon: "clipboard-check",
        items: [
          { label: "Purchase Receives (GRN)", path: "inbound/receives", icon: "clipboard-check", module: null, search: "receives" },
        ],
      },
      {
        label: "Logistics",
        icon: "package",
        items: [
          { label: "Packaging", path: "logistics/packages", icon: "package", module: null, search: "packages" },
          { label: "Shipments & Delivery", path: "logistics/shipments", icon: "compass", module: null, search: "shipments" },
        ],
      },
      {
        // What moved and what the stock is worth (2026-12-23).
        label: "Reports",
        icon: "gauge",
        items: [
          { label: "Stock Summary", path: "reports/stock-summary", icon: "file-text", module: null, search: "items" },
        ],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
      {
        // Inventory's own settings (2026-12-22).
        label: "Stock",
        icon: "database",
        items: [
          { label: "Adjustment Reasons", path: "adjustment-reasons", icon: "wrench", module: null, search: "adjustment reasons" },
        ],
      },
    ],
  },
  {
    key: "procurement",
    name: "Procurement",
    description: "Vendors, purchase orders & bills",
    initials: "PR",
    section: "Operations",
    kind: "product",
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
      {
        label: "Suppliers",
        icon: "building",
        items: [
          { label: "Vendors", path: "suppliers/vendors", icon: "building", module: null, search: "vendors" },
        ],
      },
      {
        label: "Buying",
        icon: "store",
        items: [
          { label: "Purchase Indents", path: "buying/indents", icon: "clipboard-check", module: null, search: "indents" },
          { label: "Purchase Orders", path: "buying/orders", icon: "file-text", module: null, search: "purchase orders" },
          { label: "Vendor Credits", path: "buying/vendor-credits", icon: "file-text", module: null, search: "vendor credits" },
        ],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    key: "sms",
    name: "SMS",
    description: "Service management system",
    initials: "SM",
    section: "Operations",
    kind: "product",
    // ON SMS'S OWN SECTION TREE (`permissions/0056`, 2026-12-24), as DMS is on its.
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", section: "dashboard" }],
      },
      {
        label: "Items",
        icon: "package",
        items: [
          { label: "Items", path: "items", icon: "package", section: "item", search: "items" },
        ],
      },
      {
        label: "Customers",
        icon: "building",
        items: [
          { label: "Customers", path: "customers", icon: "building", section: "customer", search: "customers" },
        ],
      },
      {
        label: "Services",
        icon: "wrench",
        items: [
          { label: "Assets", path: "services/assets", icon: "wrench", section: "asset", search: "assets" },
          { label: "Requests", path: "services/requests", icon: "clipboard-check", section: "request", search: "requests" },
          { label: "Work Orders", path: "services/work-orders", icon: "wrench", section: "work_order", search: "work orders" },
          { label: "Service Appointments", path: "services/appointments", icon: "calendar", section: "service_appointment", search: "appointments" },
          { label: "Service Reports", path: "services/service-reports", icon: "file-text", section: "service_report", search: "service reports" },
          { label: "AMC Plans", path: "services/amc-plans", icon: "file-text", section: "amc_plan", search: "amc plans" },
          { label: "Scheduled Maintenance", path: "services/scheduled-maintenance", icon: "calendar", section: "maintenance_schedule", search: "scheduled maintenance" },
        ],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", section: "user", search: "users" },
          { label: "Roles", path: "roles", icon: "key", section: "role", search: "roles" },
        ],
      },
      {
        // The organisation's own AMC types, with clauses and documents (2026-12-07);
        // SMS's since 2026-12-16 -- the AMC plans that use them are SMS's.
        label: "Masters",
        icon: "database",
        items: [
          { label: "AMC Types", path: "amc-types", icon: "shield-check", section: "amc_type", search: "AMC types" },
        ],
      },
    ],
  },
  {
    key: "hr",
    name: "HR",
    description: "People: employees, attendance & leave",
    initials: "HR",
    section: "Operations",
    kind: "product",
    // Content empty for now (the owner, 2026-12-21): Dashboard only.
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    key: "administration",
    name: "Administration",
    description: "Help desk, reception & the office",
    initials: "AD",
    section: "Operations",
    kind: "product",
    // Content empty for now (the owner, 2026-12-21): Dashboard only.
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    key: "mis",
    name: "MIS",
    description: "Reports & dashboards across the apps",
    initials: "MI",
    section: "Operations",
    kind: "product",
    // Content empty for now (the owner, 2026-12-21): Dashboard only.
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    key: "rnd",
    name: "Research & Development",
    description: "Research projects & product development",
    initials: "RD",
    section: "Operations",
    kind: "product",
    // Content empty for now (the owner, 2026-12-21): Dashboard only.
    nav: [
      {
        label: "Dashboard",
        icon: "gauge",
        single: true,
        items: [{ label: "Dashboard", path: "dashboard", icon: "gauge", module: null }],
      },
    ],
    settings: [
      {
        label: "Users & Roles",
        icon: "users",
        items: [
          { label: "Users", path: "users", icon: "users", module: null, search: "users" },
          { label: "Roles", path: "roles", icon: "key", module: null, search: "roles" },
        ],
      },
    ],
  },
  {
    /*
     * THE ADMIN PANEL (C78). Still an entry here, because the shell draws its
     * name block and sidebar from this catalogue like any app's -- but a
     * settings area, not a product: no launcher tile, reached from the shield
     * in the topbar. The sections below are today's screens, kept until the
     * owner's list of modules and sub-modules replaces them.
     */
    key: "admin",
    name: "Admin panel",
    description: "Dealers, people, billing",
    initials: "AD",
    section: "Platform",
    kind: "settings",
    /*
     * The owner's modules and sub-modules (2026-11-17), drawn as an accordion.
     *
     * EACH SUB-MODULE IS GATED BY ITS OWN SECTION (C79): it shows if `/me`'s
     * tree has it, i.e. if the person holds the `view` of it or of a tab under
     * it. A module shows if any of its sub-modules does. A dealer admin sees
     * Users alone; Profile, Applications and Admins and Roles are about the
     * WHOLE organisation.
     *
     * NO DEALERS HERE: its screen went on 2026-11-25 (Q79). Dealers are
     * territories, managed in Security & Controls -> Territory Management
     * (here since T2b, 2026-12-14).
     */
    nav: [
      { label: "Dashboard", icon: "gauge", comingSoon: true, items: [] },
      {
        label: "Organization",
        icon: "building",
        items: [{ label: "Profile", path: "profile", icon: "building", section: "profile" }],
      },
      {
        label: "App Management",
        icon: "grid",
        items: [
          {
            label: "Applications",
            path: "applications",
            icon: "grid",
            section: "application",
            search: "applications",
          },
        ],
      },
      {
        label: "User Management",
        icon: "user",
        items: [
          { label: "Users", path: "users", icon: "users", section: "user", search: "users" },
          // ONE sub-module, as Zoho has it (the owner, 2026-11-18), with three
          // tabs: Admins, App Admins (greyed out until it has a page), Roles.
          {
            label: "Admins and Roles",
            path: "admins-and-roles",
            icon: "key",
            section: "admins_and_roles",
            search: (tab) => (tab.startsWith("roles") ? "roles" : "admins"),
            tabs: [
              { label: "Admins", path: "", section: "admin" },
              { label: "App Admins", path: "app-admins", section: "app_admin", comingSoon: true },
              { label: "Roles", path: "roles", section: "role" },
            ],
          },
        ],
      },
      {
        // T2b (the owner, 2026-12-14): the organisation's one territory tree,
        // managed here by the owner and Organisation admins -- moved from DMS
        // settings, where Territory Management now points here.
        label: "Security & Controls",
        icon: "shield-check",
        items: [
          {
            label: "Territory Management",
            path: "territories",
            icon: "compass",
            section: "territory",
            search: "territories",
          },
          // The organisation's one position chart (the owner, 2026-12-17; it
          // was DMS settings' Position and Sharing). Organisation-only.
          {
            label: "Position",
            path: "positions",
            icon: "user",
            section: "position",
            search: "positions",
          },
          // The organisation's map, to which every territory is assigned (the
          // owner, 2026-12-22). Organisation-only.
          {
            label: "Geography",
            path: "geography",
            icon: "map-pin",
            section: "geography",
            search: "locations",
          },
        ],
      },
    ],
  },
];

export function findApp(key: string | undefined): AppDefinition | undefined {
  return APP_CATALOG.find((app) => app.key === key);
}

/**
 * The tabs of one sub-module's page, from the catalogue: `tabsOf("admin",
 * "admins-and-roles")`.
 *
 * THROWS if the page is not in the catalogue or has no tabs, rather than
 * returning none: a page with an empty tab row would look like somebody had
 * lost access, when it is a typo in the code.
 */
export function tabsOf(appKey: AppKey, path: string): NavTab[] {
  const item = findApp(appKey)
    ?.nav.flatMap((group) => group.items)
    .find((candidate) => candidate.path === path);
  if (!item?.tabs) throw new Error(`No tabs for ${appKey}/${path} in APP_CATALOG`);
  return item.tabs;
}

/**
 * What the topbar's search box searches at `pathname` ("applications",
 * "admins"), or undefined for the general search. See `NavItem.search`.
 */
export function pageSearchLabel(
  app: AppDefinition | undefined,
  orgSlug: string,
  pathname: string,
): string | undefined {
  const item = currentNavItem(app, orgSlug, pathname);
  if (!item?.search || !app) return undefined;
  if (typeof item.search === "string") return item.search;

  const own = `${sidebarOf(app, orgSlug, pathname).base}${item.path}`;
  return item.search(pathname.slice(own.length).replace(/^\//, ""));
}

/**
 * The sidebar item for the page at `pathname`, if any: the one whose path the
 * address is, or starts with followed by a slash (`users/42` is Users).
 *
 * INSIDE AN APP'S SETTINGS (C78) it is a settings item, read against
 * `/<org>/<app>/settings/` -- the sidebar showing there is the settings one.
 */
export function currentNavItem(
  app: AppDefinition | undefined,
  orgSlug: string,
  pathname: string,
): NavItem | undefined {
  if (!app) return undefined;
  const { base, groups } = sidebarOf(app, orgSlug, pathname);
  if (!pathname.startsWith(base)) return undefined;
  const rest = pathname.slice(base.length);

  return groups
    .flatMap((group) => group.items)
    .find((item) => item.path !== "" && (rest === item.path || rest.startsWith(`${item.path}/`)));
}

/** Which sidebar is showing at `pathname`, and the address its paths are relative to. */
function sidebarOf(
  app: AppDefinition,
  orgSlug: string,
  pathname: string,
): { base: string; groups: NavGroup[] } {
  if (app.settings !== undefined && isInAppSettings(app, orgSlug, pathname)) {
    return { base: `/${orgSlug}/${app.key}/${APP_SETTINGS_SEGMENT}/`, groups: app.settings };
  }
  return { base: `/${orgSlug}/${app.key}/`, groups: app.nav };
}

/** An app as the launcher needs it: what to draw, plus whether it can be opened. */
export interface LauncherApp {
  definition: AppDefinition;
  access: AppAccess;
  /** False when the organisation has not subscribed: visible, but not enterable. */
  enabled: boolean;
}

/**
 * The apps to show this person, in catalog order.
 *
 * THE ONE PLACE THIS RULE LIVES. It is drawn in two places — the launcher page
 * and the topbar dropdown — and a rule copied into two components is a rule
 * that will disagree with itself after somebody edits one of them.
 *
 * IT ANSWERS "WHAT MAY I OPEN", AND NOTHING ELSE. For "what may I give
 * somebody", see `grantableApps()` below — the two look similar and are
 * opposite in the case that matters. Using this one for a grant form is what
 * made an organisation unable to hand out an app it was paying for.
 *
 *   org has not subscribed  -> SHOWN, DISABLED. Someone has to know an app
 *                              exists before they can ask to buy it.
 *   subscribed, no access   -> HIDDEN. That is a permission, and listing it
 *                              tells the person what they are not trusted with.
 *   subscribed and access   -> shown, enterable.
 *
 * An app key the server sends that this frontend has never heard of is skipped
 * rather than crashing the launcher, so the backend can ship a new app before
 * the frontend knows how to draw it.
 */
export function visibleApps(membership: Membership): LauncherApp[] {
  const result: LauncherApp[] = [];

  for (const definition of APP_CATALOG) {
    const access = membership.apps.find((app) => app.key === definition.key);
    if (!access) continue;

    if (access.subscribed && !access.accessible) continue;

    result.push({ definition, access, enabled: access.subscribed && access.accessible });
  }
  return result;
}

/**
 * The apps to draw as tiles in the launcher and rows in the apps panel:
 * `visibleApps()`, products only.
 *
 * A NARROWER LIST, NOT A DIFFERENT RULE. `visibleApps()` still answers "what
 * may I open" -- the shell's route guard asks it, and the Admin panel must
 * stay openable -- so the settings areas are dropped here, where only the
 * drawing is decided, and not there (C78).
 */
export function launcherApps(membership: Membership): LauncherApp[] {
  return visibleApps(membership).filter(
    (app) => app.definition.kind === "product" && app.definition.key !== "crm",
  );
}

/**
 * May this person open the Admin panel? Decides whether the topbar shows the
 * shield. The same entitlement rule as everything else -- `visibleApps()` --
 * so the button and the route guard cannot disagree.
 */
export function canOpenAdminPanel(membership: Membership): boolean {
  return visibleApps(membership).some((app) => app.definition.key === "admin" && app.enabled);
}

/**
 * Whether this person gets the gear for `app`'s settings (C78), and may open them.
 *
 * THE OWNER ONLY, FOR NOW (the owner, 2026-11-23): app settings belong to an
 * app admin, and that role is not designed yet (C82, Q63). When it is, it is
 * added HERE, the one place that answers the question -- the gear, the
 * settings sidebar and the route guard all ask this.
 *
 * Only a product with settings has a gear; the Admin panel has its shield.
 * COURTESY, NOT SECURITY: no settings page asks the server anything yet.
 */
export function canOpenAppSettings(
  membership: Membership,
  app: AppDefinition | undefined,
  access: Access,
): boolean {
  if (app === undefined || app.kind !== "product" || app.settings === undefined) return false;
  // The owner holds everything by rule; anybody else gets in when their role
  // in this app opens at least one settings page (TC2, the owner 2026-12-16).
  return (
    membership.role === "owner" ||
    app.settings.some((group) => group.items.some((item) => allows(access, item)))
  );
}

/** Whether `pathname` is inside `app`'s settings (`/<org>/<app>/settings...`). */
export function isInAppSettings(
  app: AppDefinition | undefined,
  orgSlug: string,
  pathname: string,
): boolean {
  if (app?.settings === undefined) return false;
  const base = `/${orgSlug}/${app.key}/${APP_SETTINGS_SEGMENT}`;
  return pathname === base || pathname.startsWith(`${base}/`);
}

/**
 * The apps an administrator may GIVE somebody: everything this organisation
 * subscribes to.
 *
 * A DIFFERENT QUESTION FROM `visibleApps()`, and the bug that produced this
 * function is the reason to keep them apart. Both dialogs used to build their
 * app checkboxes from the launcher list, which hides an app you are subscribed
 * to but cannot open — correct for a launcher (C22: listing it tells you what
 * you are not trusted with) and a trap for a grant form.
 *
 * WHAT IT COST, found by the owner: they edited themselves, unticked DMS, and
 * DMS vanished from the form. Not only for their own record — for everybody's,
 * because the list was built from the EDITOR's access. An organisation paying
 * for DMS could no longer grant it to anyone, with no error and nothing to
 * click. C41 explicitly permits an owner to "drop what they never open"; it
 * never meant the door opens one way.
 *
 * AN ADMIN GRANTS ON BEHALF OF THE ORGANISATION, not out of their own pocket.
 * A finance admin who has never opened DMS still staffs dealerships with it.
 *
 * NOT SECURITY (C19). The backend refuses a grant for an app with no active
 * subscription — `AppNotSubscribedError`, the other half of C16 — and if the
 * two ever disagree the backend is right.
 */
export function grantableApps(membership: Membership): AppDefinition[] {
  return APP_CATALOG.filter((definition) => {
    // Administration is never granted: it comes with the platform and follows
    // from standing or from a role (C17, C40). It is not sold, so it would
    // fail the subscription test below anyway — excluded by name so the reason
    // is the real one.
    if (definition.key === "admin") return false;

    return membership.apps.find((app) => app.key === definition.key)?.subscribed ?? false;
  });
}
