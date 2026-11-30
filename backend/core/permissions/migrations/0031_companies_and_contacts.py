"""
COMPANIES AND CONTACTS, SEPARATE SUB-MODULES (the owner, 2026-11-30).

- The `customer` section is shown as "Companies" (its code, and the
  `dms.customer.*` permissions, stay: a section's code is its permissions'
  middle part).
- A new `contact` section, "Contacts", right after it, with
  `dms.contact.view/create/update/delete`.
- Built-in roles keep what they could do: a role holding `dms.customer.view`
  gets `contact.view`, `.create` gets `contact.create`, `.update` gets
  `contact.update` and `contact.delete`.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.contact.view", "See contacts"),
    ("dms.contact.create", "Add a contact"),
    ("dms.contact.update", "Edit a contact"),
    ("dms.contact.delete", "Delete a contact"),
]

GRANTS = {
    "dms.customer.view": ["dms.contact.view"],
    "dms.customer.create": ["dms.contact.create"],
    "dms.customer.update": ["dms.contact.update", "dms.contact.delete"],
}

# Sales' sub-modules in menu order, Contacts after Companies.
ORDER = [
    "customer",
    "contact",
    "enquiry",
    "quotation",
    "order",
    "techno_commercial",
    "commission",
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")

    sales = AppSection.objects.get(app_id=DMS, code="sales")
    AppSection.objects.filter(app_id=DMS, code="customer").update(name="Companies")
    contact, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="contact",
        defaults={"level": "sub_module", "name": "Contacts", "parent": sales, "display_order": 2},
    )
    for position, code in enumerate(ORDER, start=1):
        AppSection.objects.filter(app_id=DMS, code=code, parent=sales).update(
            display_order=position
        )

    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "sales",
                "group": "Contacts",
                "label": label,
                "section": contact,
                "action_id": code.split(".")[2],
            },
        )

    by_code = {p.code: p for p in Permission.objects.filter(app_id=DMS)}
    for role in Role.objects.filter(app_id=DMS):
        held = set(
            RolePermission.objects.filter(role=role).values_list("permission__code", flat=True)
        )
        gained = set()
        for source, codes in GRANTS.items():
            if source in held:
                gained.update(codes)
        for code in sorted(gained - held):
            RolePermission.objects.get_or_create(role=role, permission=by_code[code])


def remove(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    new = [code for code, _label in NEW]
    RolePermission.objects.filter(permission__code__in=new).delete()
    Permission.objects.filter(code__in=new).delete()
    AppSection.objects.filter(app_id=DMS, code="contact").delete()
    AppSection.objects.filter(app_id=DMS, code="customer").update(name="Customers")
    old = ["customer", "enquiry", "quotation", "order", "techno_commercial", "commission"]
    for position, code in enumerate(old, start=1):
        AppSection.objects.filter(app_id=DMS, code=code).update(display_order=position)


class Migration(migrations.Migration):
    dependencies = [("permissions", "0030_sales_order_flow")]

    operations = [migrations.RunPython(add, remove)]
