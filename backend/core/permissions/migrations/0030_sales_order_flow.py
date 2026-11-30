"""
THE SALES ORDER FLOW's permissions (the owner, 2026-11-28).

Enquiry -> Quotation -> Sales Order, statuses moved only by actions:

- The `order` section is renamed "Sales Orders" (was "Confirmed Orders").
- `dms.order.unconfirm` becomes `dms.order.void` -- the same people, the new
  act (a confirmed order is voided, never unconfirmed). Renamed in place, so
  every role keeps it.
- `dms.order.create` (Convert to sales order) goes on the tree; it existed but
  no screen used it.
- New: `dms.order.update` and `dms.order.delete` (a DRAFT order's Edit and
  Delete), and `dms.quotation.reject`.
- Built-in roles keep what they could do: whoever may make an order (create or
  confirm) may edit and delete a draft; whoever may confirm may make one;
  whoever may edit a quote may reject it.

Reopening a rejected quote is sending it again: `dms.quotation.send`.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, name, display_order) -- special. After `set_status` (25).
SPECIAL_ACTIONS = [
    ("reject", "Reject", 26),
    ("void", "Void", 27),
]

# (code, module, group, label)
NEW = [
    ("dms.quotation.reject", "sales", "Quotations", "Reject a quotation"),
    ("dms.order.update", "sales", "Orders", "Edit a draft sales order"),
    ("dms.order.delete", "sales", "Orders", "Delete a draft sales order"),
]
LINKED = ["dms.order.create"]

# A role holding the KEY gets the VALUES.
GRANTS = {
    "dms.order.create": ["dms.order.update", "dms.order.delete"],
    "dms.order.confirm": ["dms.order.create", "dms.order.update", "dms.order.delete"],
    "dms.quotation.update": ["dms.quotation.reject"],
}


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
    order_section = AppSection.objects.get(app_id=DMS, code="order")
    order_section.name = "Sales Orders"
    order_section.save(update_fields=["name"])
    quote_section = AppSection.objects.get(app_id=DMS, code="quotation")

    renamed = Permission.objects.filter(code="dms.order.unconfirm").update(
        code="dms.order.void", action_id="void", label="Void a confirmed sales order"
    )
    if renamed != 1:
        raise RuntimeError(f"0030 expected one dms.order.unconfirm, found {renamed}.")

    for code, module, group, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={"app_id": DMS, "module": module, "group": group, "label": label},
        )
    for code in [*LINKED, *(code for code, *_rest in NEW)]:
        section, action = code.split(".")[1:]
        linked = Permission.objects.filter(code=code).update(
            section=order_section if section == "order" else quote_section, action_id=action
        )
        if linked != 1:
            raise RuntimeError(f"0030 expected one permission {code!r}, found {linked}.")

    # Unused once `unconfirm` is gone from every permission.
    Action.objects.filter(code="unconfirm").delete()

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
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    new = [code for code, *_rest in NEW]
    RolePermission.objects.filter(permission__code__in=new).delete()
    Permission.objects.filter(code__in=new).delete()
    # `create` goes back off the tree. Before this it was off the tree, so no
    # organisation's own role could hold it: those lose it; built-ins had it.
    Permission.objects.filter(code__in=LINKED).update(section=None, action=None)
    RolePermission.objects.filter(
        permission__code__in=LINKED, role__organization_id__isnull=False
    ).delete()
    Action.objects.update_or_create(
        code="unconfirm", defaults={"name": "Unconfirm", "kind": "special", "display_order": 23}
    )
    Permission.objects.filter(code="dms.order.void").update(
        code="dms.order.unconfirm", action_id="unconfirm", label="Unconfirm an order"
    )
    Action.objects.filter(code__in=[code for code, *_rest in SPECIAL_ACTIONS]).delete()
    AppSection.objects.filter(app_id=DMS, code="order").update(name="Confirmed Orders")


class Migration(migrations.Migration):
    dependencies = [("permissions", "0029_dms_sections")]

    operations = [migrations.RunPython(add, remove)]
