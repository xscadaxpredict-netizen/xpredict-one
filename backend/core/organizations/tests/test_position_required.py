"""
POSITION CHART STEP 5 (2026-11-27): a DMS POSITION WHEREVER DMS IS GIVEN --
and since 2026-12-17 A POSITION WHEREVER ANY APP BUT THE ADMIN PANEL IS GIVEN,
from the organisation's one chart.

The owner, C77 amended 2026-11-25: nobody holds DMS without a position. Every
flow that gives DMS names one -- Assign applications, Assign users, DMS
settings -> Users -> Add User -- and the flows that change somebody's DMS role
change it too: the app tile's Edit and DMS Users -> Edit (the owner,
2026-11-27). There is no "Assign users" on a position.

Each refusal is asserted by its code, so another rule cannot pass for it.
"""

from __future__ import annotations

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import (
    ActivationCode,
    Invitation,
    InvitationAppGrant,
    Membership,
    MembershipAppAccess,
    Position,
)
from core.organizations.services import accept_invitation, add_position, sign_up
from core.permissions.models import AppCode

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

PASSWORD = "correct horse battery staple"
ASSIGN_APPS = "/api/v1/orgs/{slug}/admin/users/{id}/apps/"
APP_TILE = "/api/v1/orgs/{slug}/admin/users/{id}/apps/{app}/"
ASSIGN_USERS = "/api/v1/orgs/{slug}/admin/applications/{app}/members/"
DMS_USERS = "/api/v1/orgs/{slug}/dms/settings/users/"


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def found(name="Acme Water", email="owner@acme.test", code="CODE-ACME"):
    ActivationCode.objects.create(code=code)
    result = sign_up(activation_code=code, organization_name=name, email=email, password=PASSWORD)
    AppSubscription.objects.create(
        organization=result.organization, app_id=AppCode.CRM, status=SubscriptionStatus.ACTIVE
    )
    return result


def newcomer(result, email="asha@acme.test") -> Membership:
    user = User.objects.create_user(email=email, password="x")
    return Membership.objects.create(user=user, organization=result.organization)


def as_owner(client, result) -> APIClient:
    client.force_authenticate(user=result.user)
    return client


def grant(membership) -> MembershipAppAccess:
    return MembershipAppAccess.objects.get(membership=membership, app_id=AppCode.DMS)


def assign(client, result, person_id, entry):
    return as_owner(client, result).post(
        ASSIGN_APPS.format(slug=result.organization.slug, id=person_id),
        {"apps": [entry]},
        format="json",
    )


def code_of(response) -> str:
    body = response.json()
    errors = body.get("errors") or []
    return errors[0]["code"] if errors else body.get("code")


class TestAssignApplications:
    def test_dms_without_a_position_is_refused_and_nothing_is_given(self, client):
        result = found()
        asha = newcomer(result)

        response = assign(client, result, asha.id, {"app": "dms", "role": "dms.manager"})

        assert response.status_code == 422
        assert code_of(response) == "position_required"
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_dms_with_a_position(self, client):
        result = found()
        asha = newcomer(result)
        position = a_dms_position(result.organization)

        response = assign(
            client, result, asha.id, {"app": "dms", "role": "dms.manager", "position": position}
        )

        assert response.status_code == 200, response.content
        assert str(grant(asha).position_id) == position
        tile = next(a for a in response.json()["apps"] if a["app"] == "dms")
        assert (tile["position_id"], tile["position_name"]) == (position, "Sales Executive")

    def test_every_app_needs_one_from_the_same_chart(self, client):
        """Not DMS alone any more (the owner, 2026-12-17): CRM asks too, and takes
        a position from the organisation's one chart."""
        result = found()
        asha = newcomer(result)
        position = a_dms_position(result.organization)

        no_position = assign(client, result, asha.id, {"app": "crm", "role": "crm.member"})
        with_one = assign(
            client, result, asha.id, {"app": "crm", "role": "crm.member", "position": position}
        )

        assert no_position.status_code == 422
        assert code_of(no_position) == "position_required"
        assert with_one.status_code == 200, with_one.content
        crm = MembershipAppAccess.objects.get(membership=asha, app_id=AppCode.CRM)
        assert str(crm.position_id) == position

    def test_the_owner_position_is_refused(self, client):
        result = found()
        top = Position.objects.root_for(result.organization)

        response = assign(
            client,
            result,
            newcomer(result).id,
            {"app": "dms", "role": "dms.manager", "position": str(top.pk)},
        )

        assert response.status_code == 409
        assert response.json()["code"] == "position_is_the_top"

    def test_the_owner_position_is_refused_for_a_pending_person_too(self, client):
        """An invitation is not a grant: the form's own check is all that guards it."""
        result = found()
        top = Position.objects.root_for(result.organization)
        invitation = Invitation.objects.create(
            organization=result.organization,
            email="kiran@acme.test",
            token="kiran-token",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )

        response = assign(
            client,
            result,
            invitation.id,
            {"app": "dms", "role": "dms.manager", "position": str(top.pk)},
        )

        assert response.status_code == 409
        assert response.json()["code"] == "position_is_the_top"
        assert not InvitationAppGrant.objects.filter(invitation=invitation).exists()

    def test_another_organisations_position_is_not_found(self, client):
        result = found()
        theirs = found(name="Other Co", email="boss@other.test", code="CODE-OTHER")
        their_position = add_position(organization=theirs.organization, name="Their Manager")

        response = assign(
            client,
            result,
            newcomer(result).id,
            {"app": "dms", "role": "dms.manager", "position": str(their_position.pk)},
        )

        assert response.status_code == 404

    def test_a_pending_person_carries_it_and_joins_in_it(self, client):
        result = found()
        invitation = Invitation.objects.create(
            organization=result.organization,
            email="kiran@acme.test",
            first_name="Kiran",
            last_name="R",
            token="kiran-token",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        position = a_dms_position(result.organization)

        response = assign(
            client,
            result,
            invitation.id,
            {"app": "dms", "role": "dms.manager", "position": position},
        )
        joined = accept_invitation(token="kiran-token", password=PASSWORD).membership

        assert response.status_code == 200, response.content
        assert str(grant(joined).position_id) == position


class TestAssignUsers:
    def _post(self, client, result, users, **extra):
        return as_owner(client, result).post(
            ASSIGN_USERS.format(slug=result.organization.slug, app="dms"),
            {"users": [str(u) for u in users], "role": "dms.manager", **extra},
            format="json",
        )

    def test_needs_a_position_and_gives_nobody_without_one(self, client):
        result = found()
        a, b = newcomer(result), newcomer(result, "b@acme.test")

        response = self._post(client, result, [a.id, b.id])

        assert response.status_code == 422
        assert code_of(response) == "position_required"
        assert not MembershipAppAccess.objects.filter(membership__in=[a, b]).exists()

    def test_everybody_gets_the_one_position(self, client):
        result = found()
        a, b = newcomer(result), newcomer(result, "b@acme.test")
        position = a_dms_position(result.organization)

        response = self._post(client, result, [a.id, b.id], position=position)

        assert response.status_code == 204, response.content
        assert {str(grant(a).position_id), str(grant(b).position_id)} == {position}


class TestAppTileEdit:
    def _edit(self, client, result, person_id, **body):
        return as_owner(client, result).put(
            APP_TILE.format(slug=result.organization.slug, id=person_id, app="dms"),
            {"role": "dms.manager", **body},
            format="json",
        )

    def test_changes_the_position_with_the_role(self, client):
        result = found()
        asha = newcomer(result)
        first = a_dms_position(result.organization)
        second = a_dms_position(result.organization, "Sales Manager")
        assign(client, result, asha.id, {"app": "dms", "role": "dms.manager", "position": first})

        response = self._edit(client, result, asha.id, position=second)

        assert response.status_code == 200, response.content
        assert str(grant(asha).position_id) == second

    def test_a_dms_edit_without_a_position_is_refused_and_changes_nothing(self, client):
        result = found()
        asha = newcomer(result)
        first = a_dms_position(result.organization)
        assign(client, result, asha.id, {"app": "dms", "role": "dms.manager", "position": first})

        response = self._edit(client, result, asha.id, role="dms.technician")

        assert response.status_code == 422
        assert code_of(response) == "position_required"
        assert str(grant(asha).position_id) == first
        assert grant(asha).roles.get().role.code == "dms.manager"

    def test_a_pending_person_s_position_changes_on_the_invitation(self, client):
        result = found()
        invitation = Invitation.objects.create(
            organization=result.organization,
            email="kiran@acme.test",
            token="kiran-token",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        first = a_dms_position(result.organization)
        second = a_dms_position(result.organization, "Sales Manager")
        assign(
            client, result, invitation.id, {"app": "dms", "role": "dms.manager", "position": first}
        )

        response = self._edit(client, result, invitation.id, position=second)

        assert response.status_code == 200, response.content
        pending = InvitationAppGrant.objects.get(invitation=invitation, app_id=AppCode.DMS)
        assert str(pending.position_id) == second


class TestDmsSettingsUsers:
    def test_add_user_needs_a_position(self, client):
        result = found()
        body = {
            "first_name": "Priya",
            "last_name": "M",
            "email": "p@acme.test",
            "role": "dms.manager",
        }

        refused = as_owner(client, result).post(
            DMS_USERS.format(slug=result.organization.slug), body, format="json"
        )
        given = as_owner(client, result).post(
            DMS_USERS.format(slug=result.organization.slug),
            {**body, "position": a_dms_position(result.organization)},
            format="json",
        )

        assert refused.status_code == 422
        assert code_of(refused) == "position_required"
        assert (
            not Invitation.objects.filter(email="p@acme.test")
            .exclude(pk=given.json()["id"])
            .exists()
        )
        assert given.status_code == 201, given.content
        assert given.json()["position"]["name"] == "Sales Executive"

    def test_edit_changes_the_position(self, client):
        result = found()
        asha = newcomer(result)
        first = a_dms_position(result.organization)
        second = a_dms_position(result.organization, "Sales Manager")
        assign(client, result, asha.id, {"app": "dms", "role": "dms.manager", "position": first})

        response = as_owner(client, result).put(
            f"{DMS_USERS.format(slug=result.organization.slug)}{asha.id}/",
            {
                "first_name": "Asha",
                "last_name": "K",
                "email": "asha@acme.test",
                "role": "dms.manager",
                "position": second,
            },
            format="json",
        )

        assert response.status_code == 200, response.content
        assert response.json()["position"] == {"id": second, "name": "Sales Manager"}
        assert str(grant(asha).position_id) == second

    def test_the_owner_s_row_shows_the_owner_position(self, client):
        result = found()

        rows = as_owner(client, result).get(DMS_USERS.format(slug=result.organization.slug)).json()

        assert rows[0]["is_owner"] is True
        assert rows[0]["position"]["name"] == "Owner"


class TestThePositionChoices:
    """What the forms offer: the chart without the Owner position, in chart order."""

    ADMIN = "/api/v1/orgs/{slug}/admin/applications/{app}/positions/"
    DMS = "/api/v1/orgs/{slug}/dms/settings/position-choices/"

    def test_the_admin_panel_s_list_leaves_out_the_owner_position(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")
        add_position(
            organization=result.organization, name="Sales Executive", reports_to_id=manager.pk
        )

        rows = (
            as_owner(client, result)
            .get(self.ADMIN.format(slug=result.organization.slug, app="dms"))
            .json()
        )

        assert [(r["name"], r["reports_to"]) for r in rows] == [
            ("Sales Manager", "Owner"),
            ("Sales Executive", "Sales Manager"),
        ]

    def test_every_app_offers_the_same_chart(self, client):
        result = found()
        add_position(organization=result.organization, name="Accountant")

        response = as_owner(client, result).get(
            self.ADMIN.format(slug=result.organization.slug, app="crm")
        )

        assert response.status_code == 200
        assert [r["name"] for r in response.json()] == ["Accountant"]

    def test_the_admin_panel_offers_none(self, client):
        result = found()
        add_position(organization=result.organization, name="Accountant")

        response = as_owner(client, result).get(
            self.ADMIN.format(slug=result.organization.slug, app="admin")
        )

        assert response.status_code == 200
        assert response.json() == []

    def test_dms_settings_list_is_the_same(self, client):
        result = found()
        add_position(organization=result.organization, name="Technician")

        rows = as_owner(client, result).get(self.DMS.format(slug=result.organization.slug)).json()

        assert [r["name"] for r in rows] == ["Technician"]

    def test_somebody_who_may_not_give_apps_cannot_read_them(self, client):
        result = found()
        person = newcomer(result)
        client.force_authenticate(user=person.user)

        assert (
            client.get(self.ADMIN.format(slug=result.organization.slug, app="dms")).status_code
            == 403
        )
        assert client.get(self.DMS.format(slug=result.organization.slug)).status_code == 403
