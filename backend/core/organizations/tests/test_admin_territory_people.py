"""
Assigning people to territories (the owner, 2026-11-24; C82 amended):

- ONLY APP ROLES: any DMS role at any territory.
- NO TERRITORY UNTIL ONE IS ASSIGNED: joining DMS places nobody, and somebody
  with no place sees no DMS records.
- A territory's People tab: who works here, Assign users, Remove.
- ONE TERRITORY PER PERSON, NO MOVE (the owner, 2026-12-15): Assign users
  refuses somebody placed elsewhere; to go elsewhere they are removed, then
  assigned. DMS Users -> Edit no longer takes a territory. In an app that does
  not use territories everybody starts at the organisation ("not placed yet"):
  assigning them elsewhere replaces it, removing them puts them back.
- PER APP since T3 (2026-12-14): the tab asks which app (`?app=` / `app`),
  places people only where that app runs, and is the Admin panel's own act,
  `admin.territory.assign_people`. "A territory's people hold DMS only" is gone.
"""

from __future__ import annotations

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position, kind_under
from core.accounts.models import User
from core.billing.models import AppSubscription
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    MembershipAppAccess,
    Territory,
    TerritoryKind,
)
from core.organizations.selectors import resolve_allowed_territories
from core.organizations.services import (
    accept_invitation,
    add_territory,
    assign_admin_role,
    grant_app_access,
    invite_to_app,
    sign_up,
    switch_on_app,
)
from core.permissions.models import AppCode, Permission, Role, RolePermission

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
]

GSTIN = "27AAPFU0939F1ZV"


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


def root(result, app=AppCode.DMS):
    return Territory.objects.root_for(result.organization)


def box(result, name, kind=None, parent=None):
    kind = kind or kind_under(parent)
    return add_territory(
        organization=result.organization,
        kind=kind,
        name=name,
        parent_id=parent.pk if parent else None,
        gstin=GSTIN if kind == TerritoryKind.DEALER else "",
    )


def member(result, *, email, role_code="dms.manager", places=(), app=AppCode.DMS):
    user = User.objects.create_user(email=email, password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership,
        app=app,
        role=Role.objects.get(code=role_code),
        territories=list(places),
    )
    return membership


def places_of(membership, app=AppCode.DMS):
    grant = MembershipAppAccess.objects.get(membership=membership, app_id=app)
    return sorted(p.territory.display_name for p in grant.territories.all())


def role_of(membership, app=AppCode.DMS):
    grant = MembershipAppAccess.objects.get(membership=membership, app_id=app)
    return grant.roles.get().role.code


def url(result, territory, rest="", app=AppCode.DMS):
    """The People tab's address; `?app=` names the app (harmless on a POST, whose body says it)."""
    return (
        f"/api/v1/orgs/{result.organization.slug}/admin/territories/{territory.pk}/"
        f"people/{rest}?app={app}"
    )


def user_url(result, person_id):
    return f"/api/v1/orgs/{result.organization.slug}/dms/settings/users/{person_id}/"


def as_owner(client, result):
    client.force_authenticate(user=result.user)
    return client


# --- No territory until one is assigned -------------------------------------------


class TestJoiningPlacesNobody:
    def test_accepting_a_dms_invitation_gives_dms_with_no_place(self):
        result = found()
        owner = Membership.objects.get(user=result.user)
        invitation = invite_to_app(
            actor=owner,
            organization=result.organization,
            app=AppCode.DMS,
            email="new@acme.test",
            first_name="New",
            last_name="Person",
            role="dms.manager",
            position=a_dms_position(result.organization),
        )
        joined = accept_invitation(
            token=invitation.token, password="correct horse battery staple"
        ).membership

        assert role_of(joined) == "dms.manager"
        assert places_of(joined) == []

    def test_somebody_with_no_place_sees_no_dms_records(self):
        result = found()
        nobody = member(result, email="n@acme.test")

        allowed = resolve_allowed_territories(
            Membership.objects.get(pk=nobody.pk), AppCode.DMS
        )

        # An EMPTY set -- restricted to nothing -- never None (= everything).
        assert allowed == frozenset()

    def test_the_organisation_box_is_exact_too_t4(self):
        """
        T4: placed at the organisation, you see the organisation's own records
        and what is ticked for you -- no longer "everywhere" (the owner alone is).
        """
        result = found()
        everywhere = member(result, email="e@acme.test", places=[root(result)])

        assert resolve_allowed_territories(everywhere, AppCode.DMS) == {root(result).pk}


class TestOnlyAppRoles:
    def test_add_user_offers_every_dms_role(self, client):
        result = found()

        codes = {
            r["code"]
            for r in as_owner(client, result)
            .get(f"/api/v1/orgs/{result.organization.slug}/dms/settings/invite-roles/")
            .json()
        }

        assert {"dms.manager", "dms.technician", "dms.group_operations"} <= codes

    def test_add_user_takes_a_role_that_was_dealership_only(self, client):
        result = found()

        response = as_owner(client, result).post(
            f"/api/v1/orgs/{result.organization.slug}/dms/settings/users/",
            {
                "first_name": "Priya",
                "last_name": "M",
                "email": "p@acme.test",
                "role": "dms.manager",
                "position": a_dms_position(result.organization),
            },
            format="json",
        )

        assert response.status_code == 201, response.content

    def test_an_organisation_role_works_at_a_dealer(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        hq = member(result, email="hq@acme.test", role_code="dms.group_operations")

        response = as_owner(client, result).post(
            url(result, delhi), {"users": [str(hq.pk)]}, format="json"
        )

        assert response.status_code == 200, response.content
        assert places_of(hq) == ["Delhi Motors"]
        assert role_of(hq) == "dms.group_operations"

    def test_edit_offers_every_role_to_somebody_at_a_dealer(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        person = member(result, email="m@acme.test", places=[delhi])

        codes = {
            r["code"]
            for r in as_owner(client, result).get(f"{user_url(result, person.pk)}roles/").json()
        }

        assert {"dms.manager", "dms.group_operations", "dms.fleet_viewer"} <= codes


# --- The People tab ---------------------------------------------------------------


class TestPeopleTab:
    def test_lists_the_people_placed_here_not_below_and_never_the_owner(self, client):
        result = found()
        north = box(result, "North")
        delhi = box(result, "Delhi Motors", None, north)
        member(result, email="rm@acme.test", role_code="dms.group_operations", places=[north])
        member(result, email="dm@acme.test", places=[north])
        member(result, email="below@acme.test", places=[delhi])

        body = as_owner(client, result).get(url(result, north)).json()

        assert [p["email"] for p in body] == ["dm@acme.test", "rm@acme.test"]
        both = next(p for p in body if p["email"] == "dm@acme.test")
        assert both["role"] == {"code": "dms.manager", "name": "Manager"}
        assert both["other_places"] == []
        assert both["access_status"] == "active"
        assert set(both) == {
            "id",
            "first_name",
            "last_name",
            "email",
            "role",
            "other_places",
            "access_status",
            # Assign users only: apps this territory does not run (2026-12-16).
            "apps_not_run_here",
            # Every app they hold, by name (2026-12-16).
            "apps",
            # What they see beside their places (T4), and every place with ids (T4b).
            "can_see",
            "places",
            # Assign users only: the apps they hold, by code (2026-12-22).
            "held_apps",
            # Why the viewer may not remove them (2026-12-23).
            "why_not",
        }

    def test_assign_places_people_not_placed_yet_and_keeps_their_role(self, client):
        result = found()
        north = box(result, "North")
        delhi = box(result, "Delhi Motors", None, north)
        meera = member(result, email="meera@acme.test", role_code="dms.service_advisor")
        newcomer = member(result, email="new@acme.test", role_code="dms.technician")

        response = as_owner(client, result).post(
            url(result, delhi), {"users": [str(meera.pk), str(newcomer.pk)]},
            format="json",
        )

        assert response.status_code == 200, response.content
        assert {p["email"] for p in response.json()} == {"meera@acme.test", "new@acme.test"}
        assert places_of(meera) == ["Delhi Motors"]
        assert role_of(meera) == "dms.service_advisor"
        assert places_of(newcomer) == ["Delhi Motors"]

    def test_somebody_placed_elsewhere_is_refused_naming_where_and_nobody_is_placed(
        self, client
    ):
        result = found()
        north = box(result, "North")
        jaipur = box(result, "Jaipur Motors", None, north)
        delhi = box(result, "Delhi Motors", None, north)
        meera = member(result, email="meera@acme.test", places=[jaipur])
        newcomer = member(result, email="new@acme.test")

        response = as_owner(client, result).post(
            url(result, delhi), {"users": [str(newcomer.pk), str(meera.pk)]},
            format="json",
        )

        assert response.status_code == 409
        body = response.json()
        assert body["code"] == "already_placed"
        assert "works at Jaipur Motors. Remove them there first." in body["detail"]
        assert places_of(meera) == ["Jaipur Motors"]
        assert places_of(newcomer) == []

    def test_assigning_somebody_already_here_assigns_nobody(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        here = member(result, email="here@acme.test", places=[delhi])
        newcomer = member(result, email="new@acme.test")

        response = as_owner(client, result).post(
            url(result, delhi), {"users": [str(newcomer.pk), str(here.pk)]},
            format="json",
        )

        assert response.status_code == 409
        assert response.json()["code"] == "already_in_territory"
        # All or nothing: the newcomer was not placed either.
        assert places_of(newcomer) == []

    def test_somebody_pending_cannot_be_placed(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        invitation = Invitation.objects.create(
            organization=result.organization,
            email="pending@acme.test",
            token="token-pending",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        invitation.app_grants.create(app_id=AppCode.DMS, role=Role.objects.get(code="dms.manager"))

        response = as_owner(client, result).post(
            url(result, delhi), {"users": [str(invitation.pk)]}, format="json"
        )

        assert response.status_code == 409
        assert response.json()["code"] == "pending_person_cannot_be_placed"

    def test_somebody_at_the_organisation_or_the_owner_is_refused(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        admin = member(
            result,
            email="admin@acme.test",
            app=AppCode.ADMIN,
            role_code="admin.org_admin",
            places=[root(result, AppCode.ADMIN)],
        )
        owner = Membership.objects.get(user=result.user)
        owner_client = as_owner(client, result)

        # The Admin panel sits at the organisation, so they already work there.
        refused = owner_client.post(url(result, delhi), {"users": [str(admin.pk)]}, format="json")
        assert refused.status_code == 409
        assert refused.json()["code"] == "already_placed"
        assert (
            owner_client.post(
                url(result, delhi), {"users": [str(owner.pk)]}, format="json"
            )
        ).status_code == 409

    def test_an_admin_panel_holder_works_at_the_organisation_and_stays_there(self, client):
        """
        One territory per person (2026-12-16): the Admin panel sits at the
        organisation, so its holder works there in every app -- placing them
        elsewhere is "already placed", and taking them away from it is refused.
        """
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        person = with_admin_panel(result, member(result, email="both@acme.test"))
        owner = as_owner(client, result)

        placed = owner.post(
            url(result, delhi), {"users": [str(person.pk)]}, format="json"
        )
        removed = owner.delete(url(result, root(result), f"{person.pk}/"))

        assert placed.status_code == 409
        assert placed.json()["code"] == "already_placed"
        assert removed.status_code == 409
        assert removed.json()["code"] == "admin_sits_at_the_root"
        assert places_of(person) == ["Acme Water"]

    def test_remove_takes_every_app_role_and_position_they_stay_a_member(self, client):
        """R2, the owner 2026-12-18: leaving a territory means starting fresh."""
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        one = member(result, email="one@acme.test", places=[delhi])
        owner = as_owner(client, result)

        assert owner.delete(url(result, delhi, f"{one.pk}/")).status_code == 204

        assert not MembershipAppAccess.objects.filter(membership=one).exists()
        assert Membership.objects.filter(pk=one.pk).exists()

    def test_remove_somebody_not_here_is_not_found(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        elsewhere = member(result, email="else@acme.test", places=[box(result, "North")])

        response = as_owner(client, result).delete(url(result, delhi, f"{elsewhere.pk}/"))

        assert response.status_code == 404

class TestTenantIsolation:
    def test_another_organisation_s_territory_and_people_are_not_found(self, client):
        ours = found()
        theirs = found(name="Other Co", email="boss@other.test", code="CODE-OTHER")
        their_box = box(theirs, "Their Region")
        their_person = member(theirs, email="them@other.test", places=[their_box])
        our_box = box(ours, "North")
        owner = as_owner(client, ours)

        # Their territory, under our address.
        assert owner.get(url(ours, their_box)).status_code == 404
        assert owner.post(url(ours, their_box), {"users": [str(their_person.pk)]},
                          format="json").status_code == 404
        # Their person, assigned to our territory.
        assert owner.post(url(ours, our_box), {"users": [str(their_person.pk)]},
                          format="json").status_code == 404
        assert places_of(their_person) == ["Their Region"]


# --- DMS Users -> Edit no longer places anybody (2026-12-15) -------------------------


def an_edit(result, **overrides):
    return {
        "position": a_dms_position(result.organization),
        "first_name": "Meera",
        "last_name": "Iyer",
        "email": "meera@acme.test",
        "role": "dms.service_advisor",
        **overrides,
    }


class TestEditDoesNotPlace:
    def test_a_territory_is_refused_and_nothing_is_saved(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        jaipur = box(result, "Jaipur Motors", TerritoryKind.DEALER)
        meera = member(result, email="meera@acme.test", role_code="dms.service_advisor",
                       places=[jaipur])

        response = as_owner(client, result).put(
            user_url(result, meera.pk),
            an_edit(result, first_name="Changed", territories=[str(delhi.pk)]),
            format="json",
        )

        assert response.status_code == 422
        assert places_of(meera) == ["Jaipur Motors"]
        meera.user.refresh_from_db()
        assert meera.user.first_name != "Changed"

    def test_an_edit_keeps_their_place_and_says_it(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        meera = member(result, email="meera@acme.test", role_code="dms.service_advisor",
                       places=[delhi])

        response = as_owner(client, result).put(
            user_url(result, meera.pk), an_edit(result), format="json"
        )

        assert response.status_code == 200, response.content
        assert places_of(meera) == ["Delhi Motors"]
        assert response.json()["places"] == [{"id": str(delhi.pk), "name": "Delhi Motors"}]

# --- Who may ------------------------------------------------------------------------


class TestPlacingIsItsOwnPermission:
    """
    T3: the People tab READS on `admin.territory.view`, and every act that
    places somebody needs `admin.territory.assign_people` -- the Admin panel's
    own permission, which the Organisation admin role holds.
    """

    @pytest.fixture
    def looker(self, client):
        result = found()
        role = Role.objects.create(
            code="admin.people_looker",
            name="People looker",
            app_id=AppCode.ADMIN,
            level="org",
            summary="Sees territories.",
            organization_id=result.organization.pk,
        )
        RolePermission.objects.create(
            role=role, permission=Permission.objects.get(code="admin.territory.view")
        )
        person = member(
            result,
            email="looker@acme.test",
            role_code=role.code,
            places=[root(result)],
            app=AppCode.ADMIN,
        )
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        target = member(result, email="t@acme.test", places=[delhi])
        client.force_authenticate(user=person.user)
        return result, delhi, target

    def test_sees_the_people_tab(self, client, looker):
        result, delhi, _target = looker
        assert client.get(url(result, delhi)).status_code == 200

    def test_cannot_assign_remove_or_list_candidates(self, client, looker):
        result, delhi, target = looker
        newcomer = member(result, email="new@acme.test")

        assert (
            client.post(
                url(result, delhi), {"users": [str(newcomer.pk)]}, format="json"
            ).status_code
            == 403
        )
        assert client.delete(url(result, delhi, f"{target.pk}/")).status_code == 403
        assert client.get(url(result, delhi, "candidates/")).status_code == 403
        assert places_of(newcomer) == []
        assert places_of(target) == ["Delhi Motors"]

    def test_an_organisation_admin_who_is_not_the_owner_places_people(self, client):
        """The T2b gap: Organisation admin holds `assign_people`, not `dms.user.update`."""
        result = found()
        admin = member(
            result,
            email="admin@acme.test",
            role_code="admin.org_admin",
            places=[root(result)],
            app=AppCode.ADMIN,
        )
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        newcomer = member(result, email="new@acme.test")
        client.force_authenticate(user=admin.user)

        response = client.post(
            url(result, delhi), {"users": [str(newcomer.pk)]}, format="json"
        )

        assert response.status_code == 200, response.content
        assert places_of(newcomer) == ["Delhi Motors"]

    def test_without_the_tree_s_view_the_tab_is_refused(self, client):
        result = found()
        person = member(result, email="nobody@acme.test", places=[root(result)])
        client.force_authenticate(user=person.user)

        assert client.get(url(result, box(result, "North"))).status_code == 403


# --- Apps per territory decide where people are placed (T3, 2026-12-14) -------------


def with_admin_panel(result, person):
    """
    Give a DMS person the Admin panel too, as Assign Admin does: it sits at the
    organisation, so they are placed there in every app (2026-12-16).
    """
    assign_admin_role(
        actor=Membership.objects.get(user=result.user),
        organization=result.organization,
        person_ids=[person.pk],
        role_code="admin.org_admin",
    )
    return Membership.objects.get(pk=person.pk)


class TestPlacedOnlyWhereTheAppRuns:
    @pytest.mark.parametrize("kind", [TerritoryKind.DEALER, TerritoryKind.WAREHOUSE])
    def test_another_app_that_runs_there_goes_along(self, client, kind):
        """Placing moves the person: every app they hold, at once (2026-12-16)."""
        result = found()
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
        place = box(result, "Somewhere", kind)
        switch_on_app(territory=place, app="crm")
        person = member(result, email="both@acme.test")
        grant_app_access(
            membership=person, app="crm", role=Role.objects.get(code="crm.member"), territories=[]
        )

        response = as_owner(client, result).post(
            url(result, place), {"users": [str(person.pk)]}, format="json"
        )

        assert response.status_code == 200, response.content
        assert places_of(person) == ["Somewhere"]
        assert places_of(person, "crm") == ["Somewhere"]

    def test_a_territory_not_running_the_app_refuses_naming_it(
        self, client, territories_run_nothing
    ):
        result = found()
        quiet = box(result, "Quiet Region")
        person = member(result, email="p@acme.test")

        response = as_owner(client, result).post(
            url(result, quiet), {"users": [str(person.pk)]}, format="json"
        )

        assert response.status_code == 409
        body = response.json()
        # They hold DMS, which does not run there (2026-12-16, naming it).
        assert body["code"] == "holds_app_not_run_here"
        assert "Quiet Region" in body["detail"]
        assert "DMS" in body["detail"]
        assert places_of(person) == []

    def test_somebody_at_a_region_is_not_made_an_organisation_admin(self, client):
        """An admin is organisation-wide: never placed at one territory (unchanged by T3)."""
        result = found()
        north = box(result, "North")
        person = member(result, email="rm@acme.test", places=[north])

        response = as_owner(client, result).post(
            f"/api/v1/orgs/{result.organization.slug}/admin/admins/",
            {"users": [str(person.pk)], "role": "admin.org_admin"},
            format="json",
        )

        assert response.status_code == 409
        assert not person.grants.filter(app_id=AppCode.ADMIN).exists()

    def test_dms_users_rows_no_longer_name_other_apps(self, client):
        """T3b: `other_apps` (what stood in the way of a place) is gone with its rule."""
        result = found()
        with_admin_panel(result, member(result, email="both@acme.test"))

        rows = (
            as_owner(client, result)
            .get(f"/api/v1/orgs/{result.organization.slug}/dms/settings/users/")
            .json()
        )

        assert all("other_apps" not in row for row in rows)

    def test_the_admin_panel_is_not_placed_from_a_territory(self, client):
        result = found()
        delhi = box(result, "Delhi Motors", TerritoryKind.DEALER)
        admin = member(
            result,
            email="admin@acme.test",
            role_code="admin.org_admin",
            places=[root(result)],
            app=AppCode.ADMIN,
        )

        response = as_owner(client, result).post(
            url(result, delhi, app=AppCode.ADMIN),
            {"users": [str(admin.pk)], "apps": [{"app": "admin", "role": "admin.org_admin"}]},
            format="json",
        )

        # Assign Admin's alone (2026-12-22, (6)): never given by placing.
        assert response.status_code == 409
        assert response.json()["code"] == "administration_not_grantable"


class TestThePeopleTabIsPerApp:
    def test_each_app_lists_its_own_people(self, client):
        result = found()
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
        north = box(result, "North")
        switch_on_app(territory=north, app="crm")
        dms_person = member(result, email="d@acme.test", places=[north])
        crm_person = member(
            result, email="c@acme.test", role_code="crm.member", places=[north], app="crm"
        )
        owner = as_owner(client, result)

        dms = {row["email"] for row in owner.get(url(result, north)).json()}
        crm = {row["email"] for row in owner.get(url(result, north, app="crm")).json()}

        assert dms == {dms_person.user.email}
        assert crm == {crm_person.user.email}

    def test_assign_places_people_in_the_named_app(self, client):
        result = found()
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
        north = box(result, "North")
        switch_on_app(territory=north, app="crm")
        person = member(result, email="c@acme.test", role_code="crm.member", app="crm")

        response = as_owner(client, result).post(
            url(result, north, app="crm"),
            {"users": [str(person.pk)]},
            format="json",
        )

        assert response.status_code == 200, response.content
        assert places_of(person, "crm") == ["North"]

    def test_removed_from_a_territory_every_app_sits_nowhere(self, client):
        """No app falls back to the organisation any more (2026-12-16)."""
        result = found()
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
        north = box(result, "North")
        switch_on_app(territory=north, app="crm")
        person = member(
            result, email="c@acme.test", role_code="crm.member", places=[north], app="crm"
        )

        response = as_owner(client, result).delete(url(result, north, f"{person.pk}/", app="crm"))

        assert response.status_code == 204
        # R2: and every app goes with the territory -- they start fresh.
        assert not MembershipAppAccess.objects.filter(membership=person).exists()

    def test_candidates_at_the_organisation_are_placed_there_like_anywhere(self, client):
        """The organisation is a place like any other now (2026-12-16)."""
        result = found()
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
        north = box(result, "North")
        switch_on_app(territory=north, app="crm")
        member(result, email="c@acme.test", role_code="crm.member", places=[root(result)],
               app="crm")

        rows = as_owner(client, result).get(url(result, north, "candidates/", app="crm")).json()

        assert [(r["email"], r["other_places"]) for r in rows] == [("c@acme.test", ["Acme Water"])]

    def test_an_unknown_app_is_not_found(self, client):
        result = found()
        response = as_owner(client, result).get(url(result, box(result, "North"), app="nope"))
        assert response.status_code == 404

    def test_candidates_are_everybody_joined_but_the_owner_and_who_has_all_here(self, client):
        """2026-12-22: placing gives apps, so candidates are no longer one app's holders."""
        result = found()
        north = box(result, "North")
        here = member(result, email="here@acme.test", places=[north])
        elsewhere = member(result, email="else@acme.test", places=[root(result)])
        member(
            result,
            email="admin@acme.test",
            role_code="admin.org_admin",
            places=[root(result)],
            app=AppCode.ADMIN,
        )

        rows = as_owner(client, result).get(url(result, north, "candidates/")).json()

        emails = {row["email"]: row for row in rows}
        assert elsewhere.user.email in emails
        # North runs DMS only and they hold it: nothing left to give them here.
        assert here.user.email not in emails
        # Offered, greyed by where they work.
        assert emails["admin@acme.test"]["other_places"] == ["Acme Water"]
        assert emails["admin@acme.test"]["held_apps"] == ["admin"]
        assert "owner@acme.test" not in emails
