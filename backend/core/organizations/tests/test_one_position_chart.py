"""
ONE POSITION CHART PER ORGANISATION (the owner, 2026-12-17) -- `organizations/
0041`, run for real: the test database migrated back a step, the old per-app
shape made, and forward again.

Pinned: another app's chart (its top alone) is merged away and anybody on it
moves to the one top; a non-owner's grant -- or a pending invitation's -- for
any app but the Admin panel takes the person's DMS position; the Admin panel
and the owner are left alone; and when somebody would still hold an app with no
position, it STOPS, NAMES THEM AND CHANGES NOTHING.
"""

from __future__ import annotations

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from core.organizations.models import (
    Invitation,
    InvitationAppGrant,
    Membership,
    MembershipAppAccess,
    Organization,
    OrganizationStatus,
    Position,
)
from core.organizations.services import add_position, grant_app_access
from core.permissions.models import AppCode, Role

BEFORE = ("organizations", "0040_invitation_territory")
AFTER = ("organizations", "0041_one_position_chart")


def an_org(slug="acme") -> Organization:
    return Organization.objects.create(
        name=f"{slug.title()} Water",
        slug=slug,
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )


def somebody(org, email) -> Membership:
    user = User.objects.create_user(email=email, password="x")
    return Membership.objects.create(user=user, organization=org)


def give(membership, app, position=None):
    role = (
        Role.objects.get(code="admin.org_admin")
        if app == AppCode.ADMIN
        # DMS Admin for DMS: going forward replays `organizations/0042`, which
        # stops for anybody holding an old DMS role (2026-12-17).
        else Role.objects.get(code="dms.admin")
        if app == AppCode.DMS
        else Role.objects.filter(app_id=app, organization_id__isnull=True).first()
    )
    return grant_app_access(
        membership=membership, app=app, role=role, territories=[], position=position
    )


def invite(org, email) -> Invitation:
    return Invitation.objects.create(
        organization=org,
        email=email,
        token=f"token-{email}",
        expires_at=timezone.now() + timezone.timedelta(days=7),
    )


def _migrate(target):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([target])
    return executor.loader.project_state(target).apps


def _migrate_to_latest():
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())


def _crm_top(then, org_id):
    """Another app's chart, as `root_for(org, "crm")` made it before 0041: its top alone."""
    old_position = then.get_model("organizations", "Position")
    return old_position.objects.create(
        organization_id=org_id,
        app_id=AppCode.CRM,
        name="Owner",
        is_root=True,
        path="ZZZZZ",
        depth=1,
        numchild=0,
    )


@pytest.mark.django_db(
    transaction=True, serialized_rollback=True, databases=["default", TEST_TENANT_ALIAS]
)
class TestTheSwitchOver:
    def test_other_apps_take_the_dms_position_and_the_other_chart_goes(self):
        org = an_org()
        top = Position.objects.root_for(org)
        manager = add_position(organization=org, name="Sales Manager")

        asha = somebody(org, "asha@acme.test")
        give(asha, AppCode.DMS, manager)
        give(asha, AppCode.CRM)
        admin = somebody(org, "admin@acme.test")
        give(admin, AppCode.ADMIN)

        kiran = invite(org, "kiran@acme.test")
        dms_role = Role.objects.get(code="dms.admin")
        crm_role = Role.objects.filter(app_id=AppCode.CRM, organization_id__isnull=True).first()
        kiran.app_grants.create(app_id=AppCode.DMS, role=dms_role, position=manager)
        kiran.app_grants.create(app_id=AppCode.CRM, role=crm_role)
        try:
            then = _migrate(BEFORE)
            crm_top = _crm_top(then, org.pk)
            _migrate(AFTER)
        finally:
            _migrate_to_latest()

        assert list(Position.objects.filter(organization=org, is_root=True)) == [top]
        assert not Position.objects.filter(pk=crm_top.pk).exists()
        assert MembershipAppAccess.objects.get(membership=asha, app_id=AppCode.CRM).position_id == (
            manager.pk
        )
        assert InvitationAppGrant.objects.get(invitation=kiran, app_id=AppCode.CRM).position_id == (
            manager.pk
        )
        # The Admin panel takes none, and is left without one.
        assert MembershipAppAccess.objects.get(membership=admin).position_id is None

    def test_it_stops_names_them_and_changes_nothing(self):
        org = an_org()
        Position.objects.root_for(org)
        manager = add_position(organization=org, name="Sales Manager")

        # Copyable: a DMS position to give CRM.
        asha = somebody(org, "asha@acme.test")
        give(asha, AppCode.DMS, manager)
        give(asha, AppCode.CRM)
        # Not: CRM alone, nothing to copy.
        ravi = somebody(org, "ravi@acme.test")
        give(ravi, AppCode.CRM)

        refused = None
        try:
            then = _migrate(BEFORE)
            try:
                _migrate(AFTER)
            except Exception as error:  # the migration's own error class
                refused = error
            old_grant = then.get_model("organizations", "MembershipAppAccess")
            copied_meanwhile = old_grant.objects.get(
                membership_id=asha.pk, app_id=AppCode.CRM
            ).position_id
            # Out of the way, so the database can go forward again.
            old_grant.objects.filter(membership_id=ravi.pk).delete()
        finally:
            _migrate_to_latest()

        assert refused is not None
        assert type(refused).__name__ == "PositionsMissing"
        assert "ravi@acme.test (acme): crm" in str(refused)
        assert "asha@acme.test" not in str(refused)
        # Nothing changed: Django runs the step in one transaction, so the
        # refusal rolls back anything written before it.
        assert copied_meanwhile is None

    def test_the_owner_needs_none(self):
        org = an_org()
        Position.objects.root_for(org)
        owner_user = User.objects.create_user(email="owner@acme.test", password="x")
        owner = Membership.objects.create(user=owner_user, organization=org, is_owner=True)
        # A grant row for the owner is not how the owner holds an app, but one
        # made by hand must not stop the deploy.
        MembershipAppAccess.objects.create(membership=owner, app_id=AppCode.CRM)
        try:
            _migrate(BEFORE)
            _migrate(AFTER)
        finally:
            _migrate_to_latest()

        assert MembershipAppAccess.objects.get(membership=owner).position_id is None
