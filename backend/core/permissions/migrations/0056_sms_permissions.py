"""
SMS'S OWN PERMISSIONS AND ITS TWO BUILT-IN ROLES (the owner, 2026-12-24; plan
step 2, "SMS works like DMS").

1. THE SERVICES PERMISSIONS LEAVE DMS. Services moved from DMS to SMS on
   2026-12-16 with no permissions at all. The 34 it had (`dms.asset.*`,
   `dms.request.*`, `dms.work_order.*`, `dms.service_appointment.*`,
   `dms.service_report.*`, `dms.amc_plan.*`, `dms.maintenance_schedule.*`)
   become `sms.*`, and DMS's module "Services" goes from its section tree --
   nothing in DMS has asked for them since the move.
2. SMS'S OWN for what it shows beside Services: Dashboard, Items, Customers,
   AMC Types (DMS keeps its own: its quotes and orders use them), and its Users
   and Roles. 55 in all, on SMS's own section tree, in the order of its menu.
3. "SMS Owner" (the owner's alone, as DMS Owner) and SMS Admin (`0055`) hold
   every one. EVERY LATER MIGRATION THAT ADDS AN SMS PERMISSION ADDS IT TO BOTH;
   `tests/test_sms_builtin_roles.py` fails if one forgets.

A DMS ROLE THAT HELD SOME OF THE 34 LOSES THEM, a custom one included: a DMS
role cannot hold another app's permission. Such a role is made again in SMS.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`. IDEMPOTENT. The reverse puts the
34 back in DMS and gives them to DMS's two built-ins.
"""

from __future__ import annotations

from django.db import migrations

DMS, SMS = "dms", "sms"

# Services' sub-modules, in the order of the menu: (leaf, name, [(action, label)]).
SERVICES = [
    (
        "asset",
        "Assets",
        [
            ("view", "See assets"),
            ("create", "Add an asset"),
            ("update", "Edit an asset"),
            ("delete", "Delete an asset"),
        ],
    ),
    (
        "request",
        "Requests",
        [
            ("view", "See service requests"),
            ("create", "Raise a service request"),
            ("update", "Edit a service request and move it along"),
            ("delete", "Delete a new service request"),
            ("cancel", "Cancel a service request"),
        ],
    ),
    (
        "work_order",
        "Work Orders",
        [
            ("view", "See work orders"),
            ("create", "Create a work order, or convert a request"),
            ("update", "Edit a work order and move it along"),
            ("delete", "Delete a new work order"),
            ("cancel", "Cancel a work order"),
        ],
    ),
    (
        "service_appointment",
        "Service Appointments",
        [
            ("view", "See service appointments"),
            ("create", "Make a service appointment"),
            ("update", "Edit a service appointment and move it along"),
            ("delete", "Delete a scheduled service appointment"),
            ("cancel", "Cancel a service appointment"),
        ],
    ),
    (
        "service_report",
        "Service Reports",
        [
            ("view", "See service reports and their photos and signatures"),
            ("create", "Write a service report for a visit in progress"),
            ("update", "Edit a draft service report: findings, lines and photos"),
            ("sign", "Sign a service report (technician and customer) and send a sign link"),
            ("reopen", "Reopen a signed service report"),
        ],
    ),
    (
        "amc_plan",
        "AMC Plans",
        [
            ("view", "See AMC plans"),
            ("create", "Make an AMC plan"),
            ("update", "Edit an AMC plan and take a cancelled one back"),
            ("delete", "Delete an AMC plan with no visit done"),
            ("cancel", "Cancel an AMC plan"),
        ],
    ),
    (
        "maintenance_schedule",
        "Scheduled Maintenance",
        [
            ("view", "See scheduled maintenance"),
            ("create", "Make a scheduled maintenance"),
            ("update", "Edit a scheduled maintenance and take a cancelled one back"),
            ("delete", "Delete a scheduled maintenance that has made no work order"),
            ("cancel", "Cancel a scheduled maintenance"),
        ],
    ),
]

# SMS's other modules: (module (code, name, order, `Permission.module`), leaves as above).
OWN = [
    (
        ("home", "Home", 1, "home"),
        [
            (
                "dashboard",
                "Dashboard",
                [
                    ("view", "See the dashboard"),
                ],
            ),
        ],
    ),
    (
        ("items", "Items", 2, "items"),
        [
            (
                "item",
                "Items",
                [
                    ("view", "See the item list"),
                    ("create", "Add an item"),
                    ("update", "Edit an item"),
                    ("deactivate", "Mark an item inactive, or active again"),
                ],
            ),
        ],
    ),
    (
        ("customers", "Customers", 3, "customers"),
        [
            (
                "customer",
                "Customers",
                [
                    ("view", "See customers"),
                    ("create", "Add a customer"),
                    ("update", "Edit a customer"),
                ],
            ),
        ],
    ),
    (
        ("users_and_roles", "Users & Roles", 10, "users"),
        [
            (
                "user",
                "Users",
                [
                    ("view", "See SMS's users"),
                    ("create", "Invite somebody into SMS"),
                    ("update", "Edit somebody's details and SMS role"),
                    ("deactivate", "Switch somebody's SMS off or back on"),
                    ("delete", "Take SMS away from somebody"),
                ],
            ),
            (
                "role",
                "Roles",
                [
                    ("view", "See SMS's roles"),
                    ("create", "Build an SMS role"),
                    ("update", "Edit an SMS role"),
                    ("delete", "Delete an SMS role"),
                ],
            ),
        ],
    ),
    (
        ("masters", "Masters", 12, "masters"),
        [
            (
                "amc_type",
                "AMC Types",
                [
                    ("view", "See the AMC types"),
                    ("create", "Make an AMC type"),
                    ("update", "Edit an AMC type, its clauses and documents"),
                    ("delete", "Delete an AMC type no plan is on"),
                ],
            ),
        ],
    ),
]

ROLES = [
    (
        "sms.owner",
        "SMS Owner",
        0,
        "The organisation's owner: everything in SMS. Held by the owner alone.",
    ),
    ("sms.admin", "SMS Admin", 1, "Runs SMS: every module, its users, roles and settings."),
]


def _module(apps, app, code, name, order):
    section, _ = apps.get_model("permissions", "AppSection").objects.update_or_create(
        app_id=app,
        code=code,
        defaults={"level": "module", "name": name, "parent": None, "display_order": order},
    )
    return section


def _add(apps, app, module, word, leaves):
    """`leaves` under `module`, each with its permissions; returns those."""
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    made = []
    for order, (code, name, actions) in enumerate(leaves, start=1):
        section, _ = AppSection.objects.update_or_create(
            app_id=app,
            code=code,
            defaults={
                "level": "sub_module",
                "name": name,
                "parent": module,
                "display_order": order,
            },
        )
        for action, label in actions:
            permission, _ = Permission.objects.update_or_create(
                code=f"{app}.{code}.{action}",
                defaults={
                    "app_id": app,
                    "module": word,
                    "group": name,
                    "label": label,
                    "section": section,
                    "action_id": action,
                },
            )
            made.append(permission)
    return made


def _remove(apps, app, leaves, *modules):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")
    codes = [f"{app}.{code}.{action}" for code, _, actions in leaves for action, _ in actions]
    RolePermission.objects.filter(permission__code__in=codes).delete()
    Permission.objects.filter(code__in=codes).delete()
    AppSection.objects.filter(app_id=app, code__in=[code for code, *_ in leaves]).delete()
    AppSection.objects.filter(app_id=app, code__in=modules).delete()


def _give(apps, role, permissions):
    RolePermission = apps.get_model("permissions", "RolePermission")
    for permission in permissions:
        RolePermission.objects.get_or_create(role=role, permission=permission)


def forward(apps, schema_editor):
    made = _add(apps, SMS, _module(apps, SMS, "services", "Services", 4), "services", SERVICES)
    for (code, name, order, word), leaves in OWN:
        made += _add(apps, SMS, _module(apps, SMS, code, name, order), word, leaves)

    Role = apps.get_model("permissions", "Role")
    for code, name, order, summary in ROLES:
        role, _ = Role.objects.update_or_create(
            app_id=SMS,
            code=code,
            defaults={
                "name": name,
                "level": "org",
                "summary": summary,
                "display_order": order,
                "organization_id": None,
            },
        )
        _give(apps, role, made)

    _remove(apps, DMS, SERVICES, "services")


def backward(apps, schema_editor):
    back = _add(apps, DMS, _module(apps, DMS, "services", "Services", 5), "services", SERVICES)
    Role = apps.get_model("permissions", "Role")
    for role in Role.objects.filter(code__in=["dms.owner", "dms.admin"]):
        _give(apps, role, back)

    _remove(apps, SMS, SERVICES, "services")
    for (code, *_), leaves in OWN:
        _remove(apps, SMS, leaves, code)
    # SMS Admin stays (`0055`'s). Refused by the PROTECT keys while the owner holds it.
    Role.objects.filter(code="sms.owner").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0055_app_admin_roles")]

    operations = [migrations.RunPython(forward, backward)]
