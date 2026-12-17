"""
The Admin panel -> Security & Controls -> Position, the endpoints (the owner,
2026-12-17; DMS settings' until then), and each person's position on `/me`.

`/api/v1/orgs/<slug>/admin/positions/`: the organisation's ONE chart (GET), New
Position (POST), Edit with Reports to (PUT `<id>/`), Delete (DELETE `<id>/`),
and the People tab (GET `<id>/people/`). Gated on `admin.position.*`, held by
the Organisation admin role and ORGANISATION-ONLY (never given at a territory --
`test_territory_admins.py`). The rules are the services'
(`test_position_services.py`); these test the doors.
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.exceptions import PositionIsTheTopError
from core.organizations.models import ActivationCode, Membership, Position, Territory
from core.organizations.services import add_position, grant_app_access, sign_up
from core.permissions.models import AppCode, Permission, Role, RolePermission

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
]


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def found(name="Acme Water", email="owner@acme.test", code="CODE-ACME"):
    ActivationCode.objects.create(code=code)
    return sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
    )


def member(result, *, email, role_code="dms.manager", position=None, place=None):
    user = User.objects.create_user(
        email=email, password="x", first_name=email.split("@")[0].title()
    )
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(code=role_code),
        territories=[place or Territory.objects.root_for(result.organization)],
        position=position,
    )
    return membership


def url(result, rest=""):
    return f"/api/v1/orgs/{result.organization.slug}/admin/positions/{rest}"


def organisation_admin(result, *, email, role=None):
    """Somebody holding an Admin panel role at the organisation (the root)."""
    user = User.objects.create_user(email=email, password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership,
        app=AppCode.ADMIN,
        role=role or Role.objects.get(code="admin.org_admin"),
        territories=[Territory.objects.root_for(result.organization)],
    )
    return membership


def as_owner(client, result):
    client.force_authenticate(user=result.user)
    return client


def chart(client, result):
    response = as_owner(client, result).get(url(result))
    assert response.status_code == 200, response.content
    return response.json()


class TestTheChart:
    def test_the_organisation_first_then_each_position_after_whom_it_reports_to(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")
        executive = add_position(
            organization=result.organization, name="Sales Executive", reports_to_id=manager.pk
        )
        member(result, email="ravi@acme.test", position=executive)

        rows = chart(client, result)

        top = rows[0]
        # The top is the Owner position, and the owner holds it (2026-11-27).
        assert (top["name"], top["is_root"], top["parent_id"]) == ("Owner", True, None)
        assert top["people_count"] == 1
        by_name = {row["name"]: row for row in rows}
        assert by_name["Sales Manager"]["parent_id"] == top["id"]
        assert by_name["Sales Executive"]["parent_id"] == str(manager.pk)
        assert by_name["Sales Executive"]["people_count"] == 1
        assert by_name["Sales Manager"]["people_count"] == 0
        assert set(top) == {
            "id",
            "name",
            "description",
            "share_with_peers",
            "parent_id",
            "is_root",
            "people_count",
        }

    def test_only_this_organisations_chart(self, client):
        ours = found()
        theirs = found(name="Other Co", email="boss@other.test", code="CODE-OTHER")
        add_position(organization=theirs.organization, name="Their Manager")

        names = [row["name"] for row in chart(client, ours)]

        assert names == ["Owner"]


class TestNewPosition:
    def test_adds_it_and_answers_with_the_row(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")

        response = as_owner(client, result).post(
            url(result),
            {
                "name": "Sales Executive",
                "description": "Field sales",
                "share_with_peers": True,
                "reports_to_id": str(manager.pk),
            },
            format="json",
        )

        assert response.status_code == 201, response.content
        body = response.json()
        assert body["parent_id"] == str(manager.pk)
        assert (body["description"], body["share_with_peers"]) == ("Field sales", True)

    def test_a_taken_name_is_409(self, client):
        result = found()
        add_position(organization=result.organization, name="Sales Manager")

        response = as_owner(client, result).post(
            url(result), {"name": "SALES MANAGER"}, format="json"
        )

        assert response.status_code == 409
        assert response.json()["code"] == "position_name_taken"

    def test_reporting_to_another_organisations_position_is_404(self, client):
        result = found()
        theirs = found(name="Other Co", email="boss@other.test", code="CODE-OTHER")
        their_manager = add_position(organization=theirs.organization, name="Their Manager")

        response = as_owner(client, result).post(
            url(result), {"name": "Exec", "reports_to_id": str(their_manager.pk)}, format="json"
        )

        assert response.status_code == 404


class TestEdit:
    def test_changes_the_details_and_moves_with_reports_to(self, client):
        result = found()
        north = add_position(organization=result.organization, name="North Head")
        manager = add_position(organization=result.organization, name="Sales Manager")

        response = as_owner(client, result).put(
            url(result, f"{manager.pk}/"),
            {"name": "Sales Head", "reports_to_id": str(north.pk)},
            format="json",
        )

        assert response.status_code == 200, response.content
        assert (response.json()["name"], response.json()["parent_id"]) == (
            "Sales Head",
            str(north.pk),
        )

    def test_reports_to_left_out_stays_put(self, client):
        result = found()
        north = add_position(organization=result.organization, name="North Head")
        manager = add_position(
            organization=result.organization, name="Sales Manager", reports_to_id=north.pk
        )

        response = as_owner(client, result).put(
            url(result, f"{manager.pk}/"), {"name": "Sales Manager"}, format="json"
        )

        assert response.json()["parent_id"] == str(north.pk)

    def test_under_itself_is_409(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")

        response = as_owner(client, result).put(
            url(result, f"{manager.pk}/"),
            {"name": "Sales Manager", "reports_to_id": str(manager.pk)},
            format="json",
        )

        assert response.status_code == 409
        assert response.json()["code"] == "position_move_into_itself"

    def test_the_top_is_409(self, client):
        result = found()
        top = Position.objects.root_for(result.organization)

        response = as_owner(client, result).put(
            url(result, f"{top.pk}/"), {"name": "Head Office"}, format="json"
        )

        assert response.status_code == 409
        assert response.json()["code"] == "position_is_the_top"

    def test_another_organisations_position_is_404(self, client):
        result = found()
        theirs = found(name="Other Co", email="boss@other.test", code="CODE-OTHER")
        their_manager = add_position(organization=theirs.organization, name="Their Manager")

        response = as_owner(client, result).put(
            url(result, f"{their_manager.pk}/"), {"name": "Mine now"}, format="json"
        )

        assert response.status_code == 404
        assert Position.objects.get(pk=their_manager.pk).name == "Their Manager"

    def test_a_malformed_id_is_404(self, client):
        result = found()

        response = as_owner(client, result).put(url(result, "not-a-uuid/"), {"name": "X"})

        assert response.status_code == 404


class TestDelete:
    def test_an_unused_position_goes(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")

        response = as_owner(client, result).delete(url(result, f"{manager.pk}/"))

        assert response.status_code == 204
        assert not Position.objects.filter(pk=manager.pk).exists()

    def test_a_held_position_is_409_and_says_how_many(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")
        member(result, email="ravi@acme.test", position=manager)

        response = as_owner(client, result).delete(url(result, f"{manager.pk}/"))

        assert response.status_code == 409
        assert response.json()["code"] == "position_held"
        assert "1 person holds it" in response.json()["detail"]
        assert Position.objects.filter(pk=manager.pk).exists()


class TestPeople:
    def test_lists_who_holds_it_by_name_never_the_owner(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")
        member(result, email="zara@acme.test", position=manager)
        member(result, email="arun@acme.test", position=manager)
        member(result, email="other@acme.test")

        response = as_owner(client, result).get(url(result, f"{manager.pk}/people/"))

        assert response.status_code == 200, response.content
        people = response.json()
        assert [p["email"] for p in people] == ["arun@acme.test", "zara@acme.test"]
        assert people[0]["role"] == {"code": "dms.manager", "name": "Manager"}
        assert people[0]["places"] == ["Acme Water"]
        assert (people[0]["app"], people[0]["app_name"]) == ("dms", "DMS")

    def test_one_row_per_app_and_the_chart_counts_people(self, client):
        """Held per app (2026-12-17): DMS and CRM are two rows, one person."""
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")
        ravi = member(result, email="ravi@acme.test", position=manager)
        AppSubscription.objects.create(
            organization=result.organization, app_id=AppCode.CRM, status=SubscriptionStatus.ACTIVE
        )
        grant_app_access(
            membership=ravi,
            app=AppCode.CRM,
            role=Role.objects.get(code="crm.member"),
            territories=[Territory.objects.root_for(result.organization)],
            position=manager,
        )

        people = as_owner(client, result).get(url(result, f"{manager.pk}/people/")).json()
        rows = {row["name"]: row for row in chart(client, result)}

        assert [(p["email"], p["app"]) for p in people] == [
            ("ravi@acme.test", "crm"),
            ("ravi@acme.test", "dms"),
        ]
        assert rows["Sales Manager"]["people_count"] == 1


class TestWhoMay:
    def test_an_organisation_admin_may(self, client):
        result = found()
        admin = organisation_admin(result, email="admin@acme.test")

        client.force_authenticate(user=admin.user)
        response = client.post(url(result), {"name": "Accountant"}, format="json")

        assert response.status_code == 201, response.content
        assert client.get(url(result)).status_code == 200

    def test_the_old_dms_settings_address_is_gone(self, client):
        result = found()

        response = as_owner(client, result).get(
            f"/api/v1/orgs/{result.organization.slug}/dms/settings/positions/"
        )

        assert response.status_code == 404

    @pytest.mark.parametrize("role_code", ["dms.group_operations", "dms.system_admin"])
    def test_a_dms_role_is_refused_every_act(self, client, role_code):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")
        person = member(result, email="hq@acme.test", role_code=role_code)

        client.force_authenticate(user=person.user)

        assert client.get(url(result)).status_code == 403
        assert client.post(url(result), {"name": "X"}, format="json").status_code == 403
        assert client.put(url(result, f"{manager.pk}/"), {"name": "Y"}).status_code == 403
        assert client.delete(url(result, f"{manager.pk}/")).status_code == 403
        assert client.get(url(result, f"{manager.pk}/people/")).status_code == 403
        assert Position.objects.get(pk=manager.pk).name == "Sales Manager"

    def test_another_organisations_owner_gets_not_found(self, client):
        ours = found()
        theirs = found(name="Other Co", email="boss@other.test", code="CODE-OTHER")

        client.force_authenticate(user=theirs.user)

        assert client.get(url(ours)).status_code == 404

    def test_signed_out_is_401(self, client):
        assert client.get(url(found())).status_code == 401


class TestEachActIsItsOwnPermission:
    """An Admin panel role that may SEE the chart and nothing else is refused each change."""

    @pytest.fixture
    def looker(self, client):
        result = found()
        role = Role.objects.create(
            code="admin.chart_looker",
            name="Chart looker",
            app_id=AppCode.ADMIN,
            level="org",
            summary="Sees the position chart.",
            organization_id=result.organization.pk,
        )
        RolePermission.objects.create(
            role=role, permission=Permission.objects.get(code="admin.position.view")
        )
        person = organisation_admin(result, email="looker@acme.test", role=role)
        manager = add_position(organization=result.organization, name="Sales Manager")
        client.force_authenticate(user=person.user)
        return result, manager

    def test_seeing_is_allowed(self, client, looker):
        result, manager = looker
        assert client.get(url(result)).status_code == 200
        assert client.get(url(result, f"{manager.pk}/people/")).status_code == 200

    def test_new(self, client, looker):
        result, _manager = looker
        assert client.post(url(result), {"name": "Exec"}, format="json").status_code == 403
        assert not Position.objects.filter(name="Exec").exists()

    def test_edit(self, client, looker):
        result, manager = looker
        response = client.put(url(result, f"{manager.pk}/"), {"name": "Renamed"}, format="json")
        assert response.status_code == 403
        assert Position.objects.get(pk=manager.pk).name == "Sales Manager"

    def test_delete(self, client, looker):
        result, manager = looker
        assert client.delete(url(result, f"{manager.pk}/")).status_code == 403
        assert Position.objects.filter(pk=manager.pk).exists()


class TestMe:
    """Each app's entry on `/me` names the person's position on its chart."""

    def _dms(self, client, user):
        client.force_authenticate(user=user)
        response = client.get("/api/v1/me/")
        assert response.status_code == 200, response.content
        return next(a for a in response.json()["memberships"][0]["apps"] if a["key"] == "dms")

    def test_a_person_sees_their_position(self, client):
        result = found()
        manager = add_position(organization=result.organization, name="Sales Manager")
        person = member(result, email="ravi@acme.test", position=manager)

        dms = self._dms(client, person.user)

        assert dms["position"] == {"id": str(manager.pk), "name": "Sales Manager"}

    def test_none_before_one_is_given(self, client):
        result = found()
        person = member(result, email="ravi@acme.test")

        assert self._dms(client, person.user)["position"] is None

    def test_the_owner_holds_the_owner_position(self, client):
        result = found()
        top = Position.objects.root_for(result.organization)

        assert self._dms(client, result.user)["position"] == {"id": str(top.pk), "name": "Owner"}


class TestTheOwnerPosition:
    """
    The top of the chart is the OWNER position (the owner, 2026-11-27): made at
    sign-up like the territory tree's organisation box, held by the owner by
    rule, and given to nobody else.
    """

    def test_sign_up_makes_it(self):
        result = found()

        top = Position.objects.get(organization=result.organization, is_root=True)
        assert top.name == "Owner"

    def test_its_people_tab_is_the_owner(self, client):
        result = found()
        top = Position.objects.root_for(result.organization)

        people = as_owner(client, result).get(url(result, f"{top.pk}/people/")).json()

        assert [p["email"] for p in people] == ["owner@acme.test"]
        assert people[0]["role"] == {"code": "owner", "name": "Owner"}

    def test_nobody_else_is_given_it(self):
        result = found()
        top = Position.objects.root_for(result.organization)

        with pytest.raises(PositionIsTheTopError):
            member(result, email="ravi@acme.test", position=top)

    def test_a_new_position_cannot_take_its_name(self, client):
        result = found()

        response = as_owner(client, result).post(url(result), {"name": "OWNER"}, format="json")

        assert response.status_code == 409
        assert response.json()["code"] == "position_name_taken"
