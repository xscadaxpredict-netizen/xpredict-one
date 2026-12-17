"""
THE OLD BUILT-IN DMS ROLES AND THE CAR-DEALER PERMISSIONS GO (the owner,
2026-12-17; 02 "DMS ROLES: TWO BUILT-INS"), step 3 of 3, after
`organizations/0042` has moved the owners onto DMS Owner and made sure nobody
else holds an old role.

- The eight built-in roles from the car-dealership template: Fleet viewer,
  Group operations, Manager, Sales representative, Service advisor, System
  administrator, Tech support, Technician.
- Eighteen permissions nothing in DMS needs any more: vehicles, job cards, the
  old appointments (Services -> Service Appointments replaced them), the
  retired DMS store orders, and four exports no screen offers. Taken out of
  every role holding them first (the organisations' own roles keep the rest).

Kept for now (the owner): Tech Support and Tools; `dms.enquiry.close` and
`dms.quotation.approve` (techno-commercial documents' "is a manager" shortcut
reads the first; both go with that sub-module).

WRITTEN OUT, NOT IMPORTED; `catalogue.py` mirrors it. Control plane: a plain
`migrate`. The reverse does nothing.
"""

from __future__ import annotations

from django.db import migrations

OLD_ROLES = [
    "dms.fleet_viewer",
    "dms.group_operations",
    "dms.manager",
    "dms.sales_representative",
    "dms.service_advisor",
    "dms.system_admin",
    "dms.tech_support",
    "dms.technician",
]

RETIRED = [
    "dms.vehicle.create",
    "dms.vehicle.update",
    "dms.vehicle.view",
    "dms.jobcard.close",
    "dms.jobcard.create",
    "dms.jobcard.export",
    "dms.jobcard.update",
    "dms.jobcard.view",
    "dms.appointment.cancel",
    "dms.appointment.create",
    "dms.appointment.update",
    "dms.appointment.view",
    "dms.store_order.create",
    "dms.store_order.manage",
    "dms.order.export",
    "dms.ticket.export",
    "dms.enquiry.export",
    "dms.quotation.export",
]


def forward(apps, schema_editor):
    Role = apps.get_model("permissions", "Role")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    # Built-in rows only: an organisation's own role can never carry one of
    # these codes (custom codes are generated), but say so anyway.
    Role.objects.filter(code__in=OLD_ROLES, organization_id__isnull=True).delete()
    RolePermission.objects.filter(permission__code__in=RETIRED).delete()
    Permission.objects.filter(code__in=RETIRED).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("permissions", "0049_dms_owner_and_admin"),
        ("organizations", "0042_owners_hold_dms_owner"),
    ]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
