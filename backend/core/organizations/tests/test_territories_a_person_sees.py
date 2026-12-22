"""
THE TERRITORIES A PERSON CAN SEE (T4, the manager's review, the owner
2026-12-12/14).

- What somebody sees in an app = THEIR PLACES + THE TERRITORIES TICKED FOR
  THEM, exactly: a tick gives that territory only, never what is under it, and
  a territory added later is seen by nobody but the owner until it is ticked.
  Somebody placed at the organisation is no exception.
- Per app, on the grant; only territories where that app runs may be ticked;
  their own places are seen by rule and never stored as ticks.
- `organizations/0036` ticked everything below each place at switch-over.

ONE TERRITORY PER PERSON, NO MOVING (the owner, 2026-12-15): a tick is only
ever UNDER their own territory -- never beside it, never above it -- and any
change of place (removed, assigned, carried by Delete territory) drops every
tick.

Every test here runs with `exact_sight`: the rest of the suite still lets a
place cover what is below it (conftest), as production did before T4.
"""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_dms_position, an_app, joined
from core.accounts.models import User
from core.api import home_for
from core.billing.models import AppSubscription
from core.organizations.exceptions import (
    AlreadyPlacedError,
    AppNotRunningHereError,
    NotUnderTheirTerritoryError,
    OneTerritoryOnlyError,
)
from core.organizations.models import (
    ActivationCode,
    Membership,
    MembershipAppViewTerritory,
    Territory,
    TerritoryApp,
    TerritoryKind,
)
from core.organizations.selectors import (
    dms_people_seeing_territory,
    resolve_allowed_territories,
)
from core.organizations.services import (
    add_territory,
    assign_to_territory,
    create_admin_role,
    delete_territory,
    grant_app_access,
    move_territory,
    remove_from_territory,
    set_can_see,
    sign_up,
    switch_off_app,
    switch_on_app,
)
from core.permissions.models import AppCode, Role
from products.dms.sales.models import Enquiry
from shared.base_models import people_scope, territory_scope
from shared.exceptions import NotFoundError

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("exact_sight"),
]

BACKFILL = importlib.import_module("core.organizations.migrations.0036_territories_a_person_sees")
CLEAN_UP = importlib.import_module(
    "core.organizations.migrations.0037_ticks_only_under_their_territory"
)
GSTIN = "27AAPFU0939F1ZV"


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def found(name="Acme Water", email="owner@acme.test", code="CODE-ACME", own_database=True):
    ActivationCode.objects.create(code=code)
    result = sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
    )
    if own_database:
        result.organization.db_name = TEST_TENANT_ALIAS
        result.organization.save(update_fields=["db_name"])
    return result


def root(result):
    return Territory.objects.root_for(result.organization)


def box(result, name, parent=None, kind=TerritoryKind.REGION):
    # Runs DMS (the suite's own hook, conftest), as every territory did before T3.
    return add_territory(
        organization=result.organization,
        kind=kind,
        name=name,
        parent_id=parent.pk if parent else None,
        gstin=GSTIN if kind == TerritoryKind.DEALER else "",
    )


def member(result, *, email, places, role_code="dms.manager", app=AppCode.DMS):
    user = User.objects.create_user(email=email, password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership, app=app, role=Role.objects.get(code=role_code), territories=places
    )
    return membership


def sees(person, app=AppCode.DMS):
    fresh = Membership.objects.get(pk=person.pk)
    seen = resolve_allowed_territories(fresh, app)
    if seen is None:
        return None
    return {t.name if not t.is_root else "ORG" for t in Territory.objects.filter(pk__in=seen)}


def ticks(person, app=AppCode.DMS):
    return {
        view.territory.name
        for view in MembershipAppViewTerritory.objects.filter(
            app_access__membership=person, app_access__app_id=app
        ).select_related("territory")
    }


@pytest.fixture
def tree():
    """Acme: North (Delhi, Jaipur) and South (Chennai)."""
    result = found()
    north = box(result, "North")
    delhi = box(result, "Delhi", north, TerritoryKind.DEALER)
    jaipur = box(result, "Jaipur", north, TerritoryKind.DEALER)
    south = box(result, "South")
    chennai = box(result, "Chennai", south, TerritoryKind.DEALER)
    return result, north, delhi, jaipur, south, chennai


class TestWhatAPersonSees:
    def test_a_place_no_longer_covers_what_is_below_it(self, tree):
        result, north, *_ = tree
        person = member(result, email="a@acme.test", places=[north])

        assert sees(person) == {"North"}

    def test_a_tick_gives_that_territory_only(self, tree):
        result, north, delhi, _jaipur, *_ = tree
        person = member(result, email="a@acme.test", places=[north])

        set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.DMS,
            territory_ids=[delhi.pk],
        )

        assert sees(person) == {"North", "Delhi"}

    def test_somebody_at_the_organisation_sees_exactly_too(self, tree):
        result, *_ = tree
        person = member(
            result, email="fv@acme.test", places=[root(result)], role_code="dms.fleet_viewer"
        )

        assert sees(person) == {"ORG"}

    def test_the_owner_sees_everything(self, tree):
        result, *_ = tree
        assert sees(Membership.objects.get(user=result.user)) is None

    def test_a_territory_added_later_is_seen_by_nobody_until_ticked(self, tree):
        result, north, *_ = tree
        person = member(result, email="a@acme.test", places=[north])

        box(result, "Agra", north, TerritoryKind.DEALER)

        assert "Agra" not in sees(person)

    def test_removing_them_drops_every_tick(self, tree):
        result, north, delhi, *_ = tree
        owner = Membership.objects.get(user=result.user)
        person = member(result, email="a@acme.test", places=[north])
        set_can_see(
            actor=owner,
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.DMS,
            territory_ids=[delhi.pk],
        )

        remove_from_territory(
            actor=owner,
            organization=result.organization,
            territory=north,
            person_id=person.pk,
            app=AppCode.DMS,
        )

        assert ticks(person) == set()
        assert sees(person) == set()

    def test_a_role_change_keeps_their_ticks(self, tree):
        # Only a change of PLACE drops them: rewriting the same place does not.
        result, north, delhi, *_ = tree
        person = member(result, email="a@acme.test", places=[north])
        set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.DMS,
            territory_ids=[delhi.pk],
        )

        grant_app_access(
            membership=person,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.sales_representative"),
            territories=[north],
        )

        assert ticks(person) == {"Delhi"}

    def test_another_app_s_ticks_open_nothing_here(self, tree):
        result, north, delhi, *_ = tree
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
        TerritoryApp.objects.get_or_create(territory=north, app_id="crm")
        TerritoryApp.objects.get_or_create(territory=delhi, app_id="crm")
        person = member(result, email="a@acme.test", places=[north])
        member_crm = grant_app_access(
            membership=person, app="crm", role=Role.objects.get(code="crm.member"),
            territories=[north],
        )
        MembershipAppViewTerritory.objects.create(app_access=member_crm, territory=delhi)

        assert sees(person) == {"North"}


class TestSetCanSee:
    def _set(self, result, person, territories, app=AppCode.DMS):
        return set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=person.pk,
            app=app,
            territory_ids=[t.pk for t in territories],
        )

    def test_sets_exactly_these_and_never_stores_their_places(self, tree):
        result, north, delhi, jaipur, *_ = tree
        person = member(result, email="a@acme.test", places=[north])

        self._set(result, person, [delhi, jaipur, north])
        assert ticks(person) == {"Delhi", "Jaipur"}  # North is their place: seen, not stored

        self._set(result, person, [jaipur])

        assert ticks(person) == {"Jaipur"}

    def test_only_where_the_app_runs_naming_it(self, tree):
        result, north, delhi, *_ = tree
        TerritoryApp.objects.filter(territory=delhi, app_id="dms").delete()
        person = member(result, email="a@acme.test", places=[north])

        with pytest.raises(AppNotRunningHereError) as refused:
            self._set(result, person, [delhi])

        assert "Delhi" in refused.value.message
        assert ticks(person) == set()

    def test_another_organisation_s_territory_is_not_found(self, tree):
        result, north, *_ = tree
        theirs = found(
            name="Other Co", email="boss@other.test", code="CODE-OTHER", own_database=False
        )
        their_box = box(theirs, "Theirs")
        person = member(result, email="a@acme.test", places=[north])

        with pytest.raises(NotFoundError):
            self._set(result, person, [their_box])

    def test_the_admin_panel_is_ticked_too_whether_it_runs_there_or_not(self, tree):
        """
        TB1 (2026-12-16): the Admin panel's ticks say whose people a territory
        admin manages -- not records -- so it need not run at what is ticked.
        """
        result, north, delhi, *_ = tree
        switch_on_app(territory=north, app=AppCode.ADMIN)
        admin = member(result, email="admin@acme.test", places=[north])
        role = create_admin_role(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            name="Territory admin",
            description="",
            permissions=["admin.user.view"],
        )
        grant_app_access(membership=admin, app=AppCode.ADMIN, role=role, territories=[north])

        self._set(result, admin, [delhi], app=AppCode.ADMIN)

        assert ticks(admin, AppCode.ADMIN) == {"Delhi"}

    def test_assign_users_ticks_under_the_new_territory(self, tree):
        result, _north, _delhi, _jaipur, south, chennai = tree
        person = joined(result.organization, "a@acme.test")

        assign_to_territory(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            territory=south,
            person_ids=[person.pk],
            apps=[an_app(result.organization, can_see=[chennai])],
        )

        assert ticks(person) == {"Chennai"}
        assert sees(person) == {"South", "Chennai"}


class TestOnlyUnderTheirOwnTerritory:
    """The owner, 2026-12-15: never beside their territory, never above it."""

    def _set(self, result, person, territories):
        return set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.DMS,
            territory_ids=[t.pk for t in territories],
        )

    def test_a_territory_beside_theirs_is_refused_naming_it(self, tree):
        result, north, _delhi, _jaipur, _south, chennai = tree
        person = member(result, email="a@acme.test", places=[north])

        with pytest.raises(NotUnderTheirTerritoryError) as refused:
            self._set(result, person, [chennai])

        assert "Chennai is not under North" in refused.value.message
        assert ticks(person) == set()

    def test_a_territory_above_theirs_is_refused(self, tree):
        result, north, delhi, *_ = tree
        person = member(result, email="a@acme.test", places=[delhi])

        with pytest.raises(NotUnderTheirTerritoryError):
            self._set(result, person, [north])

        with pytest.raises(NotUnderTheirTerritoryError):
            self._set(result, person, [root(result)])

    def test_a_territory_under_theirs_at_any_depth_is_allowed(self, tree):
        result, north, delhi, *_ = tree
        branch = box(result, "Delhi East", delhi, TerritoryKind.BRANCH)
        person = member(result, email="a@acme.test", places=[north])

        self._set(result, person, [branch])

        assert ticks(person) == {"Delhi East"}

    def test_somebody_placed_nowhere_has_nothing_to_tick(self, tree):
        result, _north, delhi, *_ = tree
        person = member(result, email="a@acme.test", places=[])

        with pytest.raises(NotUnderTheirTerritoryError) as refused:
            self._set(result, person, [delhi])

        assert "Place them at a territory first" in refused.value.message

    def test_somebody_at_the_organisation_may_tick_anything(self, tree):
        result, north, delhi, _jaipur, south, chennai = tree
        person = member(
            result, email="fv@acme.test", places=[root(result)], role_code="dms.fleet_viewer"
        )

        self._set(result, person, [north, delhi, south, chennai])

        assert ticks(person) == {"North", "Delhi", "South", "Chennai"}

    def test_assign_users_refuses_a_tick_beside_the_new_territory(self, tree):
        result, north, _delhi, _jaipur, south, _c = tree
        person = joined(result.organization, "a@acme.test")

        with pytest.raises(NotUnderTheirTerritoryError):
            assign_to_territory(
                actor=Membership.objects.get(user=result.user),
                organization=result.organization,
                territory=south,
                person_ids=[person.pk],
                apps=[an_app(result.organization, can_see=[north])],
            )

        # All or nothing: not placed, and DMS not given either.
        assert not person.grants.exists()


class TestATickFollowsTheRuleNotTheBox:
    """A box moved out from under somebody's territory is no longer seen by them."""

    def test_moving_a_ticked_box_out_of_their_branch_drops_the_tick(self, tree):
        result, north, delhi, _jaipur, south, _chennai = tree
        person = member(result, email="a@acme.test", places=[north])
        TestOnlyUnderTheirOwnTerritory()._set(result, person, [delhi])

        move_territory(territory=delhi, parent_id=south.pk)

        assert ticks(person) == set()
        assert sees(person) == {"North"}

    def test_a_move_inside_their_branch_keeps_it(self, tree):
        result, north, delhi, *_ = tree
        north_west = box(result, "North West", north)
        person = member(result, email="a@acme.test", places=[north])
        TestOnlyUnderTheirOwnTerritory()._set(result, person, [delhi])

        move_territory(territory=delhi, parent_id=north_west.pk)  # still under North

        assert ticks(person) == {"Delhi"}

    def test_somebody_at_the_organisation_keeps_it_wherever_it_goes(self, tree):
        result, _north, delhi, _jaipur, south, _chennai = tree
        person = member(
            result, email="fv@acme.test", places=[root(result)], role_code="dms.fleet_viewer"
        )
        TestOnlyUnderTheirOwnTerritory()._set(result, person, [delhi])

        move_territory(territory=delhi, parent_id=south.pk)

        assert ticks(person) == {"Delhi"}


class TestTheCleanUp:
    """`organizations/0037`: every tick not under its holder's own territory goes."""

    def test_drops_ticks_beside_above_or_with_no_place_and_keeps_the_rest(self, tree):
        result, north, delhi, _jaipur, south, chennai = tree
        at_north = member(result, email="n@acme.test", places=[north])
        at_delhi = member(result, email="d@acme.test", places=[delhi])
        nowhere = member(result, email="x@acme.test", places=[])

        def tick(person, territory):
            MembershipAppViewTerritory.objects.create(
                app_access=person.grants.get(app_id=AppCode.DMS), territory=territory
            )

        tick(at_north, delhi)  # under: kept
        tick(at_north, chennai)  # beside: dropped
        tick(at_delhi, north)  # above: dropped
        tick(nowhere, south)  # placed nowhere: dropped

        CLEAN_UP.drop_ticks_outside_their_territory(django_apps, None)

        assert ticks(at_north) == {"Delhi"}
        assert ticks(at_delhi) == set()
        assert ticks(nowhere) == set()


class TestOneTerritoryPerPerson:
    """The owner, 2026-12-15: one territory at most in each app, and no Move."""

    def test_two_places_are_refused(self, tree):
        result, north, _delhi, _jaipur, south, _c = tree

        with pytest.raises(OneTerritoryOnlyError):
            member(result, email="a@acme.test", places=[north, south])

    def test_assign_users_refuses_somebody_placed_elsewhere_naming_where(self, tree):
        result, north, _delhi, _jaipur, south, _c = tree
        person = member(result, email="a@acme.test", places=[north])

        with pytest.raises(AlreadyPlacedError) as refused:
            assign_to_territory(
                actor=Membership.objects.get(user=result.user),
                organization=result.organization,
                territory=south,
                person_ids=[person.pk],
                # Seated with what they hold: they hold DMS at North.
            )

        assert "works at North. Remove them there first." in refused.value.message
        assert sees(person) == {"North"}

    def test_removed_given_dms_again_then_assigned_is_how_somebody_goes_elsewhere(self, tree):
        result, north, _delhi, _jaipur, south, _c = tree
        owner = Membership.objects.get(user=result.user)
        person = member(result, email="a@acme.test", places=[north])

        remove_from_territory(
            actor=owner,
            organization=result.organization,
            territory=north,
            person_id=person.pk,
            app=AppCode.DMS,
        )
        # R2: removing took DMS too (the owner, 2026-12-18) -- and placing
        # gives it afresh (2026-12-22).
        assert not person.grants.exists()
        assign_to_territory(
            actor=owner,
            organization=result.organization,
            territory=south,
            person_ids=[person.pk],
            apps=[an_app(result.organization)],
        )

        assert sees(person) == {"South"}

    def test_deleting_their_territory_gives_them_the_target_and_drops_their_ticks(self, tree):
        result, north, delhi, _jaipur, _south, chennai = tree
        person = member(result, email="a@acme.test", places=[delhi])
        # A tick from before these rules: Delete must not leave it behind.
        MembershipAppViewTerritory.objects.create(
            app_access=person.grants.get(app_id=AppCode.DMS), territory=chennai
        )

        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), people_scope(None):
                delete_territory(
                    actor=Membership.objects.get(user=result.user),
                    territory=Territory.objects.get(pk=delhi.pk),
                    transfer_to_id=north.pk,
                )
        finally:
            current_tenant_db.reset(token)

        assert sees(person) == {"North"}
        assert ticks(person) == set()


class TestTicksFollowTheTree:
    def test_removing_the_app_at_a_territory_takes_its_ticks(self, tree):
        result, north, _delhi, jaipur, *_ = tree
        person = member(result, email="a@acme.test", places=[north])
        set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.DMS,
            territory_ids=[jaipur.pk],
        )

        # Removing an app counts its records in the organisation's own database.
        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), people_scope(None):
                switch_off_app(territory=jaipur, app=AppCode.DMS)
        finally:
            current_tenant_db.reset(token)

        assert ticks(person) == set()

    def test_deleting_a_territory_takes_the_ticks_at_it(self, tree):
        result, north, _delhi, jaipur, *_ = tree
        person = member(result, email="a@acme.test", places=[north])
        set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.DMS,
            territory_ids=[jaipur.pk],
        )

        Territory.objects.filter(pk=jaipur.pk).delete()

        assert ticks(person) == set()


class TestWhoSeesWhatIsFiled:
    def test_the_owner_picker_offers_exactly_who_sees_the_territory(self, tree):
        result, north, delhi, *_ = tree
        placed_above = member(result, email="above@acme.test", places=[north])
        ticked = member(result, email="ticked@acme.test", places=[north])
        set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=ticked.pk,
            app=AppCode.DMS,
            territory_ids=[delhi.pk],
        )

        people = {
            p.user_id
            for p in dms_people_seeing_territory(
                organization=result.organization, territory_id=delhi.pk
            )
        }

        assert ticked.user_id in people
        assert placed_above.user_id not in people

    def test_a_record_is_filed_at_a_ticked_territory_on_request_never_an_unticked_one(
        self, tree
    ):
        result, north, delhi, jaipur, *_ = tree
        person = member(result, email="a@acme.test", places=[north])
        set_can_see(
            actor=Membership.objects.get(user=result.user),
            organization=result.organization,
            person_id=person.pk,
            app=AppCode.DMS,
            territory_ids=[delhi.pk],
        )
        fresh = Membership.objects.get(pk=person.pk)

        def filed(requested):
            return home_for(
                Enquiry,
                membership=fresh,
                organization=result.organization,
                requested=str(requested.pk),
                app=AppCode.DMS,
            )

        assert filed(delhi) == delhi.pk
        assert filed(jaipur) == north.pk


class TestTheBackfill:
    def test_ticks_everything_below_each_place_where_the_app_runs(self, tree):
        result, north, _delhi, jaipur, _south, _chennai = tree
        TerritoryApp.objects.filter(territory=jaipur, app_id="dms").delete()
        person = member(result, email="a@acme.test", places=[north])
        org_wide = member(
            result, email="fv@acme.test", places=[root(result)], role_code="dms.fleet_viewer"
        )
        MembershipAppViewTerritory.objects.all().delete()

        BACKFILL.tick_everything_below_each_place(django_apps, None)

        assert ticks(person) == {"Delhi"}  # not North (a place), not Jaipur (no DMS there)
        assert ticks(org_wide) == {"North", "Delhi", "South", "Chennai"}


# --- The endpoints --------------------------------------------------------------------


def can_see_url(result, person, app=AppCode.DMS):
    return f"/api/v1/orgs/{result.organization.slug}/admin/users/{person.pk}/apps/{app}/can-see/"


class TestTheEndpoints:
    def test_an_organisation_admin_sets_what_somebody_sees(self, client, tree):
        result, north, delhi, *_ = tree
        admin = member(
            result,
            email="admin@acme.test",
            places=[root(result)],
            role_code="admin.org_admin",
            app=AppCode.ADMIN,
        )
        person = member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=admin.user)

        response = client.put(
            can_see_url(result, person), {"territories": [str(delhi.pk)]}, format="json"
        )

        assert response.status_code == 200, response.content
        assert [row["name"] for row in response.json()["can_see"]] == ["Delhi"]
        assert ticks(person) == {"Delhi"}

    def test_somebody_without_assign_people_may_not(self, client, tree):
        result, north, delhi, *_ = tree
        looker = member(result, email="l@acme.test", places=[north])
        person = member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=looker.user)

        response = client.put(
            can_see_url(result, person), {"territories": [str(delhi.pk)]}, format="json"
        )

        assert response.status_code == 403
        assert ticks(person) == set()

    def test_the_people_tab_and_dms_users_say_what_somebody_sees(self, client, tree):
        result, north, delhi, *_ = tree
        person = member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=result.user)
        client.put(can_see_url(result, person), {"territories": [str(delhi.pk)]}, format="json")
        slug = result.organization.slug

        people = client.get(
            f"/api/v1/orgs/{slug}/admin/territories/{north.pk}/people/?app=dms"
        ).json()
        users = client.get(f"/api/v1/orgs/{slug}/dms/settings/users/").json()

        assert [p["can_see"] for p in people if p["email"] == "a@acme.test"] == [
            [{"id": str(delhi.pk), "name": "Delhi"}]
        ]
        assert [u["can_see"] for u in users if u["email"] == "a@acme.test"] == [
            [{"id": str(delhi.pk), "name": "Delhi"}]
        ]

    def test_dms_users_edit_sets_it(self, client, tree):
        result, north, _delhi, jaipur, *_ = tree
        person = member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=result.user)

        response = client.put(
            f"/api/v1/orgs/{result.organization.slug}/dms/settings/users/{person.pk}/",
            {
                "first_name": "A",
                "last_name": "B",
                "email": "a@acme.test",
                "role": "dms.manager",
                "position": a_dms_position(result.organization),
                "can_see": [str(jaipur.pk)],
            },
            format="json",
        )

        assert response.status_code == 200, response.content
        assert ticks(person) == {"Jaipur"}

    def test_assign_users_takes_what_they_will_see(self, client, tree):
        result, _north, _delhi, _j, south, chennai = tree
        person = joined(result.organization, "a@acme.test")
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/territories/{south.pk}/people/",
            {
                "users": [str(person.pk)],
                "apps": [an_app(result.organization, can_see=[chennai])],
            },
            format="json",
        )

        assert response.status_code == 200, response.content
        assert sees(person) == {"South", "Chennai"}

    def test_a_tick_beside_their_territory_is_a_409(self, client, tree):
        result, north, _delhi, _jaipur, _south, chennai = tree
        person = member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=result.user)

        response = client.put(
            can_see_url(result, person), {"territories": [str(chennai.pk)]}, format="json"
        )

        assert response.status_code == 409
        assert response.json()["code"] == "not_under_their_territory"
        assert ticks(person) == set()

    def test_there_is_no_move_endpoint(self, client, tree):
        result, north, _delhi, _jaipur, south, _c = tree
        person = member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/territories/{north.pk}"
            f"/people/{person.pk}/move/",
            {"app": "dms", "to": str(south.pk)},
            format="json",
        )

        assert response.status_code in (404, 405)
        assert sees(person) == {"North"}

    def test_dms_users_edit_no_longer_takes_a_territory(self, client, tree):
        result, north, _delhi, _jaipur, south, _c = tree
        person = member(result, email="a@acme.test", places=[north])
        client.force_authenticate(user=result.user)

        response = client.put(
            f"/api/v1/orgs/{result.organization.slug}/dms/settings/users/{person.pk}/",
            {
                "first_name": "A",
                "last_name": "B",
                "email": "a@acme.test",
                "role": "dms.manager",
                "position": a_dms_position(result.organization),
                "territories": [str(south.pk)],
            },
            format="json",
        )

        assert response.status_code == 422
        assert sees(person) == {"North"}
