"""
The permission catalogue, and which role grants what (C42).

THIS IS DATA, NOT A REGISTRY. Permissions live in the database (C44); this
module is the readable statement of what they should be, kept beside the models
so it can be read, diffed and reviewed like anything else. Changing it changes
nothing until a migration applies it.

NO MIGRATION READS THIS FILE ANY MORE (2026-11-05). `0002` and `0003` used to
import it, which made every database built from scratch replay TODAY's lists
inside a migration dated 2026-10-03; they read the frozen
`migrations/_catalogue_2026_10_03.py` now, and a test refuses any migration that
imports this module again.

ADDING A CAPABILITY IS TWO STEPS, and that is the cost C44 accepted: edit the
lists here, then write a NEW migration that carries its own data and applies
the difference, as `0004` does -- never one that imports this file, and never an
edit to an old one. An applied migration is history, and rewriting it leaves
every environment that already ran it silently out of step.

The strings themselves, and the reasoning behind them, are C42.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Permissions: (code, app, module, group, label)
#
# `module` is what makes a screen appear -- a module shows when the role holds at
# least one permission inside it. `group` and `label` are for the Roles page,
# which DISPLAYS a permission rather than checking one (C28).
# ---------------------------------------------------------------------------

PERMISSIONS: list[tuple[str, str, str, str, str]] = [
    # --- Administration -----------------------------------------------------
    #
    # Held by organisation admins through standing, and by the DMS System
    # administrator role narrowed to one dealership (C40). The strings are the
    # same either way: scope decides whose people they reach, not the name.
    # Renamed from `admin.person.*` (and `admin.organization.view`) by
    # `permissions/0018` -- the owner's final list, C79. Same rows, so the roles
    # holding them kept them.
    ("admin.user.view", "admin", "users", "People", "See the people in this organisation"),
    ("admin.user.create", "admin", "users", "People", "Invite somebody"),
    ("admin.user.update", "admin", "users", "People", "Change somebody's access"),
    # Was `admin.person.remove`; the basic Delete for Users since C79
    # (`permissions/0017`). Same row, so the roles holding it kept it.
    ("admin.user.delete", "admin", "users", "People", "Remove somebody"),
    ("admin.user.deactivate", "admin", "users", "People", "Switch somebody off, or back on"),
    (
        "admin.user.resend_invitation",
        "admin",
        "users",
        "People",
        "Send an invitation again",
    ),
    # `admin.dealer.*` WENT with the Dealers screen (`permissions/0026`,
    # 2026-11-25): dealers are territories. `admin.territory.*` CAME BACK with
    # the one tree per organisation (T2b, `permissions/0045`, 2026-12-14):
    # Security & Controls -> Territory Management, held by Organisation admin.
    (
        "admin.territory.view",
        "admin",
        "security_and_controls",
        "Territory Management",
        "See the organisation's territory tree",
    ),
    (
        "admin.territory.create",
        "admin",
        "security_and_controls",
        "Territory Management",
        "Add a territory",
    ),
    (
        "admin.territory.update",
        "admin",
        "security_and_controls",
        "Territory Management",
        "Edit a territory's details, or move it",
    ),
    (
        "admin.territory.set_status",
        "admin",
        "security_and_controls",
        "Territory Management",
        "Close a territory, or reopen it",
    ),
    (
        "admin.territory.delete",
        "admin",
        "security_and_controls",
        "Territory Management",
        "Delete a territory, moving its records and people",
    ),
    # The People tab places people in any app that runs at a territory (T3,
    # `permissions/0046`, 2026-12-14): an Admin panel act, not DMS's.
    (
        "admin.territory.assign_people",
        "admin",
        "security_and_controls",
        "Territory Management",
        "Place people at a territory, in an app that runs there",
    ),
    # Security & Controls -> Position (`permissions/0048`, the owner 2026-12-17):
    # ONE position chart per organisation, every app's people placed on it --
    # it was DMS's own (`dms.position.*`). ORGANISATION-ONLY (below): never
    # given to somebody placed at a territory.
    (
        "admin.position.view",
        "admin",
        "security_and_controls",
        "Position",
        "See the organisation's position chart",
    ),
    ("admin.position.create", "admin", "security_and_controls", "Position", "Add a position"),
    (
        "admin.position.update",
        "admin",
        "security_and_controls",
        "Position",
        "Edit a position, or change whom it reports to",
    ),
    ("admin.position.delete", "admin", "security_and_controls", "Position", "Delete a position"),
    # Security & Controls -> Geography (`permissions/0052`, the owner 2026-12-22):
    # the organisation's map, every territory assigned to one location.
    # ORGANISATION-ONLY (below).
    (
        "admin.geography.view",
        "admin",
        "security_and_controls",
        "Geography",
        "See the organisation's geography tree",
    ),
    ("admin.geography.create", "admin", "security_and_controls", "Geography", "Add a location"),
    (
        "admin.geography.update",
        "admin",
        "security_and_controls",
        "Geography",
        "Rename a location, or move it under another",
    ),
    ("admin.geography.delete", "admin", "security_and_controls", "Geography", "Delete a location"),
    (
        "admin.geography.assign_territories",
        "admin",
        "security_and_controls",
        "Geography",
        "Assign territories to a location",
    ),
    ("admin.role.view", "admin", "roles", "Roles", "Read what each role grants"),
    # The Admin panel's Organization -> Profile page (C78, `permissions/0012`).
    (
        "admin.organization_info.view",
        "admin",
        "organization",
        "Organization",
        "See the organization's profile",
    ),
    # The Admin panel's App Management -> Applications page (C78, `permissions/0013`).
    (
        "admin.application.view",
        "admin",
        "applications",
        "Applications",
        "See the organization's applications",
    ),
    # --- The owner's final Admin panel list (C79, `permissions/0018`) --------
    ("admin.application.create", "admin", "applications", "Applications", "Add apps"),
    (
        "admin.application.view_users",
        "admin",
        "applications",
        "Applications",
        "See an app's members",
    ),
    (
        "admin.application.view_conditional_assignment",
        "admin",
        "applications",
        "Applications",
        "See an app's conditional assignment",
    ),
    ("admin.user.assign_app", "admin", "users", "People", "Give somebody an app"),
    ("admin.user.unassign_app", "admin", "users", "People", "Take an app away from somebody"),
    ("admin.user.disable_app", "admin", "users", "People", "Disable somebody's app"),
    # The app tile's Edit -- the role held in one app. Its own permission, not
    # `admin.user.update` (Edit user: name and email), since `permissions/0019`.
    (
        "admin.user.edit_app",
        "admin",
        "users",
        "People",
        "Change somebody's role in an app",
    ),
    ("admin.admin.view", "admin", "roles", "Admins", "See the organisation's admins"),
    ("admin.admin.assign_admin", "admin", "roles", "Admins", "Make somebody an admin"),
    ("admin.admin.unassign_admin", "admin", "roles", "Admins", "Remove somebody's admin role"),
    ("admin.app_admin.view", "admin", "roles", "App admins", "See the app admins"),
    ("admin.role.create", "admin", "roles", "Roles", "Build a role"),
    ("admin.role.update", "admin", "roles", "Roles", "Edit a role"),
    ("admin.role.delete", "admin", "roles", "Roles", "Delete a role"),
    # --- DMS: Sales ---------------------------------------------------------
    ("dms.enquiry.view", "dms", "sales", "Enquiries", "See enquiries"),
    ("dms.enquiry.create", "dms", "sales", "Enquiries", "Raise an enquiry"),
    ("dms.enquiry.update", "dms", "sales", "Enquiries", "Edit an enquiry"),
    ("dms.enquiry.assign", "dms", "sales", "Enquiries", "Assign an enquiry to somebody"),
    ("dms.enquiry.close", "dms", "sales", "Enquiries", "Close an enquiry"),
    ("dms.quotation.view", "dms", "sales", "Quotations", "See quotations"),
    ("dms.quotation.create", "dms", "sales", "Quotations", "Raise a quotation"),
    ("dms.quotation.update", "dms", "sales", "Quotations", "Edit a quotation"),
    ("dms.quotation.approve", "dms", "sales", "Quotations", "Approve a quotation"),
    ("dms.order.view", "dms", "sales", "Orders", "See orders"),
    ("dms.order.create", "dms", "sales", "Orders", "Raise an order"),
    ("dms.order.confirm", "dms", "sales", "Orders", "Confirm an order"),
    ("dms.customer.view", "dms", "sales", "Customers", "See customers"),
    ("dms.customer.create", "dms", "sales", "Customers", "Add a customer"),
    ("dms.customer.update", "dms", "sales", "Customers", "Edit a customer"),
    # Sales -> Contacts went in `permissions/0034` (2026-12-01): contact persons
    # live inside their customer, under `dms.customer.*`.
    (
        "dms.purchase_order.view",
        "dms",
        "purchase",
        "Purchase Orders",
        "See purchase orders and their history",
    ),
    (
        "dms.purchase_order.create",
        "dms",
        "purchase",
        "Purchase Orders",
        "Make a purchase order",
    ),
    (
        "dms.purchase_order.update",
        "dms",
        "purchase",
        "Purchase Orders",
        "Edit a draft purchase order",
    ),
    (
        "dms.purchase_order.delete",
        "dms",
        "purchase",
        "Purchase Orders",
        "Delete a draft purchase order",
    ),
    (
        "dms.purchase_order.send",
        "dms",
        "purchase",
        "Purchase Orders",
        "Send a purchase order to its vendor",
    ),
    (
        "dms.purchase_order.cancel",
        "dms",
        "purchase",
        "Purchase Orders",
        "Cancel a purchase order",
    ),
    # --- DMS on the section tree (`permissions/0029`, 2026-11-28): what the
    # Sales screens do and nothing checked separately before.
    ("dms.dashboard.view", "dms", "home", "Dashboard", "See the dashboard"),
    ("dms.enquiry.delete", "dms", "sales", "Enquiries", "Delete an enquiry"),
    ("dms.enquiry.add_followup", "dms", "sales", "Enquiries", "Add a follow-up"),
    ("dms.enquiry.edit_followup", "dms", "sales", "Enquiries", "Edit a follow-up"),
    ("dms.enquiry.delete_followup", "dms", "sales", "Enquiries", "Delete a follow-up"),
    ("dms.quotation.delete", "dms", "sales", "Quotations", "Delete a quotation"),
    (
        "dms.quotation.send",
        "dms",
        "sales",
        "Quotations",
        "Send a quotation instead of saving a draft",
    ),
    ("dms.quotation.download", "dms", "sales", "Quotations", "Download a quotation's PDF"),
    ("dms.quotation.print", "dms", "sales", "Quotations", "Print a quotation"),
    # The sales order flow (`permissions/0030`, 2026-11-28): unconfirm became void.
    ("dms.order.void", "dms", "sales", "Orders", "Void a confirmed sales order"),
    ("dms.order.update", "dms", "sales", "Orders", "Edit a draft sales order"),
    ("dms.order.delete", "dms", "sales", "Orders", "Delete a draft sales order"),
    ("dms.quotation.reject", "dms", "sales", "Quotations", "Reject a quotation"),
    # Invoices (`permissions/0032`, 2026-11-30): no draft -- review, create, void.
    ("dms.invoice.view", "dms", "sales", "Invoices", "See invoices"),
    ("dms.invoice.create", "dms", "sales", "Invoices", "Create an invoice"),
    ("dms.invoice.void", "dms", "sales", "Invoices", "Void an invoice"),
    ("dms.techno_commercial.view", "dms", "sales", "Techno-Commercial", "See the documents"),
    ("dms.techno_commercial.create", "dms", "sales", "Techno-Commercial", "Upload a document"),
    ("dms.techno_commercial.update", "dms", "sales", "Techno-Commercial", "Edit a document"),
    ("dms.techno_commercial.delete", "dms", "sales", "Techno-Commercial", "Delete a document"),
    (
        "dms.techno_commercial.download",
        "dms",
        "sales",
        "Techno-Commercial",
        "Download a document",
    ),
    (
        "dms.commission.view",
        "dms",
        "sales",
        "Commissions",
        "See agent commissions and lead fees",
    ),
    ("dms.commission.record_payout", "dms", "sales", "Commissions", "Record an agent payout"),
    # --- DMS: Service -------------------------------------------------------
    #
    # The car-dealer service set -- appointments, job cards, vehicles -- WENT
    # with the old template (`permissions/0050`, the owner 2026-12-17):
    ("dms.ticket.view", "dms", "tech-support", "Tickets", "See support tickets"),
    ("dms.ticket.create", "dms", "tech-support", "Tickets", "Raise a ticket"),
    ("dms.ticket.update", "dms", "tech-support", "Tickets", "Edit a ticket"),
    ("dms.ticket.assign", "dms", "tech-support", "Tickets", "Assign a ticket to somebody"),
    ("dms.ticket.close", "dms", "tech-support", "Tickets", "Close a ticket"),
    # --- DMS: the reference library -----------------------------------------
    #
    # WHY `manage` RATHER THAN `create` AND `delete`, which is the convention
    # everywhere above. There is no screen that lets somebody add a manual and
    # not remove one: the Settings tab shows an upload button and a bin on the
    # same row, to the same audience. Two codes that are always granted and
    # always checked together describe a distinction that does not exist, and
    # the Roles page would show a pair nobody can meaningfully split.
    #
    # The fine-grained verbs above are not decoration -- `dms.order.create`
    # without `dms.order.confirm` is the whole shape of a sales rep -- so this
    # is a deliberate exception where that reasoning does not apply, not a
    # relaxation of C42.
    ("dms.manual.manage", "dms", "tech-support", "Library", "Add or remove user manuals"),
    ("dms.video.manage", "dms", "tech-support", "Library", "Add or remove machine videos"),
    # --- DMS: Tools ---------------------------------------------------------
    (
        "dms.marketing_asset.manage",
        "dms",
        "tools",
        "Marketing",
        "Add or remove marketing material",
    ),
    (
        "dms.calculator.manage",
        "dms",
        "tools",
        "Calculator",
        "Change the capacity calculator's constants",
    ),
    # --- DMS: E-commerce ----------------------------------------------------
    #
    # `dms.store_order.*` WENT (`permissions/0050`, 2026-12-17): DMS's own
    # E-commerce module was retired (session 43).
    #
    # --- SMS (`permissions/0056`, the owner 2026-12-24) ------------------------
    #
    # Its Services were DMS's (`dms.asset.*` ... `dms.service_report.*`, built
    # 2026-12-01 to 12-08) and came with the module when it moved to SMS. The
    # customers, items and AMC types it shows are the records DMS shows too, on
    # SMS's own permissions, so nobody in SMS needs a DMS role.
    ("sms.dashboard.view", "sms", "home", "Dashboard", "See the dashboard"),
    ("sms.item.view", "sms", "items", "Items", "See the item list"),
    ("sms.item.create", "sms", "items", "Items", "Add an item"),
    ("sms.item.update", "sms", "items", "Items", "Edit an item"),
    ("sms.item.deactivate", "sms", "items", "Items", "Mark an item inactive, or active again"),
    ("sms.customer.view", "sms", "customers", "Customers", "See customers"),
    ("sms.customer.create", "sms", "customers", "Customers", "Add a customer"),
    ("sms.customer.update", "sms", "customers", "Customers", "Edit a customer"),
    ("sms.asset.view", "sms", "services", "Assets", "See assets"),
    ("sms.asset.create", "sms", "services", "Assets", "Add an asset"),
    ("sms.asset.update", "sms", "services", "Assets", "Edit an asset"),
    ("sms.asset.delete", "sms", "services", "Assets", "Delete an asset"),
    ("sms.request.view", "sms", "services", "Requests", "See service requests"),
    ("sms.request.create", "sms", "services", "Requests", "Raise a service request"),
    (
        "sms.request.update",
        "sms",
        "services",
        "Requests",
        "Edit a service request and move it along",
    ),
    ("sms.request.delete", "sms", "services", "Requests", "Delete a new service request"),
    ("sms.request.cancel", "sms", "services", "Requests", "Cancel a service request"),
    ("sms.work_order.view", "sms", "services", "Work Orders", "See work orders"),
    (
        "sms.work_order.create",
        "sms",
        "services",
        "Work Orders",
        "Create a work order, or convert a request",
    ),
    (
        "sms.work_order.update",
        "sms",
        "services",
        "Work Orders",
        "Edit a work order and move it along",
    ),
    ("sms.work_order.delete", "sms", "services", "Work Orders", "Delete a new work order"),
    ("sms.work_order.cancel", "sms", "services", "Work Orders", "Cancel a work order"),
    (
        "sms.service_appointment.view",
        "sms",
        "services",
        "Service Appointments",
        "See service appointments",
    ),
    (
        "sms.service_appointment.create",
        "sms",
        "services",
        "Service Appointments",
        "Make a service appointment",
    ),
    (
        "sms.service_appointment.update",
        "sms",
        "services",
        "Service Appointments",
        "Edit a service appointment, or restore a cancelled one",
    ),
    (
        "sms.service_appointment.start",
        "sms",
        "services",
        "Service Appointments",
        "Start a visit",
    ),
    (
        "sms.service_appointment.delete",
        "sms",
        "services",
        "Service Appointments",
        "Delete a scheduled service appointment",
    ),
    (
        "sms.service_appointment.cancel",
        "sms",
        "services",
        "Service Appointments",
        "Cancel a service appointment",
    ),
    ("sms.amc_plan.view", "sms", "services", "AMC Plans", "See AMC plans"),
    ("sms.amc_plan.create", "sms", "services", "AMC Plans", "Make an AMC plan"),
    (
        "sms.amc_plan.update",
        "sms",
        "services",
        "AMC Plans",
        "Edit an AMC plan and take a cancelled one back",
    ),
    (
        "sms.amc_plan.delete",
        "sms",
        "services",
        "AMC Plans",
        "Delete an AMC plan with no visit done",
    ),
    ("sms.amc_plan.cancel", "sms", "services", "AMC Plans", "Cancel an AMC plan"),
    (
        "sms.maintenance_schedule.view",
        "sms",
        "services",
        "Scheduled Maintenance",
        "See scheduled maintenance",
    ),
    (
        "sms.maintenance_schedule.create",
        "sms",
        "services",
        "Scheduled Maintenance",
        "Make a scheduled maintenance",
    ),
    (
        "sms.maintenance_schedule.update",
        "sms",
        "services",
        "Scheduled Maintenance",
        "Edit a scheduled maintenance and take a cancelled one back",
    ),
    (
        "sms.maintenance_schedule.delete",
        "sms",
        "services",
        "Scheduled Maintenance",
        "Delete a scheduled maintenance that has made no work order",
    ),
    (
        "sms.maintenance_schedule.cancel",
        "sms",
        "services",
        "Scheduled Maintenance",
        "Cancel a scheduled maintenance",
    ),
    (
        "sms.service_report.view",
        "sms",
        "services",
        "Service Reports",
        "See service reports and their photos and signatures",
    ),
    (
        "sms.service_report.create",
        "sms",
        "services",
        "Service Reports",
        "Write a service report for a visit in progress",
    ),
    (
        "sms.service_report.update",
        "sms",
        "services",
        "Service Reports",
        "Edit a draft service report: findings, lines and photos",
    ),
    (
        "sms.service_report.sign",
        "sms",
        "services",
        "Service Reports",
        "Sign a service report (technician and customer) and send a sign link",
    ),
    (
        "sms.service_report.reopen",
        "sms",
        "services",
        "Service Reports",
        "Reopen a signed service report",
    ),
    ("sms.user.view", "sms", "users", "Users", "See SMS's users"),
    ("sms.user.create", "sms", "users", "Users", "Invite somebody into SMS"),
    ("sms.user.update", "sms", "users", "Users", "Edit somebody's details and SMS role"),
    ("sms.user.deactivate", "sms", "users", "Users", "Switch somebody's SMS off or back on"),
    ("sms.user.delete", "sms", "users", "Users", "Take SMS away from somebody"),
    ("sms.role.view", "sms", "users", "Roles", "See SMS's roles"),
    ("sms.role.create", "sms", "users", "Roles", "Build an SMS role"),
    ("sms.role.update", "sms", "users", "Roles", "Edit an SMS role"),
    ("sms.role.delete", "sms", "users", "Roles", "Delete an SMS role"),
    ("sms.amc_type.view", "sms", "masters", "AMC Types", "See the AMC types"),
    ("sms.amc_type.create", "sms", "masters", "AMC Types", "Make an AMC type"),
    (
        "sms.amc_type.update",
        "sms",
        "masters",
        "AMC Types",
        "Edit an AMC type, its clauses and documents",
    ),
    ("sms.amc_type.delete", "sms", "masters", "AMC Types", "Delete an AMC type no plan is on"),
    # --- DMS: settings (behind the gear, C78 amended) ------------------------
    #
    # DMS's own Users page (`permissions/0021`, 2026-11-23). Held by DMS's two
    # built-ins, DMS Owner and DMS Admin (2026-12-17); owner only before.
    # Module `users`, not `settings` -- that is Load Master Data.
    ("dms.user.view", "dms", "users", "Users", "See DMS's users"),
    # Invite User on that page (`permissions/0022`, 2026-11-24).
    ("dms.user.create", "dms", "users", "Users", "Invite somebody into DMS"),
    # A row's Edit, Deactivate and Delete (`permissions/0023`, 2026-11-24) -- on
    # the person's DMS, not their account. Owner only too.
    ("dms.user.update", "dms", "users", "Users", "Edit somebody's details and DMS role"),
    ("dms.user.deactivate", "dms", "users", "Users", "Switch somebody's DMS off or back on"),
    ("dms.user.delete", "dms", "users", "Users", "Take DMS away from somebody"),
    # `dms.territory.*` (`permissions/0024`-`0025`) WENT to the Admin panel as
    # `admin.territory.*` (T2b, `permissions/0045`): one tree per organisation.
    # `dms.position.*` (`permissions/0027`) and `dms.sharing.*` (`0029`) WENT
    # too (`permissions/0048`, 2026-12-17): one position chart per organisation,
    # `admin.position.*`; data sharing was retired (T1). Placing a DMS person at
    # a position is still `dms.user.update`.
    # DMS -> Items (`permissions/0028`, 2026-11-27): the master list of what DMS
    # sells, grown from the Product Catalog. Owner only until DMS roles are
    # re-mapped (C73 hold); the quote form reads items on dms.enquiry.view.
    ("dms.item.view", "dms", "items", "Items", "See the item list"),
    ("dms.item.create", "dms", "items", "Items", "Add an item"),
    ("dms.item.update", "dms", "items", "Items", "Edit an item"),
    ("dms.item.deactivate", "dms", "items", "Items", "Mark an item inactive, or active again"),
    # The gear's new pages (`permissions/0029`, 2026-11-28). Owner only, like the
    # rest of the gear: DMS settings -> Roles, Masters -> Bank Accounts.
    ("dms.role.view", "dms", "users", "Roles", "See DMS's roles"),
    ("dms.role.create", "dms", "users", "Roles", "Build a DMS role"),
    ("dms.role.update", "dms", "users", "Roles", "Edit a DMS role"),
    ("dms.role.delete", "dms", "users", "Roles", "Delete a DMS role"),
    ("dms.bank_account.view", "dms", "masters", "Bank Accounts", "See the bank accounts"),
    ("dms.bank_account.create", "dms", "masters", "Bank Accounts", "Add a bank account"),
    ("dms.bank_account.update", "dms", "masters", "Bank Accounts", "Edit a bank account"),
    ("dms.bank_account.delete", "dms", "masters", "Bank Accounts", "Delete a bank account"),
    # Masters -> AMC Types (`permissions/0040`, 2026-12-07): owner only at first.
    ("dms.amc_type.view", "dms", "masters", "AMC Types", "See the AMC types"),
    ("dms.amc_type.create", "dms", "masters", "AMC Types", "Make an AMC type"),
    (
        "dms.amc_type.update",
        "dms",
        "masters",
        "AMC Types",
        "Edit an AMC type, its clauses and documents",
    ),
    ("dms.amc_type.delete", "dms", "masters", "AMC Types", "Delete an AMC type no plan is on"),
    # --- CRM ----------------------------------------------------------------
    #
    # ONE PERMISSION, deliberately. CRM is built after DMS ships, and designing
    # its list now would be guessing -- the same reason E-commerce has none at
    # all. The mechanism is per-app; the list simply is not needed yet.
    ("crm.lead.view", "crm", "leads", "Leads", "See leads"),
]


# ---------------------------------------------------------------------------
# Convenience groups, so the role map below reads as jobs rather than strings.
# ---------------------------------------------------------------------------

# ORGANISATION ONLY (the owner, 2026-12-16; `permissions/0047` sets the flag):
# what only makes sense for the whole organisation. A role holding any of these
# is never given to somebody placed below the organisation -- so a territory
# admin cannot build roles, turn apps on, or add people from the Admin panel.
ORGANISATION_ONLY = [
    "admin.application.create",
    "admin.role.create",
    "admin.role.update",
    "admin.role.delete",
    "admin.user.create",
    # The position chart (`permissions/0048`, the owner 2026-12-17): built and
    # changed at the organisation only, never by a territory.
    "admin.position.view",
    "admin.position.create",
    "admin.position.update",
    "admin.position.delete",
    # The geography tree (`permissions/0052`, the owner 2026-12-22): drawn at
    # the organisation only.
    "admin.geography.view",
    "admin.geography.create",
    "admin.geography.update",
    "admin.geography.delete",
    "admin.geography.assign_territories",
]

# EVERY DMS PERMISSION: what DMS's two built-ins hold (the owner, 2026-12-17;
# `permissions/0049`). A NEW DMS PERMISSION'S MIGRATION ADDS IT TO BOTH, as an
# `admin.*` one is added to Organisation admin.
_ALL_DMS = [code for code, app, *_rest in PERMISSIONS if app == "dms"]
# SMS the same (`permissions/0056`, 2026-12-24): SMS Owner and SMS Admin.
_ALL_SMS = [code for code, app, *_rest in PERMISSIONS if app == "sms"]


# ---------------------------------------------------------------------------
# Roles: code -> (name, app, level, summary, permissions)
#
# The summaries match the ones the frontend already shows. They are copy, not
# data: changing one changes what a person reads when choosing a role.
# ---------------------------------------------------------------------------

ROLES: dict[str, tuple[str, str, str, str, list[str]]] = {
    # DMS SHIPS TWO BUILT-IN ROLES (the owner, 2026-12-17; `permissions/0049`
    # and `0050`): the eight from the car-dealership template went. Everything
    # else is the organisation's own roles, built in DMS settings -> Roles.
    "dms.owner": (
        "DMS Owner",
        "dms",
        "org",
        "The organisation's owner: everything in DMS. Held by the owner alone.",
        # Sign-up gives it to the founding owner (`OWNER_SEED_ROLE`); the
        # services never give it to anybody else.
        _ALL_DMS,
    ),
    "dms.admin": (
        "DMS Admin",
        "dms",
        "org",
        "Runs DMS: every module, its users, roles and settings.",
        # May be given at any territory (the owner, 2026-12-17).
        _ALL_DMS,
    ),
    # SMS'S TWO, AS DMS'S (the owner, 2026-12-24; `permissions/0055`-`0056`).
    "sms.owner": (
        "SMS Owner",
        "sms",
        "org",
        "The organisation's owner: everything in SMS. Held by the owner alone.",
        _ALL_SMS,
    ),
    "sms.admin": (
        "SMS Admin",
        "sms",
        "org",
        "Runs SMS: every module, its users, roles and settings.",
        _ALL_SMS,
    ),
    # THE OTHER WORKING APPS' ADMIN (the owner, 2026-12-24, `permissions/0055`):
    # an app is given with a role, and these had none (Q146). No permissions of
    # their own exist yet, so holding the app is holding everything in it --
    # which is what this role says. Each app's permissions join it when built.
    **{
        f"{app}.admin": (f"{name} Admin", app, "org", f"Runs {name}: everything in it.", [])
        for app, name in (
            ("accounts", "Accounts"),
            ("inventory", "Inventory"),
            ("procurement", "Procurement"),
            ("ecommerce", "E-commerce"),
        )
    },
    "crm.member": (
        "CRM user",
        "crm",
        "org",
        "The whole organisation's contacts and deals.",
        ["crm.lead.view"],
    ),
    "admin.org_admin": (
        "Organisation admin",
        "admin",
        "org",
        "Runs the organisation: its people, dealerships and territories.",
        # EVERY `admin.*` PERMISSION (Q60, answered 2026-11-11: one built-in
        # Administration role). It is today's "admin" standing as a role, so
        # it holds exactly what that standing conferred. Granted in the
        # Administration app, placed at the organisation's root
        # (`permissions/0010`, `organizations/0019`).
        #
        # A NEW `admin.*` PERMISSION MUST BE ADDED HERE AND TO THE ROLE IN THE
        # SAME MIGRATION, or Organisation admins quietly lack it. The owner
        # needs nothing: they hold every permission by rule (C72).
        [code for code, app, *_rest in PERMISSIONS if app == "admin"],
    ),
}
