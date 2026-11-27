"""
Refuse to go on while anybody holds DMS without a position (position chart
step 6, the production safeguard -- Q82, 2026-11-27).

Since step 5 every flow that gives DMS asks for a position (C77 amended: nobody
holds DMS without one). People given DMS BEFORE that have none. The owner's
answer to Q82: they give each of them a position themselves, before this
deploy (DMS settings -> Users -> Edit, or the Admin panel's DMS tile -> Edit).
This makes sure it was done, on every control database it runs on:

1. EVERY DMS GRANT OF A NON-OWNER HAS A POSITION. The owner is exempt: they
   hold the Owner position by rule, with no grant row to carry it.
2. EVERY PENDING INVITATION THAT GIVES DMS NAMES A POSITION, since accepting
   turns it into a grant with whatever it names.

IT REFUSES, IT DOES NOT REPAIR, as `0020` did: there is no position it could
pick for somebody. The deploy stops and names each one; somebody gives them a
position (or takes DMS away) and runs `migrate` again.

READ-ONLY, so running it twice, or after a refusal, is safe. The reverse does
nothing. Control plane only: a plain `migrate`.
"""

from django.db import migrations


def check(apps, schema_editor):
    MembershipAppAccess = apps.get_model("organizations", "MembershipAppAccess")
    InvitationAppGrant = apps.get_model("organizations", "InvitationAppGrant")

    people = [
        f"{grant.membership.user.email} ({grant.membership.organization.slug})"
        for grant in MembershipAppAccess.objects.filter(app_id="dms", position__isnull=True)
        .exclude(membership__is_owner=True)
        .select_related("membership__user", "membership__organization")
        .order_by("membership__organization__slug", "membership__user__email")
    ]
    pending = [
        f"{grant.invitation.email} ({grant.invitation.organization.slug})"
        for grant in InvitationAppGrant.objects.filter(
            app_id="dms", position__isnull=True, invitation__accepted_at__isnull=True
        )
        .select_related("invitation__organization")
        .order_by("invitation__organization__slug", "invitation__email")
    ]

    if not people and not pending:
        return

    lines = [
        "Cannot go on: these people hold DMS without a position.",
        "Nothing has been changed. Give each one a position (DMS settings -> Users -> Edit,",
        "or the Admin panel's DMS tile -> Edit), or take DMS away, then run migrate again.",
    ]
    if people:
        lines.append("")
        lines.append("People:")
        lines.extend(f"  - {who}" for who in people)
    if pending:
        lines.append("")
        lines.append("Pending invitations:")
        lines.extend(f"  - {who}" for who in pending)
    raise RuntimeError("\n".join(lines))


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0030_owner_position"),
    ]

    operations = [migrations.RunPython(check, migrations.RunPython.noop)]
