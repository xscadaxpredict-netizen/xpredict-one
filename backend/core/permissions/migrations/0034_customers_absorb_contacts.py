"""
THE CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01): contact persons
live inside their customer, so Sales -> Contacts goes.

- The `contact` section and `dms.contact.view/create/update/delete` are removed.
- Nobody loses what they could do: a role holding `dms.contact.view` gets
  `dms.customer.view`, `.create` gets `dms.customer.create`, `.update` and
  `.delete` get `dms.customer.update` (editing a customer's people is editing
  the customer). Built-in roles already hold them; this is for custom roles.
- The `customer` section is shown as "Customers" again; Sales' sub-modules
  close up.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label) -- what `0031` made, for the way back.
CONTACT_PERMISSIONS = [
    ("dms.contact.view", "See contacts"),
    ("dms.contact.create", "Add a contact"),
    ("dms.contact.update", "Edit a contact"),
    ("dms.contact.delete", "Delete a contact"),
]

CARRY = {
    "dms.contact.view": "dms.customer.view",
    "dms.contact.create": "dms.customer.create",
    "dms.contact.update": "dms.customer.update",
    "dms.contact.delete": "dms.customer.update",
}

ORDER = ["customer", "enquiry", "quotation", "order", "techno_commercial", "commission"]


def fold(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    by_code = {p.code: p for p in Permission.objects.filter(code__in=set(CARRY.values()))}
    for held in RolePermission.objects.filter(permission__code__in=CARRY).select_related(
        "permission"
    ):
        RolePermission.objects.get_or_create(
            role_id=held.role_id, permission=by_code[CARRY[held.permission.code]]
        )
    RolePermission.objects.filter(permission__code__in=CARRY).delete()
    Permission.objects.filter(code__in=CARRY).delete()

    sales = AppSection.objects.get(app_id=DMS, code="sales")
    AppSection.objects.filter(app_id=DMS, code="contact").delete()
    AppSection.objects.filter(app_id=DMS, code="customer").update(name="Customers")
    for position, code in enumerate(ORDER, start=1):
        AppSection.objects.filter(app_id=DMS, code=code, parent=sales).update(
            display_order=position
        )


def unfold(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    sales = AppSection.objects.get(app_id=DMS, code="sales")
    AppSection.objects.filter(app_id=DMS, code="customer").update(name="Companies")
    contact, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="contact",
        defaults={"level": "sub_module", "name": "Contacts", "parent": sales, "display_order": 2},
    )
    for position, code in enumerate(["customer", "contact", *ORDER[1:]], start=1):
        AppSection.objects.filter(app_id=DMS, code=code, parent=sales).update(
            display_order=position
        )
    for code, label in CONTACT_PERMISSIONS:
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


class Migration(migrations.Migration):
    dependencies = [("permissions", "0033_services_requests")]

    operations = [migrations.RunPython(fold, unfold)]
