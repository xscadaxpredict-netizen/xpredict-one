"""
APPS ARE GIVEN BY PLACING SOMEBODY IN A TERRITORY (the owner, 2026-12-22).

Giving apps and placing people were separate acts on separate screens, so
somebody could hold an app their territory did not run. Now a territory's
Assign users seats each person there AND gives them apps -- only apps that
territory runs, each with its role and position -- in one transaction.
Admin panel -> Users -> Assign applications and Applications -> Assign users
are gone.

The owner's answers: several apps at once; an app added later from the same
People tab; (a) both acts' permissions; (b) pending people join first; (c)
somebody holding apps but seated nowhere keeps them and gains those chosen.
Each refusal is asserted by its code, so another rule cannot pass for it.
"""

from __future__ import annotations

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, an_app, joined, kind_under
from core.billing.models import AppSubscription
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    MembershipAppAccess,
    Territory,
    TerritoryKind,
)
from core.organizations.services import (
    add_territory,
    grant_app_access,
    sign_up,
    switch_on_app,
)
from core.permissions.models import AppCode, Permission, Role, RolePermission

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

GSTIN = "27AAPFU0939F1ZV"


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def found(name="Acme Water", email="owner@acme.test", code="CODE-ACME", crm=True):
    ActivationCode.objects.create(code=code)
    result = sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
    )
    if crm:
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
    return result


def root(result):
    return Territory.objects.root_for(result.organization)


def box(result, name, kind=None, parent=None, crm=False):
    kind = kind or kind_under(parent)
    territory = add_territory(
        organization=result.organization,
        kind=kind,
        name=name,
        parent_id=parent.pk if parent else None,
        gstin=GSTIN if kind == TerritoryKind.DEALER else "",
    )
    if crm:
        switch_on_app(territory=territory, app="crm")
    return territory


def url(result, territory, rest="", app=None):
    query = f"?app={app}" if app else ""
    return (
        f"/api/v1/orgs/{result.organization.slug}/admin/territories/{territory.pk}/"
        f"people/{rest}{query}"
    )


def place(client, result, territory, people, apps, user=None, app=None):
    client.force_authenticate(user=user or result.user)
    return client.post(
        url(result, territory, app=app),
        {"users": [str(p.pk) for p in people], "apps": apps},
        format="json",
    )


def crm(result, **extra):
    return an_app(result.organization, app="crm", role="crm.member", **extra)


def holdings(person) -> dict[str, list[str]]:
    """Each app they hold -> where it sits."""
    out = {}
    for grant in MembershipAppAccess.objects.filter(membership=person):
        out[grant.app_id] = sorted(p.territory.display_name for p in grant.territories.all())
    return out


def code_of(response) -> str:
    body = response.json()
    errors = body.get("errors") or []
    return errors[0]["code"] if errors else body.get("code")


class TestPlacingGivesApps:
    def test_somebody_holding_nothing_is_seated_with_the_app_role_and_position(self, client):
        result = found()
        north = box(result, "North")
        asha = joined(result.organization, "asha@acme.test")
        given = an_app(result.organization, role="dms.admin")

        response = place(client, result, north, [asha], [given])

        assert response.status_code == 200, response.content
        assert holdings(asha) == {"dms": ["North"]}
        grant = MembershipAppAccess.objects.get(membership=asha, app_id=AppCode.DMS)
        assert grant.roles.get().role.code == "dms.admin"
        assert str(grant.position_id) == given["position"]
        assert [row["email"] for row in response.json()] == ["asha@acme.test"]

    def test_several_apps_at_once(self, client):
        result = found()
        north = box(result, "North", crm=True)
        asha = joined(result.organization, "asha@acme.test")

        response = place(client, result, north, [asha], [an_app(result.organization), crm(result)])

        assert response.status_code == 200, response.content
        assert holdings(asha) == {"dms": ["North"], "crm": ["North"]}

    def test_several_people_get_the_same_apps(self, client):
        result = found()
        north = box(result, "North")
        asha = joined(result.organization, "asha@acme.test")
        ravi = joined(result.organization, "ravi@acme.test")

        response = place(client, result, north, [asha, ravi], [an_app(result.organization)])

        assert response.status_code == 200, response.content
        assert holdings(asha) == holdings(ravi) == {"dms": ["North"]}

    def test_somebody_already_here_is_given_another_app(self, client):
        """The owner, 2026-12-22 (2): adding an app later, from the same People tab."""
        result = found()
        north = box(result, "North", crm=True)
        asha = joined(result.organization, "asha@acme.test")
        place(client, result, north, [asha], [an_app(result.organization)])

        response = place(client, result, north, [asha], [crm(result)])

        assert response.status_code == 200, response.content
        assert holdings(asha) == {"dms": ["North"], "crm": ["North"]}

    def test_somebody_already_here_with_no_app_chosen_has_nothing_to_do(self, client):
        result = found()
        north = box(result, "North")
        asha = joined(result.organization, "asha@acme.test")
        place(client, result, north, [asha], [an_app(result.organization)])

        response = place(client, result, north, [asha], [])

        assert response.status_code == 409
        assert code_of(response) == "already_in_territory"

    def test_older_data_keeps_what_it_holds_and_gains_the_chosen(self, client):
        """(c): somebody holding DMS but seated nowhere."""
        result = found()
        north = box(result, "North", crm=True)
        asha = joined(result.organization, "asha@acme.test")
        grant_app_access(
            membership=asha,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.admin"),
            territories=[],
        )

        response = place(client, result, north, [asha], [crm(result)])

        assert response.status_code == 200, response.content
        assert holdings(asha) == {"dms": ["North"], "crm": ["North"]}

    def test_older_data_with_no_app_chosen_is_seated_with_what_it_holds(self, client):
        result = found()
        north = box(result, "North")
        asha = joined(result.organization, "asha@acme.test")
        grant_app_access(
            membership=asha,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.admin"),
            territories=[],
        )

        response = place(client, result, north, [asha], [])

        assert response.status_code == 200, response.content
        assert holdings(asha) == {"dms": ["North"]}

    def test_somebody_holding_nothing_must_be_given_an_app(self, client):
        result = found()
        asha = joined(result.organization, "asha@acme.test")

        response = place(client, result, box(result, "North"), [asha], [])

        assert response.status_code == 422
        assert code_of(response) == "required"
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_the_answer_is_the_tab_s_app(self, client):
        result = found()
        north = box(result, "North", crm=True)
        asha = joined(result.organization, "asha@acme.test")

        response = place(
            client, result, north, [asha], [an_app(result.organization), crm(result)], app="crm"
        )

        assert response.status_code == 200, response.content
        assert [row["role"]["code"] for row in response.json()] == ["crm.member"]

    def test_at_the_organisation_any_subscribed_app_is_given(self, client):
        result = found()
        asha = joined(result.organization, "asha@acme.test")

        response = place(client, result, root(result), [asha], [crm(result)])

        assert response.status_code == 200, response.content
        assert holdings(asha) == {"crm": ["Acme Water"]}


class TestWhatIsRefused:
    def test_an_app_this_territory_does_not_run(self, client):
        result = found()
        north = box(result, "North")  # CRM not switched on
        asha = joined(result.organization, "asha@acme.test")

        response = place(client, result, north, [asha], [an_app(result.organization), crm(result)])

        assert response.status_code == 409
        assert code_of(response) == "app_not_running_here"
        assert "North" in response.json()["detail"]
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_an_app_the_organisation_has_not_bought(self, client):
        result = found(crm=False)
        asha = joined(result.organization, "asha@acme.test")

        response = place(client, result, root(result), [asha], [crm(result)])

        assert response.status_code == 409
        assert code_of(response) == "app_not_subscribed"

    def test_another_app_s_role(self, client):
        result = found()
        asha = joined(result.organization, "asha@acme.test")
        wrong = {**an_app(result.organization), "role": "crm.member"}

        response = place(client, result, box(result, "North"), [asha], [wrong])

        assert response.status_code == 409
        assert code_of(response) == "role_scope_mismatch"

    def test_the_same_app_twice(self, client):
        result = found()
        asha = joined(result.organization, "asha@acme.test")
        dms = an_app(result.organization)

        response = place(client, result, box(result, "North"), [asha], [dms, dms])

        assert response.status_code == 422
        assert code_of(response) == "duplicate"

    def test_an_app_they_already_hold(self, client):
        result = found()
        north = box(result, "North")
        asha = joined(result.organization, "asha@acme.test")
        place(client, result, north, [asha], [an_app(result.organization)])

        response = place(client, result, north, [asha], [an_app(result.organization)])

        assert response.status_code == 409
        assert code_of(response) == "app_already_held"

    def test_the_owner(self, client):
        result = found()
        owner = Membership.objects.get(user=result.user)

        response = place(client, result, root(result), [owner], [crm(result)])

        assert response.status_code == 409
        assert code_of(response) == "owner_holds_every_app"

    def test_somebody_pending_joins_first(self, client):
        """(b): an invitation sits nowhere; their app's own Add User gives it them."""
        result = found()
        invitation = Invitation.objects.create(
            organization=result.organization,
            email="kiran@acme.test",
            token="kiran-token",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )

        response = place(
            client, result, box(result, "North"), [invitation], [an_app(result.organization)]
        )

        assert response.status_code == 409
        assert code_of(response) == "pending_person_cannot_be_placed"
        assert not invitation.app_grants.exists()

    def test_somebody_working_elsewhere_means_nobody_gets_anything(self, client):
        result = found()
        north = box(result, "North")
        south = box(result, "South")
        asha = joined(result.organization, "asha@acme.test")
        ravi = joined(result.organization, "ravi@acme.test")
        place(client, result, south, [ravi], [an_app(result.organization)])

        response = place(client, result, north, [asha, ravi], [an_app(result.organization)])

        assert response.status_code == 409
        assert code_of(response) == "already_placed"
        assert "works at South. Remove them there first." in response.json()["detail"]
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_a_territory_s_own_role_is_given_there_and_not_beside_it(self, client):
        """R2: the role must fit THIS territory -- the one the person is seated at."""
        result = found()
        north = box(result, "North")
        south = box(result, "South")
        north_role = Role.objects.create(
            code="dms.north_lead",
            name="North lead",
            app_id=AppCode.DMS,
            level="org",
            summary=".",
            organization_id=result.organization.pk,
            territory_id=north.pk,
        )
        asha = joined(result.organization, "asha@acme.test")
        ravi = joined(result.organization, "ravi@acme.test")
        theirs = an_app(result.organization, role=north_role.code)

        beside = place(client, result, south, [asha], [theirs])
        there = place(client, result, north, [ravi], [theirs])

        assert beside.status_code == 409
        assert code_of(beside) == "role_not_for_this_territory"
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()
        assert there.status_code == 200, there.content

    def test_the_old_one_app_body_is_refused_not_ignored(self, client):
        result = found()
        asha = joined(result.organization, "asha@acme.test")
        client.force_authenticate(user=result.user)

        response = client.post(
            url(result, box(result, "North")),
            {"app": "dms", "users": [str(asha.pk)], "can_see": []},
            format="json",
        )

        assert response.status_code == 422
        assert {e["field"] for e in response.json()["errors"]} == {"app", "can_see"}

    def test_another_organisation_s_person_is_not_found(self, client):
        result = found()
        theirs = found(name="Other Co", email="boss@other.test", code="CODE-OTHER")
        them = joined(theirs.organization, "them@other.test")

        response = place(
            client, result, box(result, "North"), [them], [an_app(result.organization)]
        )

        assert response.status_code == 404
        assert not MembershipAppAccess.objects.filter(membership=them).exists()


class TestBothPermissions:
    """(a): placing (`admin.territory.assign_people`) AND giving (`admin.user.assign_app`)."""

    def _holder(self, result, codes):
        role = Role.objects.create(
            code="admin.placer",
            name="Placer",
            app_id=AppCode.ADMIN,
            level="org",
            summary=".",
            organization_id=result.organization.pk,
        )
        for code in ["admin.territory.view", "admin.user.view", *codes]:
            RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))
        person = joined(result.organization, "placer@acme.test")
        grant_app_access(
            membership=person, app=AppCode.ADMIN, role=role, territories=[root(result)]
        )
        return person

    @pytest.mark.parametrize(
        "codes", [["admin.territory.assign_people"], ["admin.user.assign_app"]]
    )
    def test_one_of_them_is_not_enough(self, client, codes):
        result = found()
        placer = self._holder(result, codes)
        asha = joined(result.organization, "asha@acme.test")

        response = place(
            client,
            result,
            box(result, "North"),
            [asha],
            [an_app(result.organization)],
            user=placer.user,
        )

        assert response.status_code == 403
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_both_are(self, client):
        result = found()
        placer = self._holder(result, ["admin.territory.assign_people", "admin.user.assign_app"])
        asha = joined(result.organization, "asha@acme.test")

        response = place(
            client,
            result,
            box(result, "North"),
            [asha],
            [an_app(result.organization)],
            user=placer.user,
        )

        assert response.status_code == 200, response.content
        assert holdings(asha) == {"dms": ["North"]}


class TestTheOldDoorsAreGone:
    def test_assign_applications(self, client):
        result = found()
        asha = joined(result.organization, "asha@acme.test")
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/users/{asha.pk}/apps/",
            {"apps": [an_app(result.organization)]},
            format="json",
        )

        assert response.status_code == 404
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()

    def test_the_applications_page_s_assign_users(self, client):
        result = found()
        asha = joined(result.organization, "asha@acme.test")
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/applications/dms/members/",
            {"users": [str(asha.pk)], "role": "dms.admin"},
            format="json",
        )

        assert response.status_code == 405
        assert not MembershipAppAccess.objects.filter(membership=asha).exists()


class TestCandidates:
    def _rows(self, client, result, territory):
        client.force_authenticate(user=result.user)
        return {
            row["email"]: row for row in client.get(url(result, territory, "candidates/")).json()
        }

    def test_somebody_holding_nothing_is_offered(self, client):
        result = found()
        joined(result.organization, "asha@acme.test")

        rows = self._rows(client, result, box(result, "North"))

        assert rows["asha@acme.test"]["held_apps"] == []
        assert rows["asha@acme.test"]["other_places"] == []

    def test_somebody_here_is_offered_while_an_app_here_is_left_to_give(self, client):
        result = found()
        north = box(result, "North", crm=True)
        asha = joined(result.organization, "asha@acme.test")
        place(client, result, north, [asha], [an_app(result.organization)])

        offered = self._rows(client, result, north)
        place(client, result, north, [asha], [crm(result)])
        after = self._rows(client, result, north)

        assert offered["asha@acme.test"]["held_apps"] == ["dms"]
        assert [p["name"] for p in offered["asha@acme.test"]["places"]] == ["North"]
        assert "asha@acme.test" not in after

    def test_a_question_about_one_app_is_ignored(self, client):
        result = found()
        joined(result.organization, "asha@acme.test")
        client.force_authenticate(user=result.user)

        rows = client.get(url(result, box(result, "North"), "candidates/", app="crm")).json()

        assert [row["email"] for row in rows] == ["asha@acme.test"]
