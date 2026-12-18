"""
THE OLD BUILT-IN DMS ROLES GO (the owner, 2026-12-17; 02 "DMS ROLES: TWO
BUILT-INS"), step 2 of 3. CONTROL PLANE: a plain `migrate`.

1. EVERY OWNER'S DMS GRANT moves onto DMS Owner (`permissions/0049`) -- it held
   Group operations, the role sign-up used to seed (C41).
2. THE SAFETY STOP: while anybody else still holds one of the eight old roles
   in a DMS grant, or a PENDING invitation would give one, this STOPS AND NAMES
   THEM and changes nothing (the RunPython step is one transaction, even on
   MySQL). The owner's plan (2026-12-17) is to take everybody out of DMS by
   hand before this ships; this makes sure it was done.
3. ACCEPTED invitations still record the role they gave. For the eight old
   roles those records are dropped: the person's own grant is what counts, and
   the record would otherwise hold the role up (PROTECT).

Then `permissions/0050` deletes the roles. IDEMPOTENT; the reverse does nothing
(the owners stay on DMS Owner).
"""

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


class OldDmsRolesStillHeld(RuntimeError):
    pass


def switch(apps, schema_editor):
    Role = apps.get_model("permissions", "Role")
    MembershipAppRole = apps.get_model("organizations", "MembershipAppRole")
    InvitationAppGrant = apps.get_model("organizations", "InvitationAppGrant")

    owner_role = Role.objects.get(code="dms.owner", organization_id__isnull=True)
    MembershipAppRole.objects.filter(
        app_access__app_id="dms", app_access__membership__is_owner=True
    ).update(role=owner_role)

    people = [
        f"{row.app_access.membership.user.email} "
        f"({row.app_access.membership.organization.slug}): {row.role.code}"
        for row in MembershipAppRole.objects.filter(role__code__in=OLD_ROLES)
        .select_related(
            "role", "app_access__membership__user", "app_access__membership__organization"
        )
        .order_by("app_access__membership__organization__slug")
    ]
    pending = [
        f"{grant.invitation.email} ({grant.invitation.organization.slug}): {grant.role.code}"
        for grant in InvitationAppGrant.objects.filter(
            role__code__in=OLD_ROLES, invitation__accepted_at__isnull=True
        )
        .select_related("role", "invitation__organization")
        .order_by("invitation__organization__slug", "invitation__email")
    ]
    if people or pending:
        lines = [
            "Cannot go on: the old built-in DMS roles are being deleted, and these people",
            "still hold one. Nothing has been changed. Give each of them DMS Admin or one of",
            "the organisation's own roles (or take DMS away), then run migrate again.",
        ]
        if people:
            lines += ["", "People:", *(f"  - {who}" for who in people)]
        if pending:
            lines += ["", "Pending invitations:", *(f"  - {who}" for who in pending)]
        raise OldDmsRolesStillHeld("\n".join(lines))

    InvitationAppGrant.objects.filter(
        role__code__in=OLD_ROLES, invitation__accepted_at__isnull=False
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0041_one_position_chart"),
        ("permissions", "0049_dms_owner_and_admin"),
    ]

    operations = [migrations.RunPython(switch, migrations.RunPython.noop)]
