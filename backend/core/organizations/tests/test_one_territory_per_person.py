"""
ONE TERRITORY PER PERSON, THE SAME IN EVERY APP (the owner, 2026-12-16; TA1).

- Every app a person holds sits at the same one territory, or they sit nowhere.
  `grant_app_access()` refuses a grant anywhere else (`PlacedElsewhereError`).
- They hold only apps their territory runs: a new app goes where they work and
  is refused if it does not run there; placing them is refused while they hold
  an app the territory does not run (`HoldsAppNotRunHereError`, naming it).
- Placing, removing and Delete territory's transfer move EVERY app at once.
- No app falls back to the organisation: not placed = nowhere, in every app.
  The organisation is a place like any other -- somebody there is "placed".
- The Admin panel sits at the organisation (until TB1): Assign Admin places
  somebody placed nowhere there in every app; somebody holding it cannot be
  taken away from the organisation (`AdminSitsAtTheRootError`).
- `organizations/0038` tidies what the old automatic organisation placement
  left, and refuses -- naming them -- people with two real places.
"""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_dms_position, kind_under
from core.accounts.models import User
from core.billing.models import AppSubscription
from core.organizations.exceptions import (
    AdminSitsAtTheRootError,
    AlreadyPlacedError,
    AppNotRunningHereError,
    HoldsAppNotRunHereError,
    PlacedElsewhereError,
)
from core.organizations.models import (
    ActivationCode,
    Membership,
    MembershipAppTerritory,
    MembershipAppViewTerritory,
    Territory,
    TerritoryApp,
    TerritoryKind,
)
from core.organizations.selectors import territory_candidates, territory_people
from core.organizations.services import (
    add_territory,
    assign_admin_role,
    assign_apps,
    assign_to_territory,
    delete_territory,
    grant_app_access,
    remove_from_territory,
    set_can_see,
    sign_up,
    switch_on_app,
)
from core.permissions.models import AppCode, Role
from shared.base_models import people_scope, territory_scope

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("territories_run_nothing", "exact_sight"),
]

SWITCH_OVER = importlib.import_module("core.organizations.migrations.0038_one_territory_per_person")
GSTIN = "27AAPFU0939F1ZV"


def found():
    """Acme, subscribed to DMS (sign-up's default) and CRM."""
    ActivationCode.objects.create(code="CODE-ACME")
    result = sign_up(
        activation_code="CODE-ACME",
        organization_name="Acme Water",
        email="owner@acme.test",
        password="correct horse battery staple",
    )
    result.organization.db_name = TEST_TENANT_ALIAS
    result.organization.save(update_fields=["db_name"])
    AppSubscription.objects.get_or_create(organization=result.organization, app_id=AppCode.CRM)
    return result


def box(result, name, parent=None, kind=None, apps=("dms",)):
    kind = kind or kind_under(parent)
    territory = add_territory(
        organization=result.organization,
        kind=kind,
        name=name,
        parent_id=parent.pk if parent else None,
        gstin=GSTIN if kind == TerritoryKind.DEALER else "",
    )
    # Its apps after it is made: a new territory has no location until it is
    # assigned one (2026-12-22) -- the conftest hook does that here.
    for app in apps:
        if not TerritoryApp.objects.filter(territory=territory, app_id=app).exists():
            switch_on_app(territory=territory, app=app)
    return territory


def root(result):
    return Territory.objects.root_for(result.organization)


def owner_of(result):
    return Membership.objects.get(user=result.user)


def member(result, *, email, places=(), app=AppCode.DMS, role_code="dms.manager"):
    user = User.objects.create_user(email=email, password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership,
        app=app,
        role=Role.objects.get(code=role_code),
        territories=list(places),
    )
    return membership


def give_crm(result, person):
    assign_apps(
        actor=owner_of(result),
        organization=result.organization,
        person_id=person.pk,
        apps=[
            {"app": "crm", "role": "crm.member", "position": a_dms_position(result.organization)}
        ],
    )


def where(person) -> dict[str, list[str]]:
    """Each app they hold -> the names of where it sits ("ORG" for the organisation)."""
    out: dict[str, list[str]] = {}
    for grant in Membership.objects.get(pk=person.pk).grants.all():
        out[grant.app_id] = sorted(
            "ORG" if p.territory.is_root else p.territory.name for p in grant.territories.all()
        )
    return out


@pytest.fixture
def acme():
    """Acme: North runs DMS and CRM, South runs DMS only."""
    result = found()
    north = box(result, "North", apps=("dms", "crm"))
    south = box(result, "South", apps=("dms",))
    return result, north, south


class TestANewAppGoesWhereTheyWork:
    def test_a_second_app_is_placed_at_their_territory(self, acme):
        result, north, _south = acme
        person = member(result, email="a@acme.test", places=[north])

        give_crm(result, person)

        assert where(person) == {"dms": ["North"], "crm": ["North"]}

    def test_an_app_their_territory_does_not_run_is_refused_and_nothing_given(self, acme):
        result, _north, south = acme
        person = member(result, email="a@acme.test", places=[south])

        with pytest.raises(AppNotRunningHereError, match="CRM does not run at South"):
            give_crm(result, person)

        assert where(person) == {"dms": ["South"]}

    def test_nobody_falls_back_to_the_organisation(self, acme):
        result, *_ = acme
        person = member(result, email="a@acme.test")

        give_crm(result, person)

        assert where(person) == {"dms": [], "crm": []}


class TestOneGrantNeverSitsElsewhere:
    def test_a_grant_at_another_territory_is_refused(self, acme):
        result, north, south = acme
        person = member(result, email="a@acme.test", places=[south])

        with pytest.raises(PlacedElsewhereError, match="works at South"):
            grant_app_access(
                membership=person,
                app=AppCode.CRM,
                role=Role.objects.get(code="crm.member"),
                territories=[north],
            )

    def test_a_placed_grant_for_somebody_placed_nowhere_is_refused(self, acme):
        result, north, _south = acme
        person = member(result, email="a@acme.test")

        with pytest.raises(PlacedElsewhereError, match="no territory yet"):
            grant_app_access(
                membership=person,
                app=AppCode.CRM,
                role=Role.objects.get(code="crm.member"),
                territories=[north],
            )


class TestPlacingMovesThePerson:
    def test_assigning_places_every_app_they_hold(self, acme):
        result, north, _south = acme
        person = member(result, email="a@acme.test")
        give_crm(result, person)

        assign_to_territory(
            actor=owner_of(result),
            organization=result.organization,
            territory=north,
            person_ids=[person.pk],
        )

        assert where(person) == {"dms": ["North"], "crm": ["North"]}

    def test_refused_while_they_hold_an_app_that_does_not_run_there_naming_it(self, acme):
        result, _north, south = acme
        person = member(result, email="ravi@acme.test")
        give_crm(result, person)

        with pytest.raises(HoldsAppNotRunHereError, match="holds CRM, which does not run at South"):
            assign_to_territory(
                actor=owner_of(result),
                organization=result.organization,
                territory=south,
                person_ids=[person.pk],
            )

        assert where(person) == {"dms": [], "crm": []}

    def test_somebody_at_the_organisation_is_already_placed(self, acme):
        result, north, _south = acme
        person = member(result, email="a@acme.test", places=[root(result)])

        with pytest.raises(AlreadyPlacedError, match="works at Acme Water"):
            assign_to_territory(
                actor=owner_of(result),
                organization=result.organization,
                territory=north,
                person_ids=[person.pk],
            )

    def test_removing_takes_every_app_and_their_ticks(self, acme):
        result, north, _south = acme
        delhi = box(result, "Delhi", north, apps=("dms", "crm"))
        person = member(result, email="a@acme.test", places=[north])
        give_crm(result, person)
        set_can_see(
            actor=owner_of(result),
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.CRM,
            territory_ids=[delhi.pk],
        )

        remove_from_territory(
            actor=owner_of(result),
            organization=result.organization,
            territory=north,
            person_id=person.pk,
            app=AppCode.DMS,
        )

        # R2 (the owner, 2026-12-18): the apps themselves go, not only their place.
        assert where(person) == {}
        assert not MembershipAppViewTerritory.objects.filter(
            app_access__membership=person
        ).exists()

    def test_delete_territory_carries_every_app_to_the_target(self, acme):
        result, north, _south = acme
        delhi = box(result, "Delhi", north, apps=("dms", "crm"))
        jaipur = box(result, "Jaipur", north, apps=("dms", "crm"))
        person = member(result, email="a@acme.test", places=[delhi])
        give_crm(result, person)

        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), people_scope(None):
                delete_territory(
                    actor=owner_of(result), territory=delhi, transfer_to_id=jaipur.pk
                )
        finally:
            current_tenant_db.reset(token)

        assert where(person) == {"dms": ["Jaipur"], "crm": ["Jaipur"]}


class TestTheAdminPanelSitsAtTheOrganisation:
    def test_assign_admin_places_somebody_placed_nowhere_there_in_every_app(self, acme):
        result, *_ = acme
        person = member(result, email="a@acme.test")
        give_crm(result, person)

        assign_admin_role(
            actor=owner_of(result),
            organization=result.organization,
            person_ids=[person.pk],
            role_code="admin.org_admin",
        )

        assert where(person) == {"dms": ["ORG"], "crm": ["ORG"], "admin": ["ORG"]}

    def test_somebody_holding_it_cannot_be_taken_from_the_organisation(self, acme):
        result, *_ = acme
        person = member(result, email="a@acme.test")
        assign_admin_role(
            actor=owner_of(result),
            organization=result.organization,
            person_ids=[person.pk],
            role_code="admin.org_admin",
        )

        with pytest.raises(AdminSitsAtTheRootError):
            remove_from_territory(
                actor=owner_of(result),
                organization=result.organization,
                territory=root(result),
                person_id=person.pk,
                app=AppCode.DMS,
            )

        assert where(person)["dms"] == ["ORG"]

    def test_placing_them_below_it_is_refused_naming_the_admin_panel(self, acme):
        result, north, _south = acme
        person = member(result, email="a@acme.test", places=[north])

        with pytest.raises(PlacedElsewhereError):
            grant_app_access(
                membership=person,
                app=AppCode.ADMIN,
                role=Role.objects.get(code="admin.org_admin"),
                territories=[root(result)],
            )


class TestAssignUsersSaysWhy:
    def test_candidates_carry_the_apps_this_territory_does_not_run(self, acme):
        result, _north, south = acme
        person = member(result, email="ravi@acme.test")
        give_crm(result, person)

        [row] = territory_candidates(result.organization, south)

        assert row.id == person.pk
        assert row.apps_not_run_here == ["CRM"]
        assert row.apps == ["DMS", "CRM"]

    def test_the_people_tab_names_every_app_they_hold(self, acme):
        result, north, _south = acme
        person = member(result, email="a@acme.test", places=[north])
        give_crm(result, person)

        [row] = territory_people(result.organization, north, AppCode.DMS)

        assert row.apps == ["DMS", "CRM"]

    def test_somebody_at_the_organisation_shows_it_as_where_they_work(self, acme):
        result, _north, south = acme
        member(result, email="a@acme.test", places=[root(result)])

        [row] = territory_candidates(result.organization, south)

        assert row.other_places == ["Acme Water"]

    def test_the_endpoint_refuses_with_its_own_code(self, acme):
        result, _north, south = acme
        person = member(result, email="ravi@acme.test")
        give_crm(result, person)
        client = APIClient()
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/territories/{south.pk}/people/",
            {"users": [str(person.pk)]},
            format="json",
        )

        assert response.status_code == 409
        assert response.json()["code"] == "holds_app_not_run_here"


class TestTheSwitchOver:
    """`organizations/0038`: rows written past the services, as old data was."""

    def _raw(self, person, app, role_code, places):
        grant = person.grants.create(app_id=app)
        grant.roles.create(role=Role.objects.get(code=role_code))
        for place in places:
            MembershipAppTerritory.objects.create(app_access=grant, territory=place)

    def _person(self, result, email):
        user = User.objects.create_user(email=email, password="x")
        return Membership.objects.create(user=user, organization=result.organization)

    def test_an_admin_whose_dms_sat_nowhere_sits_at_the_organisation(self, acme):
        result, *_ = acme
        person = self._person(result, "admin@acme.test")
        self._raw(person, "admin", "admin.org_admin", [root(result)])
        self._raw(person, "dms", "dms.manager", [])

        SWITCH_OVER.one_territory_per_person(django_apps, None)

        assert where(person) == {"admin": ["ORG"], "dms": ["ORG"]}

    def test_an_app_at_the_organisation_by_the_old_rule_follows_dms_nowhere(self, acme):
        result, *_ = acme
        person = self._person(result, "a@acme.test")
        self._raw(person, "dms", "dms.manager", [])
        self._raw(person, "crm", "crm.member", [root(result)])

        SWITCH_OVER.one_territory_per_person(django_apps, None)

        assert where(person) == {"dms": [], "crm": []}

    def test_and_follows_dms_to_its_territory_where_it_runs(self, acme):
        result, north, _south = acme
        person = self._person(result, "a@acme.test")
        self._raw(person, "dms", "dms.manager", [north])
        self._raw(person, "crm", "crm.member", [root(result)])

        SWITCH_OVER.one_territory_per_person(django_apps, None)

        assert where(person) == {"dms": ["North"], "crm": ["North"]}

    def test_two_real_places_are_refused_naming_them_and_nothing_changes(self, acme):
        result, north, south = acme
        person = self._person(result, "two@acme.test")
        self._raw(person, "dms", "dms.manager", [south])
        self._raw(person, "crm", "crm.member", [north])
        tidy = self._person(result, "tidy@acme.test")
        self._raw(tidy, "dms", "dms.manager", [])
        self._raw(tidy, "crm", "crm.member", [root(result)])

        with pytest.raises(RuntimeError, match=r"two@acme\.test"):
            SWITCH_OVER.one_territory_per_person(django_apps, None)

        assert where(person) == {"dms": ["South"], "crm": ["North"]}
        assert where(tidy) == {"dms": [], "crm": ["ORG"]}

    def test_an_app_that_does_not_run_where_they_work_is_refused(self, acme):
        result, _north, south = acme
        person = self._person(result, "ravi@acme.test")
        self._raw(person, "dms", "dms.manager", [south])
        self._raw(person, "crm", "crm.member", [root(result)])

        with pytest.raises(RuntimeError, match=r"ravi@acme\.test: holds crm"):
            SWITCH_OVER.one_territory_per_person(django_apps, None)


class TestTheUsersListSaysWhere:
    """TA2: each row carries the one territory and the apps that run there."""

    def test_a_placed_person_and_one_placed_nowhere(self, acme):
        result, north, _south = acme
        placed = member(result, email="placed@acme.test", places=[north])
        member(result, email="nowhere@acme.test")
        client = APIClient()
        client.force_authenticate(user=result.user)

        rows = {
            row["email"]: row
            for row in client.get(f"/api/v1/orgs/{result.organization.slug}/admin/users/").json()
        }

        assert rows["placed@acme.test"]["territory"] == {"id": str(north.pk), "name": "North"}
        assert rows["placed@acme.test"]["territory_apps"] == ["crm", "dms"]
        assert rows["nowhere@acme.test"]["territory"] is None
        assert rows["nowhere@acme.test"]["territory_apps"] == []
        assert rows["placed@acme.test"]["id"] == str(placed.pk)
