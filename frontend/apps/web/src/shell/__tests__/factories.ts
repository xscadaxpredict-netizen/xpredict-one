/**
 * Builders for `/me` responses, and for the role catalogue.
 *
 * Tests describe only what they are about — "a dealer salesperson with Sales"
 * — and inherit the rest. Hand-written literals in every test mean adding one
 * field to `Me` breaks twenty tests, and the usual fix is a copy-paste that
 * quietly grants access the test never meant to grant.
 */

import type { Role } from "../admin/api/roles";
import type { AdminRole, AppAccess, AppKey, AppModule, Me, Membership } from "../api/auth";

export function appAccess(key: AppKey, overrides: Partial<AppAccess> = {}): AppAccess {
  return {
    key,
    subscribed: true,
    accessible: true,
    summary: null,
    modules: [],
    permissions: [],
    role: null,
    places: [],
    ...overrides,
  };
}

/**
 * Modules with no sub-modules — DMS's shape until it moves onto the section
 * tree (C79): `modulesOf("sales", "service")`.
 */
export function modulesOf(...codes: string[]): AppModule[] {
  return codes.map((code) => ({ code, sub_modules: [] }));
}

/**
 * DMS's whole tree as `/me` sends the owner (`permissions/0029`, 2026-11-28):
 * Home, Items, Sales and the gear on the section tree, then the HELD modules'
 * old words with no sub-modules.
 */
export const DMS_TREE: AppModule[] = [
  { code: "home", sub_modules: [{ code: "dashboard", tabs: [] }] },
  { code: "items", sub_modules: [{ code: "item", tabs: [] }] },
  {
    code: "sales",
    sub_modules: [
      { code: "customer", tabs: [] },
      { code: "contact", tabs: [] },
      { code: "enquiry", tabs: [] },
      { code: "quotation", tabs: [] },
      { code: "order", tabs: [] },
      { code: "invoice", tabs: [] },
      { code: "techno_commercial", tabs: [] },
      { code: "commission", tabs: [] },
    ],
  },
  // Purchase -> Purchase Orders (`permissions/0044`, 2026-12-11): after Sales.
  { code: "purchase", sub_modules: [{ code: "purchase_order", tabs: [] }] },
  // Services -> Assets (`permissions/0032`, 2026-12-01).
  {
    code: "users_and_roles",
    sub_modules: [
      { code: "user", tabs: [] },
      { code: "role", tabs: [] },
    ],
  },
  // Security & Controls is the Admin panel's now: Territory Management (T2b)
  // and Position (`permissions/0048`, 2026-12-17) went there.
  {
    code: "masters",
    sub_modules: [
      { code: "bank_account", tabs: [] },
      { code: "amc_type", tabs: [] },
    ],
  },
  ...modulesOf("ecommerce", "service", "tech-support", "tools"),
];

/** Every permission on DMS's section tree: the owner holds them all, by rule. */
export const DMS_TREE_PERMISSIONS: string[] = [
  "dms.dashboard.view",
  "dms.item.view",
  "dms.item.create",
  "dms.item.update",
  "dms.item.deactivate",
  "dms.customer.view",
  "dms.customer.create",
  "dms.customer.update",
  "dms.contact.view",
  "dms.contact.create",
  "dms.contact.update",
  "dms.contact.delete",
  "dms.enquiry.view",
  "dms.enquiry.create",
  "dms.enquiry.update",
  "dms.enquiry.delete",
  "dms.enquiry.add_followup",
  "dms.enquiry.edit_followup",
  "dms.enquiry.delete_followup",
  "dms.enquiry.assign",
  "dms.quotation.view",
  "dms.quotation.create",
  "dms.quotation.update",
  "dms.quotation.delete",
  "dms.quotation.send",
  "dms.quotation.download",
  "dms.quotation.print",
  "dms.quotation.reject",
  "dms.order.view",
  "dms.order.create",
  "dms.order.update",
  "dms.order.delete",
  "dms.order.confirm",
  "dms.order.void",
  "dms.purchase_order.view",
  "dms.purchase_order.create",
  "dms.purchase_order.update",
  "dms.purchase_order.delete",
  "dms.purchase_order.send",
  "dms.purchase_order.cancel",
  "dms.invoice.view",
  "dms.invoice.create",
  "dms.invoice.void",
  "dms.techno_commercial.view",
  "dms.techno_commercial.create",
  "dms.techno_commercial.update",
  "dms.techno_commercial.delete",
  "dms.techno_commercial.download",
  "dms.commission.view",
  "dms.commission.record_payout",
  "dms.user.view",
  "dms.user.create",
  "dms.user.update",
  "dms.user.deactivate",
  "dms.user.delete",
  "dms.role.view",
  "dms.role.create",
  "dms.role.update",
  "dms.role.delete",
  "dms.territory.view",
  "dms.territory.create",
  "dms.territory.update",
  "dms.territory.set_status",
  "dms.territory.delete",
  "dms.sharing.view",
  "dms.sharing.update",
  "dms.bank_account.view",
  "dms.bank_account.create",
  "dms.bank_account.update",
  "dms.bank_account.delete",
  "dms.amc_type.view",
  "dms.amc_type.create",
  "dms.amc_type.update",
  "dms.amc_type.delete",
  // Calculator Constants' page gate (TC2): the owner holds it by rule.
  "dms.calculator.manage",
];

/**
 * The Admin panel's whole tree, in menu order, as `/me` sends an owner or an
 * organisation admin (C79, `permissions/0017`-`0018`).
 */
export const ADMIN_PANEL_TREE: AppModule[] = [
  { code: "organization", sub_modules: [{ code: "profile", tabs: ["organization_info"] }] },
  { code: "app_management", sub_modules: [{ code: "application", tabs: [] }] },
  {
    code: "user_management",
    sub_modules: [
      { code: "user", tabs: [] },
      { code: "admins_and_roles", tabs: ["admin", "app_admin", "role"] },
    ],
  },
  // Security & Controls -> Territory Management (T2b, `permissions/0045`),
  // Position (`permissions/0048`, 2026-12-17) and Geography (`permissions/0052`,
  // 2026-12-22).
  {
    code: "security_and_controls",
    sub_modules: [
      { code: "territory", tabs: [] },
      { code: "position", tabs: [] },
      { code: "geography", tabs: [] },
    ],
  },
];

/** Users alone, under User Management: what `/me` sends a dealer admin (C79). */
export const USERS_ONLY_TREE: AppModule[] = [
  { code: "user_management", sub_modules: [{ code: "user", tabs: [] }] },
];

/**
 * The Admin panel role that goes with a standing word (C89), for factories:
 * the owner and the built-in Organization Admin by name, a member none. A
 * custom role is "AU Admin", the custom role the role tests use.
 */
export function panelRoleFor(role: "owner" | "admin" | "custom"): AdminRole {
  if (role === "owner") return { code: "owner", name: "Organization Owner" };
  if (role === "admin") return { code: "admin.org_admin", name: "Organization Admin" };
  return { code: "admin.custom_abc", name: "AU Admin" };
}

export function adminRoleFor(role: Membership["role"]): AdminRole | null {
  return role === "member" ? null : panelRoleFor(role);
}

export function membership(overrides: Partial<Membership> = {}): Membership {
  const built: Membership = {
    org_id: "org-1",
    org_name: "Acme Motors",
    org_slug: "acme-motors",
    role: "member",
    unit_id: null,
    unit_name: null,
    // Ready by default, because almost every test is about something else.
    // The not-ready case is the exception and says so where it is used.
    is_ready: true,
    // Same reasoning (C63): an open dealership is the ordinary case, and the
    // tests about a closed one set it where it matters.
    unit_closed: false,
    territory: null,
    territory_admin: false,
    apps: [],
    ...overrides,
  };
  // AS THE REAL `/me` DOES (2026-11-24): the Admin panel role is the admin
  // app's own `role` -- the owner's or an organisation admin's, from their
  // standing. A test that sets the app's role itself keeps it.
  const panelRole = adminRoleFor(built.role);
  return {
    ...built,
    apps: built.apps.map((app) =>
      app.key === "admin" && app.role === null ? { ...app, role: panelRole } : app,
    ),
  };
}

export function me(overrides: Partial<Me> = {}): Me {
  return {
    id: "user-1",
    email: "anita.f@acmemotors.in",
    first_name: "Anita",
    last_name: "Fernandes",
    memberships: [membership()],
    ...overrides,
  };
}

/** A dealer salesperson: DMS only, Sales only, no Administration. */
export function salespersonMembership(): Membership {
  return membership({
    role: "member",
    unit_id: "unit-1",
    unit_name: "Chennai — Guindy",
    apps: [
      appAccess("dms", {
        // Sales -> Enquiries on DMS's section tree (`permissions/0029`).
        modules: [{ code: "sales", sub_modules: [{ code: "enquiry", tabs: [] }] }],
        permissions: ["dms.enquiry.view", "dms.enquiry.create"],
      }),
      appAccess("crm", { accessible: false }),
      appAccess("ecommerce", { subscribed: false, accessible: false }),
      appAccess("admin", { accessible: false }),
    ],
  });
}

/**
 * An organisation owner: everything the organisation pays for.
 *
 * The permission lists here are deliberate SUBSETS — the real `/me` sends an
 * owner 33 DMS permissions and all 11 `admin.*` ones. Every string present is
 * a real one from the catalogue, which is the part that matters: a test that
 * grants an invented permission proves nothing about the product.
 */
export function ownerMembership(): Membership {
  return membership({
    role: "owner",
    apps: [
      appAccess("dms", {
        // What the real `/me` sends the owner for DMS's tree (`permissions/0029`).
        modules: DMS_TREE,
        permissions: DMS_TREE_PERMISSIONS,
      }),
      appAccess("crm"),
      appAccess("ecommerce", { subscribed: false, accessible: false }),
      /*
       * Three modules, not five: `billing` and `audit` are out of the first
       * release (C38) and simply are not granted. The factory follows the fake
       * `/me`, so a test written against it describes the product that ships.
       */
      appAccess("admin", {
        modules: ADMIN_PANEL_TREE,
        permissions: [
          // Seeing the Users list: Assign users picks from it (C81).
          "admin.user.view",
          "admin.user.create",
          // The Users ⋮ checks each act (Edit, Deactivate, Delete); the real
          // `/me` sends the owner every permission by rule.
          "admin.user.update",
          "admin.user.deactivate",
          "admin.user.delete",
          "admin.user.resend_invitation",
          "admin.dealer.create",
          "admin.dealer.update",
          "admin.dealer.set_status",
          "admin.role.view",
          // Assign applications (C83), and the Applications panel's two tabs
          // (C79): the owner holds them by rule.
          "admin.user.assign_app",
          "admin.application.view_users",
          "admin.application.view_conditional_assignment",
        ],
      }),
    ],
  });
}

/** SMS's whole tree as `/me` sends the owner (`permissions/0056`, 2026-12-24). */
export const SMS_TREE: AppModule[] = [
  { code: "home", sub_modules: [{ code: "dashboard", tabs: [] }] },
  { code: "items", sub_modules: [{ code: "item", tabs: [] }] },
  { code: "customers", sub_modules: [{ code: "customer", tabs: [] }] },
  {
    code: "services",
    sub_modules: [
      { code: "asset", tabs: [] },
      { code: "request", tabs: [] },
      { code: "work_order", tabs: [] },
      { code: "service_appointment", tabs: [] },
      { code: "service_report", tabs: [] },
      { code: "amc_plan", tabs: [] },
      { code: "maintenance_schedule", tabs: [] },
    ],
  },
  {
    code: "users_and_roles",
    sub_modules: [
      { code: "user", tabs: [] },
      { code: "role", tabs: [] },
    ],
  },
  { code: "masters", sub_modules: [{ code: "amc_type", tabs: [] }] },
];

/** Every SMS permission: SMS Owner and SMS Admin hold them all. */
export const SMS_PERMISSIONS: string[] = [
  "sms.dashboard.view",
  "sms.item.view",
  "sms.item.create",
  "sms.item.update",
  "sms.item.deactivate",
  "sms.customer.view",
  "sms.customer.create",
  "sms.customer.update",
  "sms.asset.view",
  "sms.asset.create",
  "sms.asset.update",
  "sms.asset.delete",
  "sms.request.view",
  "sms.request.create",
  "sms.request.update",
  "sms.request.delete",
  "sms.request.cancel",
  "sms.work_order.view",
  "sms.work_order.create",
  "sms.work_order.update",
  "sms.work_order.delete",
  "sms.work_order.cancel",
  "sms.service_appointment.view",
  "sms.service_appointment.create",
  "sms.service_appointment.update",
  "sms.service_appointment.start",
  "sms.service_appointment.delete",
  "sms.service_appointment.cancel",
  "sms.service_report.view",
  "sms.service_report.create",
  "sms.service_report.update",
  "sms.service_report.sign",
  "sms.service_report.reopen",
  "sms.amc_plan.view",
  "sms.amc_plan.create",
  "sms.amc_plan.update",
  "sms.amc_plan.delete",
  "sms.amc_plan.cancel",
  "sms.maintenance_schedule.view",
  "sms.maintenance_schedule.create",
  "sms.maintenance_schedule.update",
  "sms.maintenance_schedule.delete",
  "sms.maintenance_schedule.cancel",
  "sms.user.view",
  "sms.user.create",
  "sms.user.update",
  "sms.user.deactivate",
  "sms.user.delete",
  "sms.role.view",
  "sms.role.create",
  "sms.role.update",
  "sms.role.delete",
  "sms.amc_type.view",
  "sms.amc_type.create",
  "sms.amc_type.update",
  "sms.amc_type.delete",
];

/**
 * Somebody holding SMS with exactly these permissions: the tree is what `/me`
 * makes of them -- a section is there with its `view`, and what is above it.
 */
export function smsAccessWith(...permissions: string[]): AppAccess {
  const seen = (code: string) => permissions.includes(`sms.${code}.view`);
  const modules = SMS_TREE.map((module) => ({
    ...module,
    sub_modules: module.sub_modules.filter((sub) => seen(sub.code)),
  })).filter((module) => module.sub_modules.length > 0);
  return appAccess("sms", { modules, permissions });
}

/**
 * The owner with SMS too: Services lives in SMS only since 2026-12-16 (the
 * owner), so the Services tests open it there.
 */
export function ownerWithApps(...keys: AppKey[]): Membership {
  const owner = ownerMembership();
  return { ...owner, apps: [...owner.apps, ...keys.map((key) => appAccess(key))] };
}

export function smsOwnerMembership(): Membership {
  const owner = ownerMembership();
  return { ...owner, apps: [...owner.apps, smsAccessWith(...SMS_PERMISSIONS)] };
}

/**
 * A dealer admin: Administration is open to them, but only its Users module
 * and only for their own dealer (C23). They can grant DMS and nothing else.
 *
 * STANDING IS `member`, NOT `admin` (C40). This read `role: "admin"` with a
 * dealership attached, which was correct under C31 and is now a row the
 * database REFUSES outright — `membership_org_standing_has_no_unit` requires
 * `unit_id IS NULL` for anything above `member`. What makes this person an
 * admin is holding the DMS System administrator role, which grants
 * `admin.user.*`; nothing is written into their standing.
 *
 * That is also why the permissions are spelled out here rather than left
 * empty: they are now the ONLY thing that distinguishes a dealer admin from a
 * salesperson, so a factory without them describes neither.
 */
export function dealerAdminMembership(): Membership {
  return membership({
    role: "member",
    unit_id: "unit-2",
    unit_name: "Bangalore — Whitefield",
    apps: [
      appAccess("dms", {
        modules: modulesOf("sales", "service"),
        permissions: ["dms.enquiry.view", "dms.jobcard.view"],
      }),
      appAccess("crm", { accessible: false }),
      appAccess("ecommerce", { subscribed: false, accessible: false }),
      appAccess("admin", {
        modules: USERS_ONLY_TREE,
        permissions: [
          "admin.user.view",
          "admin.user.create",
          "admin.user.update",
          "admin.user.delete",
          "admin.user.deactivate",
          "admin.user.resend_invitation",
        ],
      }),
    ],
  });
}

/**
 * The nine built-in roles, in the order Django sends them.
 *
 * THE ORDER IS PART OF THE CONTRACT, not incidental. `rolesFor()` preserves
 * whatever order it is given, so this list is what a picker shows --- and the
 * alphabet gets it wrong, which is why `Role.display_order` exists on the
 * backend. Manager and System administrator sit together because C36 split
 * them into a pair, and Technician precedes Tech support because sorting them
 * the other way reads like a typo.
 *
 * IT MIRRORS `backend/core/permissions/catalogue.py` BY HAND, and nothing
 * checks that the two agree --- C43 removed the generated client, so this is
 * the same trade every other hand-written type in the frontend makes. The
 * backend pins the same order in `test_roles_api.py`; if these two ever
 * disagree, that test and this factory are where to look.
 *
 * It exists because `fetchRoles` reads Django now. Tests that open a role
 * picker used to get this list from the fake for free; they have to supply it
 * themselves, which is the correct shape anyway --- a test that needs a role
 * catalogue should say which one.
 */
export function roleCatalogue(): Role[] {
  return [
    {
      code: "dms.manager",
      name: "Manager",
      app: "dms",
      level: "unit",
      summary: "Everything at this dealer except its user accounts.",
      administers: false,
      territory_id: null,
      shared: false,
    },
    {
      code: "dms.system_admin",
      name: "System administrator",
      app: "dms",
      level: "unit",
      summary: "Creates user profiles and assigns roles at this dealer.",
      // The only role that administers, and derived on the server from
      // whether it grants any `admin.*` permission (C40, C44).
      administers: true,
      territory_id: null,
      shared: false,
    },
    {
      code: "dms.sales_representative",
      name: "Sales representative",
      app: "dms",
      level: "unit",
      summary: "Enquiries, quotations, orders and follow-ups.",
      administers: false,
      territory_id: null,
      shared: false,
    },
    {
      code: "dms.service_advisor",
      name: "Service advisor",
      app: "dms",
      level: "unit",
      summary: "Books appointments and raises job cards.",
      administers: false,
      territory_id: null,
      shared: false,
    },
    {
      code: "dms.technician",
      name: "Technician",
      app: "dms",
      level: "unit",
      summary: "Carries out the work recorded on job cards.",
      administers: false,
      territory_id: null,
      shared: false,
    },
    {
      code: "dms.tech_support",
      name: "Tech support",
      app: "dms",
      level: "unit",
      summary: "Support tickets.",
      administers: false,
      territory_id: null,
      shared: false,
    },
    {
      code: "dms.fleet_viewer",
      name: "Fleet viewer",
      app: "dms",
      level: "org",
      summary: "Reads every dealership. Changes nothing.",
      administers: false,
      territory_id: null,
      shared: false,
    },
    {
      code: "dms.group_operations",
      name: "Group operations",
      app: "dms",
      level: "org",
      summary: "Works across every dealership, not just one.",
      administers: false,
      territory_id: null,
      shared: false,
    },
    {
      code: "crm.member",
      name: "CRM user",
      app: "crm",
      level: "org",
      summary: "The whole organisation's contacts and deals.",
      administers: false,
      territory_id: null,
      shared: false,
    },
  ];
}

/**
 * THE CUSTOMER'S OTHER FIELDS (Zoho Inventory's Customer, 2026-12-01), blank:
 * spread into a fixture that only cares about the name, email and addresses.
 */
export const CUSTOMER_EXTRAS = {
  customer_type: "BUSINESS" as const,
  company_name: "",
  work_phone: "",
  mobile: "",
  gst_treatment: "" as const,
  gstin: "",
  place_of_supply: "",
  pan: "",
  payment_terms: "" as const,
  website: "",
};

/** A blank customer address block (attention and phone included). */
export const BLANK_CUSTOMER_ADDRESS = {
  attention: "",
  street1: "",
  street2: "",
  city: "",
  state: "",
  zip_code: "",
  country: "",
  phone: "",
};

/** A contact person with only a name and the ways to reach them; the primary unless told. */
export function contactPerson(
  id: string,
  firstName: string,
  email = "",
  mobile = "",
  isPrimary = true,
) {
  return {
    id,
    salutation: "",
    first_name: firstName,
    last_name: "",
    name: firstName,
    email,
    work_phone: "",
    mobile,
    phone: mobile,
    designation: "",
    department: "",
    is_primary: isPrimary,
  };
}

/** A whole customer for a fixture that needs one but does not look at it. */
export function aCustomer(id = "c1", name = "Acme Foods") {
  return {
    id,
    name,
    email: "",
    ...CUSTOMER_EXTRAS,
    billing_address: BLANK_CUSTOMER_ADDRESS,
    shipping_address: BLANK_CUSTOMER_ADDRESS,
    contacts: [],
    created_at: "",
  };
}

/**
 * An Admin panel role's place in the order (2026-12-23), as the owner sees a
 * role on its own in the list. Spread into a `PanelRole` fixture.
 */
export const ROLE_ORDER = {
  order: 2,
  below_yours: true,
  editable: true,
  can_move_up: false,
  can_move_down: false,
};
