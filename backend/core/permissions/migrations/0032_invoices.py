"""
INVOICES (the owner, 2026-11-30).

A tax invoice, from a confirmed sales order or standalone. NO DRAFT: the screen
shows the whole invoice for review (nothing saved) and Create saves it numbered
(IN/DLM/2627/0001); an issued invoice is never edited or deleted, only voided.

- A new `invoice` section, "Invoices", under Sales right after Sales Orders.
- `dms.invoice.view/create/void` (`void` is the action `0030` made).
- Who gets them: whoever may CONFIRM an order (Manager, Group operations, and
  any organisation's own role holding `dms.order.confirm`) gets all three --
  the person who closes the sale bills it; the Fleet viewer, which reads
  everything, gets `view`.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.invoice.view", "See invoices"),
    ("dms.invoice.create", "Create an invoice"),
    ("dms.invoice.void", "Void an invoice"),
]

# A role holding the KEY gets the VALUES.
GRANTS = {
    "dms.order.confirm": [code for code, _label in NEW],
}
# The Fleet viewer reads every DMS screen (`_DMS_READS` in `catalogue.py`).
READERS = {"dms.fleet_viewer": ["dms.invoice.view"]}

# Sales' sub-modules in menu order, Invoices after Sales Orders.
ORDER = [
    "customer",
    "contact",
    "enquiry",
    "quotation",
    "order",
    "invoice",
    "techno_commercial",
    "commission",
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")

    sales = AppSection.objects.get(app_id=DMS, code="sales")
    invoice, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="invoice",
        defaults={"level": "sub_module", "name": "Invoices", "parent": sales, "display_order": 6},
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
                "group": "Invoices",
                "label": label,
                "section": invoice,
                "action_id": code.split(".")[2],
            },
        )

    by_code = {p.code: p for p in Permission.objects.filter(app_id=DMS)}
    for role in Role.objects.filter(app_id=DMS):
        held = set(
            RolePermission.objects.filter(role=role).values_list("permission__code", flat=True)
        )
        gained = set(READERS.get(role.code, [])) if role.organization_id is None else set()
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
    AppSection.objects.filter(app_id=DMS, code="invoice").delete()
    old = [code for code in ORDER if code != "invoice"]
    for position, code in enumerate(old, start=1):
        AppSection.objects.filter(app_id=DMS, code=code).update(display_order=position)


class Migration(migrations.Migration):
    dependencies = [("permissions", "0031_companies_and_contacts")]

    operations = [migrations.RunPython(add, remove)]
