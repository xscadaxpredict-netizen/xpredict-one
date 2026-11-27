"""
DMS joins the section tree (C79) -- Home, Items, Sales and the gear's modules
(the owner, 2026-11-28: "build permission for this app like the Admin panel,
follow the same pattern"). Site Services, Installation & Tech Support,
E-Commerce and Tools are HELD (the owner: "no build anything for service and
below modules"): no sections, their permissions untouched and unlinked.

WHAT IT WRITES:

1. ELEVEN SPECIAL ACTIONS: add_followup, edit_followup, delete_followup,
   assign, send, download, print, confirm, unconfirm, record_payout, set_status.
2. DMS'S SECTIONS (module -> sub-module -> tab), the sidebar's and the gear's:

       Home                  -> Dashboard
       Items                 -> Items
       Sales                 -> Customers, Enquiries, Quotations, Confirmed Orders,
                                Techno-Commercial, Commissions
       Users & Roles         -> Users, Roles
       Security & Controls   -> Territory Management,
                                Position and Sharing -> Position, Sharing (tabs)
       Masters               -> Bank Accounts

   A section's code is its permissions' middle part (`enquiry` holds
   `dms.enquiry.*`), so the SINGULAR codes already in the database are kept
   and linked -- nothing is renamed.
3. TWENTY-SEVEN NEW PERMISSIONS for what the screens do and nothing checks
   separately today (delete behind `close` / `approve`, follow-ups behind
   `update`, payouts and unconfirm behind `confirm`, ...).
4. EVERY HOME / ITEMS / SALES / GEAR PERMISSION LINKED to its leaf and action.
   Left unlinked, for the clean-up once the held modules are done: the
   car-dealer codes and `dms.enquiry.close` / `.export`, `dms.quotation.approve`
   / `.export`, `dms.order.create` / `.export` (no screen has them).
5. THE BUILT-IN DMS ROLES GET THE NEW CODES MATCHING WHAT THEY CAN DO TODAY, so
   switching the checks changes nothing for anybody: a role holding
   `dms.enquiry.update` gets the three follow-up permissions, one holding
   `dms.order.confirm` gets unconfirm and record payout, and so on (`GRANTS`).
   Every DMS role sees the Dashboard (nothing checked it). The gear's new ones
   (`dms.role.*`, `dms.sharing.*`, `dms.bank_account.*`) are held by NO role:
   the owner alone, like the rest of the gear.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Historical models skip `save()`, so this sets each action's `kind`
itself and builds the tree parent first; `test_actions.py` walks every linked
permission afterwards and applies `save()`'s rules.

Control plane: a plain `migrate`, no `migrate_all_tenants`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, name, display_order) -- all special. After `edit_app` (14).
SPECIAL_ACTIONS = [
    ("add_followup", "Add follow-up", 15),
    ("edit_followup", "Edit follow-up", 16),
    ("delete_followup", "Delete follow-up", 17),
    ("assign", "Assign", 18),
    ("send", "Send", 19),
    ("download", "Download", 20),
    ("print", "Print", 21),
    ("confirm", "Confirm", 22),
    ("unconfirm", "Unconfirm", 23),
    ("record_payout", "Record payout", 24),
    ("set_status", "Close / Reopen", 25),
]

# (code, level, name, parent code, display_order), parents before children.
# Modules 4-7 are left for the held ones (Site Services ... Tools).
SECTIONS = [
    ("home", "module", "Home", None, 1),
    ("dashboard", "sub_module", "Dashboard", "home", 1),
    ("items", "module", "Items", None, 2),
    ("item", "sub_module", "Items", "items", 1),
    ("sales", "module", "Sales", None, 3),
    ("customer", "sub_module", "Customers", "sales", 1),
    ("enquiry", "sub_module", "Enquiries", "sales", 2),
    ("quotation", "sub_module", "Quotations", "sales", 3),
    ("order", "sub_module", "Confirmed Orders", "sales", 4),
    ("techno_commercial", "sub_module", "Techno-Commercial", "sales", 5),
    ("commission", "sub_module", "Commissions", "sales", 6),
    ("users_and_roles", "module", "Users & Roles", None, 10),
    ("user", "sub_module", "Users", "users_and_roles", 1),
    ("role", "sub_module", "Roles", "users_and_roles", 2),
    ("security_and_controls", "module", "Security & Controls", None, 11),
    ("territory", "sub_module", "Territory Management", "security_and_controls", 1),
    ("position_and_sharing", "sub_module", "Position and Sharing", "security_and_controls", 2),
    ("position", "tab", "Position", "position_and_sharing", 1),
    ("sharing", "tab", "Sharing", "position_and_sharing", 2),
    ("masters", "module", "Masters", None, 12),
    ("bank_account", "sub_module", "Bank Accounts", "masters", 1),
]

# (code, module, group, label) -- the old `module` / `group` columns stay filled
# until every DMS permission is on the tree (C79).
NEW = [
    ("dms.dashboard.view", "home", "Dashboard", "See the dashboard"),
    ("dms.enquiry.delete", "sales", "Enquiries", "Delete an enquiry"),
    ("dms.enquiry.add_followup", "sales", "Enquiries", "Add a follow-up"),
    ("dms.enquiry.edit_followup", "sales", "Enquiries", "Edit a follow-up"),
    ("dms.enquiry.delete_followup", "sales", "Enquiries", "Delete a follow-up"),
    ("dms.quotation.delete", "sales", "Quotations", "Delete a quotation"),
    ("dms.quotation.send", "sales", "Quotations", "Send a quotation instead of saving a draft"),
    ("dms.quotation.download", "sales", "Quotations", "Download a quotation's PDF"),
    ("dms.quotation.print", "sales", "Quotations", "Print a quotation"),
    ("dms.order.unconfirm", "sales", "Orders", "Unconfirm an order"),
    ("dms.techno_commercial.view", "sales", "Techno-Commercial", "See the documents"),
    ("dms.techno_commercial.create", "sales", "Techno-Commercial", "Upload a document"),
    ("dms.techno_commercial.update", "sales", "Techno-Commercial", "Edit a document"),
    ("dms.techno_commercial.delete", "sales", "Techno-Commercial", "Delete a document"),
    ("dms.techno_commercial.download", "sales", "Techno-Commercial", "Download a document"),
    ("dms.commission.view", "sales", "Commissions", "See agent commissions and lead fees"),
    ("dms.commission.record_payout", "sales", "Commissions", "Record an agent payout"),
    ("dms.role.view", "users", "Roles", "See DMS's roles"),
    ("dms.role.create", "users", "Roles", "Build a DMS role"),
    ("dms.role.update", "users", "Roles", "Edit a DMS role"),
    ("dms.role.delete", "users", "Roles", "Delete a DMS role"),
    ("dms.sharing.view", "positions", "Sharing", "See how records are shared"),
    ("dms.sharing.update", "positions", "Sharing", "Change how records are shared"),
    ("dms.bank_account.view", "masters", "Bank Accounts", "See the bank accounts"),
    ("dms.bank_account.create", "masters", "Bank Accounts", "Add a bank account"),
    ("dms.bank_account.update", "masters", "Bank Accounts", "Edit a bank account"),
    ("dms.bank_account.delete", "masters", "Bank Accounts", "Delete a bank account"),
]

# Permissions already in the database that go on the tree as they are.
EXISTING = [
    "dms.item.view",
    "dms.item.create",
    "dms.item.update",
    "dms.item.deactivate",
    "dms.customer.view",
    "dms.customer.create",
    "dms.customer.update",
    "dms.enquiry.view",
    "dms.enquiry.create",
    "dms.enquiry.update",
    "dms.enquiry.assign",
    "dms.quotation.view",
    "dms.quotation.create",
    "dms.quotation.update",
    "dms.order.view",
    "dms.order.confirm",
    "dms.user.view",
    "dms.user.create",
    "dms.user.update",
    "dms.user.deactivate",
    "dms.user.delete",
    "dms.territory.view",
    "dms.territory.create",
    "dms.territory.update",
    "dms.territory.set_status",
    "dms.territory.delete",
    "dms.position.view",
    "dms.position.create",
    "dms.position.update",
    "dms.position.delete",
]

# A role holding the KEY today gets the VALUES: what that one check let it do.
GRANTS = {
    "dms.enquiry.update": [
        "dms.enquiry.add_followup",
        "dms.enquiry.edit_followup",
        "dms.enquiry.delete_followup",
    ],
    "dms.enquiry.close": ["dms.enquiry.delete"],
    "dms.quotation.approve": ["dms.quotation.delete"],
    "dms.quotation.view": [
        "dms.quotation.download",
        "dms.quotation.print",
        "dms.commission.view",
    ],
    "dms.quotation.create": ["dms.quotation.send", "dms.techno_commercial.create"],
    "dms.quotation.update": ["dms.techno_commercial.update"],
    "dms.enquiry.view": [
        "dms.order.view",
        "dms.techno_commercial.view",
        "dms.techno_commercial.download",
    ],
    "dms.order.confirm": [
        "dms.order.unconfirm",
        "dms.commission.record_payout",
        # Deleting a document was managers' and admins' (`is_manager_or_admin`).
        "dms.techno_commercial.delete",
    ],
}
EVERY_DMS_ROLE = ["dms.dashboard.view"]


def add(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")

    for code, name, order in SPECIAL_ACTIONS:
        Action.objects.update_or_create(
            code=code, defaults={"name": name, "kind": "special", "display_order": order}
        )

    made = {}
    for code, level, name, parent, order in SECTIONS:
        made[code], _ = AppSection.objects.update_or_create(
            app_id=DMS,
            code=code,
            defaults={
                "level": level,
                "name": name,
                "parent": made[parent] if parent else None,
                "display_order": order,
            },
        )

    for code, module, group, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={"app_id": DMS, "module": module, "group": group, "label": label},
        )

    for code in [*EXISTING, *(code for code, *_rest in NEW)]:
        _app, section, action = code.split(".")
        linked = Permission.objects.filter(code=code).update(
            section=made[section], action_id=action
        )
        if linked != 1:
            raise RuntimeError(f"0029 expected one permission {code!r}, found {linked}.")

    by_code = {p.code: p for p in Permission.objects.filter(app_id=DMS)}
    for role in Role.objects.filter(app_id=DMS):
        held = set(
            RolePermission.objects.filter(role=role).values_list("permission__code", flat=True)
        )
        gained = set(EVERY_DMS_ROLE)
        for source, codes in GRANTS.items():
            if source in held:
                gained.update(codes)
        for code in sorted(gained - held):
            RolePermission.objects.get_or_create(role=role, permission=by_code[code])


def remove(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    new = [code for code, *_rest in NEW]
    # A role's row PROTECTS its permission, so the grants go first.
    RolePermission.objects.filter(permission__code__in=new).delete()
    Permission.objects.filter(code__in=new).delete()
    Permission.objects.filter(code__in=EXISTING).update(section=None, action=None)
    # Children before parents: a section with sections under it is protected.
    for code, *_rest in reversed(SECTIONS):
        AppSection.objects.filter(app_id=DMS, code=code).delete()
    Action.objects.filter(code__in=[code for code, *_rest in SPECIAL_ACTIONS]).delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0028_dms_item")]

    operations = [migrations.RunPython(add, remove)]
