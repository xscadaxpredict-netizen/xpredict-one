"""
DMS'S TWO BUILT-IN ROLES (the owner, 2026-12-17; 02 "DMS ROLES: TWO BUILT-INS"):
DMS Owner and DMS Admin, each holding every DMS permission; the eight roles of
the car-dealership template and eighteen car-dealer permissions gone.

Pinned: both built-ins hold EVERY DMS permission (so a later migration that adds
a DMS permission and forgets them fails here); sign-up gives the founding owner
DMS Owner; nobody else is ever given it, and no picker offers it; DMS settings ->
Roles shows it in place of the "Owner by rule" row; the retired codes are gone;
and `organizations/0042`, run for real, stops and names anybody still holding
an old role.

THE TEST DATABASE STILL HAS THE EIGHT OLD ROLES, as test-only rows
(`conftest.legacy_dms_roles`), so "what ships" is read from `catalogue.ROLES`
and from the migrations' own rows (`dms.owner`, `dms.admin`), never from "every
DMS role in the table".
"""

from __future__ import annotations

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position
from core.accounts.models import User
from core.organizations.exceptions import OwnerRoleNotGivenError
from core.organizations.models import (
    ActivationCode,
    Invitation,
    InvitationAppGrant,
    Membership,
    MembershipAppAccess,
    Organization,
    OrganizationStatus,
)
from core.organizations.selectors import app_roles, invitable_roles
from core.organizations.services import grant_app_access, sign_up
from core.permissions import catalogue
from core.permissions.models import OWNER_ROLE_CODES, AppCode, Permission, Role
from core.permissions.selectors import role_catalogue

RETIRED = [
    "dms.vehicle.view",
    "dms.jobcard.view",
    "dms.appointment.view",
    "dms.store_order.create",
    "dms.order.export",
    "dms.ticket.export",
    "dms.enquiry.export",
    "dms.quotation.export",
]


def found(code="CODE-ACME", name="Acme Water", email="owner@acme.test"):
    ActivationCode.objects.create(code=code)
    return sign_up(
        activation_code=code, organization_name=name, email=email, password="pw-long-enough-1"
    )


def newcomer(result, email="asha@acme.test") -> Membership:
    user = User.objects.create_user(email=email, password="x")
    return Membership.objects.create(user=user, organization=result.organization)


def dms_role_of(membership) -> str:
    grant = MembershipAppAccess.objects.get(membership=membership, app_id=AppCode.DMS)
    return grant.roles.get().role.code


@pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])
class TestWhatShips:
    def test_dms_ships_two_built_ins(self):
        assert sorted(code for code in catalogue.ROLES if code.startswith("dms.")) == [
            "dms.admin",
            "dms.owner",
        ]
        rows = {
            r.code: r.name
            for r in Role.objects.filter(code__in=["dms.owner", "dms.admin"], organization_id=None)
        }
        assert rows == {"dms.owner": "DMS Owner", "dms.admin": "DMS Admin"}

    @pytest.mark.parametrize("code", ["dms.owner", "dms.admin"])
    def test_each_holds_every_dms_permission(self, code):
        """A later migration adding a DMS permission must add it here too."""
        every = set(Permission.objects.filter(app_id=AppCode.DMS).values_list("code", flat=True))
        held = set(Role.objects.get(code=code).permissions.values_list("code", flat=True))

        assert held == every

    def test_the_car_dealer_permissions_are_gone(self):
        assert not Permission.objects.filter(code__in=RETIRED).exists()

    def test_tech_support_tools_and_the_shortcut_codes_stay(self):
        """Kept for now (the owner, 2026-12-17)."""
        kept = {
            "dms.ticket.view",
            "dms.manual.manage",
            "dms.calculator.manage",
            "dms.marketing_asset.manage",
            "dms.enquiry.close",
            "dms.quotation.approve",
        }
        assert kept <= set(Permission.objects.values_list("code", flat=True))


@pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])
class TestDmsOwnerIsTheOwnersAlone:
    def test_sign_up_gives_the_owner_dms_owner(self):
        result = found()

        assert dms_role_of(result.membership) == "dms.owner"

    def test_the_services_never_give_it_to_anybody_else(self):
        result = found()
        asha = newcomer(result)

        with pytest.raises(OwnerRoleNotGivenError):
            grant_app_access(
                membership=asha,
                app=AppCode.DMS,
                role=Role.objects.get(code="dms.owner"),
                territories=[],
            )
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_assign_applications_refuses_it(self):
        result = found()
        asha = newcomer(result)
        client = APIClient()
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/users/{asha.id}/apps/",
            {
                "apps": [
                    {
                        "app": "dms",
                        "role": "dms.owner",
                        "position": a_dms_position(result.organization),
                    }
                ]
            },
            format="json",
        )

        assert response.status_code == 409
        assert response.json()["code"] == "owner_role_not_given"
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_assign_applications_refuses_it_for_a_pending_person_too(self):
        """An invitation's apps are written without the grant writer: the form's
        own check (`_resolve_grants`) is all that guards it until they accept."""
        result = found()
        invitation = Invitation.objects.create(
            organization=result.organization,
            email="kiran@acme.test",
            token="kiran-token",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        client = APIClient()
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/users/{invitation.id}/apps/",
            {
                "apps": [
                    {
                        "app": "dms",
                        "role": "dms.owner",
                        "position": a_dms_position(result.organization),
                    }
                ]
            },
            format="json",
        )

        assert response.status_code == 409
        assert response.json()["code"] == "owner_role_not_given"
        assert not InvitationAppGrant.objects.filter(invitation=invitation).exists()

    def test_dms_admin_is_given_like_any_role(self):
        result = found()
        asha = newcomer(result)

        grant_app_access(
            membership=asha,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.admin"),
            territories=[],
        )

        assert dms_role_of(asha) == "dms.admin"

    def test_no_picker_offers_it(self):
        result = found()

        owner = Membership.objects.get(organization=result.organization, is_owner=True)
        offered = {r.code for r in invitable_roles(result.organization, AppCode.DMS, owner)}
        catalogue_codes = {r.code for r in role_catalogue(result.organization.id)}

        assert "dms.admin" in offered
        assert not offered & OWNER_ROLE_CODES
        assert not catalogue_codes & OWNER_ROLE_CODES

    def test_dms_settings_roles_shows_dms_owner_not_the_rule_row(self):
        result = found()

        owner = Membership.objects.get(organization=result.organization, is_owner=True)
        rows = {row.code: row for row in app_roles(result.organization, AppCode.DMS, owner)}

        assert "owner" not in rows
        assert rows["dms.owner"].name == "DMS Owner"
        assert rows["dms.owner"].users == 1  # the owner, through their grant
        assert rows["dms.admin"].built_in is True


BEFORE = ("organizations", "0041_one_position_chart")
AFTER = ("organizations", "0042_owners_hold_dms_owner")


def _migrate(target):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([target])
    return executor.loader.project_state(target).apps


def _migrate_to_latest():
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())


@pytest.mark.django_db(
    transaction=True, serialized_rollback=True, databases=["default", TEST_TENANT_ALIAS]
)
class TestTheSwitchOver:
    """`organizations/0042`, run for real: back a step, an old role held, forward again."""

    def _org(self):
        return Organization.objects.create(
            name="Acme Water",
            slug="acme",
            db_name=TEST_TENANT_ALIAS,
            db_host="127.0.0.1",
            db_port=3306,
            status=OrganizationStatus.ACTIVE,
        )

    def test_it_stops_naming_who_still_holds_an_old_role_and_moves_the_owner(self):
        org = self._org()
        owner_user = User.objects.create_user(email="owner@acme.test", password="x")
        owner = Membership.objects.create(user=owner_user, organization=org, is_owner=True)
        grant_app_access(
            membership=owner,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.admin"),
            territories=[],
        )
        ravi_user = User.objects.create_user(email="ravi@acme.test", password="x")
        ravi = Membership.objects.create(user=ravi_user, organization=org)
        refused = None
        try:
            then = _migrate(BEFORE)
            old_role = then.get_model("permissions", "Role")
            old_grant = then.get_model("organizations", "MembershipAppAccess")
            old_held = then.get_model("organizations", "MembershipAppRole")
            manager, _ = old_role.objects.get_or_create(
                code="dms.manager",
                app_id="dms",
                defaults={"name": "Manager", "level": "unit", "summary": "", "display_order": 0},
            )
            grant = old_grant.objects.create(membership_id=ravi.pk, app_id="dms")
            old_held.objects.create(app_access_id=grant.pk, role_id=manager.pk)
            try:
                _migrate(AFTER)
            except Exception as error:  # the migration's own error class
                refused = error
            owner_role_meanwhile = old_held.objects.get(
                app_access__membership_id=owner.pk
            ).role.code
            old_grant.objects.filter(pk=grant.pk).delete()  # out of the way
            _migrate(AFTER)
            moved = old_held.objects.get(app_access__membership_id=owner.pk).role.code
        finally:
            _migrate_to_latest()

        assert refused is not None
        assert type(refused).__name__ == "OldDmsRolesStillHeld"
        assert "ravi@acme.test (acme): dms.manager" in str(refused)
        assert owner_role_meanwhile == "dms.admin"  # nothing changed while refused
        assert moved == "dms.owner"
