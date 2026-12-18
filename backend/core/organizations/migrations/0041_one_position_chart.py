"""
ONE POSITION CHART PER ORGANISATION (the owner, 2026-12-17): the chart was one
per app, and only DMS's was ever drawn. Now every app's people take their
position from the one chart, managed in the Admin panel. CONTROL PLANE: a
plain `migrate`.

1. DMS'S CHART BECOMES THE ORGANISATION'S: same ids, same paths, so every
   grant still points at the same position. Any other app's chart (only ever
   its top, the Owner position, made on first use) goes; if one has positions
   under its top, this stops and names them rather than guessing.
2. EVERY APP BUT THE ADMIN PANEL NOW NEEDS A POSITION (the owner's answer:
   copy the DMS one). A non-owner's grant -- and a pending invitation's grant
   -- for any app but the Admin panel that has no position takes the person's
   DMS position. The owner holds the top by rule and needs none.
3. THE SAFETY STOP: if anybody would still hold such an app with no position
   (no DMS position to copy), this STOPS AND NAMES THEM, as `0031` did, and
   CHANGES NOTHING: Django runs this step in its own transaction even on
   MySQL (`Migration.apply()`), so a refusal rolls back whatever it wrote --
   it also checks everything first, which reads more plainly. Give them a
   position (or take the app away) and run `migrate` again.

Then the column goes and the database rules become per organisation: one top,
unique names. `app` is first given a default ("dms") so the reverse can add it
back.

IDEMPOTENT, because MySQL does not roll a failed migration back (C39). The
reverse brings the column back with every position on DMS's chart; the copied
positions stay on their grants.
"""

from django.db import migrations, models

ADMIN = "admin"
DMS = "dms"


class PositionsMissing(RuntimeError):
    pass


def one_chart(apps, schema_editor):
    Position = apps.get_model("organizations", "Position")
    MembershipAppAccess = apps.get_model("organizations", "MembershipAppAccess")
    InvitationAppGrant = apps.get_model("organizations", "InvitationAppGrant")

    # --- Check everything first. (A refusal would roll back anyway: Django
    # runs this step in a transaction on MySQL -- revert-checked 2026-12-17.)
    roots_by_org: dict = {}
    for root in Position.objects.filter(is_root=True).order_by("organization_id", "path"):
        roots_by_org.setdefault(root.organization_id, []).append(root)

    merges = []  # (keep, other)
    for organization_id, roots in roots_by_org.items():
        keep = next((r for r in roots if r.app_id == DMS), roots[0])
        for other in roots:
            if other.pk == keep.pk:
                continue
            below = list(
                Position.objects.filter(
                    organization_id=organization_id, path__startswith=other.path, depth__gt=1
                ).values_list("name", flat=True)[:10]
            )
            if below:
                raise PositionsMissing(
                    f"Organisation {organization_id}: the {other.app_id!r} position chart has "
                    f"positions under its top ({', '.join(below)}). Delete them first; this "
                    "merges only charts that are their top alone."
                )
            merges.append((keep, other))

    def dms_position(membership_id):
        return (
            MembershipAppAccess.objects.filter(
                membership_id=membership_id, app_id=DMS, position__isnull=False
            )
            .values_list("position_id", flat=True)
            .first()
        )

    def invited_dms_position(invitation_id):
        return (
            InvitationAppGrant.objects.filter(
                invitation_id=invitation_id, app_id=DMS, position__isnull=False
            )
            .values_list("position_id", flat=True)
            .first()
        )

    grant_copies, missing_people = [], []
    for grant in (
        MembershipAppAccess.objects.filter(position__isnull=True)
        .exclude(app_id=ADMIN)
        .exclude(membership__is_owner=True)
        .select_related("membership__user", "membership__organization")
        .order_by("membership__organization__slug", "membership__user__email", "app_id")
    ):
        position_id = dms_position(grant.membership_id)
        if position_id:
            grant_copies.append((grant.pk, position_id))
        else:
            missing_people.append(
                f"{grant.membership.user.email} ({grant.membership.organization.slug}): "
                f"{grant.app_id}"
            )

    invite_copies, missing_pending = [], []
    for grant in (
        InvitationAppGrant.objects.filter(
            position__isnull=True, invitation__accepted_at__isnull=True
        )
        .exclude(app_id=ADMIN)
        .select_related("invitation__organization")
        .order_by("invitation__organization__slug", "invitation__email", "app_id")
    ):
        position_id = invited_dms_position(grant.invitation_id)
        if position_id:
            invite_copies.append((grant.pk, position_id))
        else:
            missing_pending.append(
                f"{grant.invitation.email} ({grant.invitation.organization.slug}): {grant.app_id}"
            )

    if missing_people or missing_pending:
        lines = [
            "Cannot go on: every app but the Admin panel now needs a position, and these",
            "people have none, nor a DMS position to copy. Nothing has been changed.",
            "Give each one a position (the Admin panel: their app tile -> Edit), or take the",
            "app away, then run migrate again.",
        ]
        if missing_people:
            lines += ["", "People (app):", *(f"  - {who}" for who in missing_people)]
        if missing_pending:
            lines += ["", "Pending invitations (app):", *(f"  - {who}" for who in missing_pending)]
        raise PositionsMissing("\n".join(lines))

    # --- All checked: write.
    for keep, other in merges:
        MembershipAppAccess.objects.filter(position=other).update(position=keep)
        InvitationAppGrant.objects.filter(position=other).update(position=keep)
        other.delete()
        if keep.app_id != DMS:
            Position.objects.filter(pk=keep.pk).update(app_id=DMS)
    for grant_id, position_id in grant_copies:
        MembershipAppAccess.objects.filter(pk=grant_id).update(position_id=position_id)
    for grant_id, position_id in invite_copies:
        InvitationAppGrant.objects.filter(pk=grant_id).update(position_id=position_id)


class Migration(migrations.Migration):
    dependencies = [("organizations", "0040_invitation_territory")]

    operations = [
        migrations.RunPython(one_chart, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="position", name="position_one_root_per_org_app"),
        migrations.RemoveConstraint(model_name="position", name="position_unique_org_app_name"),
        migrations.AlterField(
            model_name="position",
            name="app",
            field=models.ForeignKey(
                db_column="app",
                default=DMS,
                on_delete=models.deletion.PROTECT,
                related_name="+",
                to="permissions.app",
                to_field="code",
            ),
        ),
        migrations.RemoveField(model_name="position", name="app"),
        migrations.AddConstraint(
            model_name="position",
            constraint=models.UniqueConstraint(
                fields=("organization", "is_root"), name="position_one_root_per_org"
            ),
        ),
        migrations.AddConstraint(
            model_name="position",
            constraint=models.UniqueConstraint(
                fields=("organization", "name"), name="position_unique_org_name"
            ),
        ),
    ]
