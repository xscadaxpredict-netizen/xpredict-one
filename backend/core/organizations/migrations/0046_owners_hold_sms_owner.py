"""
EVERY OWNER HOLDS SMS OWNER, WHERE THEIR ORGANISATION HAS SMS (the owner,
2026-12-24) -- as sign-up gives a new one, and as `0042` did for DMS Owner.

The owner opens every app by rule, so nothing they can do changes; this makes
it visible and named, on their row in SMS's users and roles. Placed at the
organisation, like their DMS. CONTROL PLANE: a plain `migrate`. IDEMPOTENT: an
owner already holding SMS keeps that grant, moved onto SMS Owner. The reverse
takes the grant away, so `permissions/0056` can be reversed too.
"""

from django.db import migrations


def give(apps, schema_editor):
    AppSubscription = apps.get_model("billing", "AppSubscription")
    Membership = apps.get_model("organizations", "Membership")
    Territory = apps.get_model("organizations", "Territory")
    Access = apps.get_model("organizations", "MembershipAppAccess")
    HeldRole = apps.get_model("organizations", "MembershipAppRole")
    Placed = apps.get_model("organizations", "MembershipAppTerritory")
    owner_role = apps.get_model("permissions", "Role").objects.get(
        code="sms.owner", organization_id__isnull=True
    )
    having_sms = AppSubscription.objects.filter(app_id="sms", status="active").values(
        "organization_id"
    )
    for owner in Membership.objects.filter(is_owner=True, organization_id__in=having_sms):
        root = Territory.objects.filter(organization_id=owner.organization_id, is_root=True).first()
        if root is None:
            continue  # the tree is made on first use, and the owner holds SMS by rule
        grant, _ = Access.objects.get_or_create(membership=owner, app_id="sms")
        HeldRole.objects.filter(app_access=grant).exclude(role=owner_role).delete()
        HeldRole.objects.get_or_create(app_access=grant, role=owner_role)
        Placed.objects.get_or_create(app_access=grant, territory=root)


def take_back(apps, schema_editor):
    apps.get_model("organizations", "MembershipAppAccess").objects.filter(
        app_id="sms", roles__role__code="sms.owner"
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0045_geography"),
        ("permissions", "0056_sms_permissions"),
        ("billing", "0003_app_foreign_key"),
    ]

    operations = [migrations.RunPython(give, take_back)]
