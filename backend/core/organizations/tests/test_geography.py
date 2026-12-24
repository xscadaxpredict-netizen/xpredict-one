"""
THE GEOGRAPHY TREE (the owner, 2026-12-22): a free map per organisation, to
which every territory is assigned -- a label; nothing is filtered by it.

- Each territory belongs to ONE location; assigning it elsewhere MOVES it.
- A territory with no location gets no apps and no people (Assign app, Assign
  users and an app's own Add User at it are refused); the organisation's own
  box is never held up.
- A location is deleted only with no locations under it and no territories at it.
- Admin panel -> Security & Controls -> Geography, `admin.geography.*`,
  organisation-only.

These tests ask for `territories_unlocated`: the suite's hook otherwise gives
every territory a location (conftest). Each refusal is asserted by its code.
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, an_app, joined
from core.billing.models import AppSubscription
from core.organizations.exceptions import (
    LocationHasChildrenError,
    LocationHasTerritoriesError,
    LocationIsTheTopError,
    LocationMoveIntoItselfError,
    LocationNameTakenError,
    TerritoryHasNoLocationError,
)
from core.organizations.models import (
    ActivationCode,
    Location,
    Membership,
    Territory,
    TerritoryKind,
)
from core.organizations.services import (
    add_location,
    add_territory,
    assign_territories_to_location,
    assign_to_territory,
    delete_location,
    edit_location,
    grant_app_access,
    invite_to_app,
    sign_up,
    switch_on_app,
)
from core.permissions.models import AppCode, Permission, Role, RolePermission
from shared.exceptions import NotFoundError

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("territories_unlocated"),
]

GSTIN = "27AAPFU0939F1ZV"


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def found(name="Acme Water", email="owner@acme.test", code="CODE-ACME"):
    ActivationCode.objects.create(code=code)
    result = sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
    )
    AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
    return result


def dealer(result, name="Delhi Motors"):
    return add_territory(
        organization=result.organization, kind=TerritoryKind.DEALER, name=name, gstin=GSTIN
    )


def place(result, name, parent=None):
    return add_location(
        organization=result.organization, name=name, parent_id=parent.pk if parent else None
    )


def owner_of(result):
    return Membership.objects.get(user=result.user)


def url(result, rest=""):
    return f"/api/v1/orgs/{result.organization.slug}/admin/geography/{rest}"


def fresh(obj):
    return type(obj).objects.get(pk=obj.pk)


class TestTheMap:
    def test_the_top_is_there_from_the_start_and_shows_the_organisation(self):
        result = found()

        top = Location.objects.root_for(result.organization)

        assert (top.is_root, top.depth, top.display_name) == (True, 1, "All locations")

    def test_a_free_tree_any_names_any_depth(self):
        result = found()
        india = place(result, "India")
        karnataka = place(result, "Karnataka", india)
        bangalore = place(result, "Bangalore", karnataka)

        assert fresh(bangalore).depth == 4
        assert fresh(bangalore).path.startswith(fresh(india).path)

    def test_one_name_per_organisation_whatever_the_case(self):
        result = found()
        place(result, "Delhi")

        with pytest.raises(LocationNameTakenError):
            place(result, "delhi")

    def test_two_organisations_may_share_a_name(self):
        place(found(), "Delhi")
        theirs = found("Other Co", "boss@other.test", "CODE-OTHER")

        assert place(theirs, "Delhi").name == "Delhi"

    def test_a_parent_on_another_organisation_s_map_is_not_found(self):
        result = found()
        theirs = place(found("Other Co", "boss@other.test", "CODE-OTHER"), "Theirs")

        with pytest.raises(NotFoundError):
            place(result, "Mine", theirs)

    def test_edit_renames_and_moves_it_with_what_is_under_it(self):
        result = found()
        north = place(result, "North")
        south = place(result, "South")
        delhi = place(result, "Delhi", north)
        karol_bagh = place(result, "Karol Bagh", delhi)

        edit_location(location=fresh(delhi), name="New Delhi", parent_id=south.pk)

        assert fresh(delhi).name == "New Delhi"
        assert fresh(karol_bagh).path.startswith(fresh(south).path)

    def test_never_under_itself(self):
        result = found()
        north = place(result, "North")
        delhi = place(result, "Delhi", north)

        with pytest.raises(LocationMoveIntoItselfError):
            edit_location(location=fresh(north), parent_id=delhi.pk)
        with pytest.raises(LocationMoveIntoItselfError):
            edit_location(location=fresh(north), parent_id=north.pk)

    def test_the_top_is_not_edited_or_deleted(self):
        top = Location.objects.root_for(found().organization)

        with pytest.raises(LocationIsTheTopError):
            edit_location(location=top, name="World")
        with pytest.raises(LocationIsTheTopError):
            delete_location(location=top)


class TestDeleting:
    def test_refused_while_locations_sit_under_it(self):
        result = found()
        north = place(result, "North")
        place(result, "Delhi", north)

        with pytest.raises(LocationHasChildrenError):
            delete_location(location=fresh(north))

    def test_refused_while_territories_are_assigned_naming_how_many(self):
        result = found()
        delhi = place(result, "Delhi")
        assign_territories_to_location(
            organization=result.organization,
            location=delhi,
            territory_ids=[dealer(result).pk, dealer(result, "Noida Motors").pk],
        )

        with pytest.raises(LocationHasTerritoriesError, match="2 territories are assigned"):
            delete_location(location=fresh(delhi))

    def test_an_empty_location_goes(self):
        result = found()
        goa = place(result, "Goa")

        delete_location(location=fresh(goa))

        assert not Location.objects.filter(pk=goa.pk).exists()


class TestAssigningTerritories:
    def test_assigning_puts_each_territory_at_the_location(self):
        result = found()
        delhi = place(result, "Delhi")
        one, two = dealer(result), dealer(result, "Noida Motors")

        assign_territories_to_location(
            organization=result.organization, location=delhi, territory_ids=[one.pk, two.pk]
        )

        assert fresh(one).location_id == fresh(two).location_id == delhi.pk

    def test_one_location_per_territory_assigning_elsewhere_moves_it(self):
        result = found()
        delhi, goa = place(result, "Delhi"), place(result, "Goa")
        one = dealer(result)
        assign_territories_to_location(
            organization=result.organization, location=delhi, territory_ids=[one.pk]
        )

        assign_territories_to_location(
            organization=result.organization, location=goa, territory_ids=[one.pk]
        )

        assert fresh(one).location_id == goa.pk
        assert not Territory.objects.filter(location=delhi).exists()

    def test_a_branch_may_be_somewhere_else_from_its_dealer(self):
        result = found()
        bangalore, delhi = place(result, "Bangalore"), place(result, "Delhi")
        head = dealer(result, "Dealer-1")
        branch = add_territory(
            organization=result.organization,
            kind=TerritoryKind.BRANCH,
            name="Branch-1",
            parent_id=head.pk,
        )
        org = result.organization

        assign_territories_to_location(
            organization=org, location=bangalore, territory_ids=[head.pk]
        )
        assign_territories_to_location(organization=org, location=delhi, territory_ids=[branch.pk])

        assert (fresh(head).location_id, fresh(branch).location_id) == (bangalore.pk, delhi.pk)

    def test_the_organisation_s_own_box_gets_one_too(self):
        result = found()
        hq = place(result, "Head Office City")
        root = Territory.objects.root_for(result.organization)

        assign_territories_to_location(
            organization=result.organization, location=hq, territory_ids=[root.pk]
        )

        assert fresh(root).location_id == hq.pk

    def test_never_to_the_top_of_the_map(self):
        result = found()

        with pytest.raises(LocationIsTheTopError):
            assign_territories_to_location(
                organization=result.organization,
                location=Location.objects.root_for(result.organization),
                territory_ids=[dealer(result).pk],
            )

    def test_another_organisation_s_territory_is_not_found_and_nothing_moves(self):
        result = found()
        theirs = found("Other Co", "boss@other.test", "CODE-OTHER")
        delhi = place(result, "Delhi")
        mine, their_box = dealer(result), dealer(theirs, "Their Motors")

        with pytest.raises(NotFoundError):
            assign_territories_to_location(
                organization=result.organization,
                location=delhi,
                territory_ids=[mine.pk, their_box.pk],
            )

        assert fresh(mine).location_id is None
        assert fresh(their_box).location_id is None


class TestNoLocationNoAppsNoPeople:
    def test_an_app_is_not_switched_on_until_it_has_one(self):
        result = found()
        north = dealer(result)

        with pytest.raises(TerritoryHasNoLocationError, match="Delhi Motors has no location yet"):
            switch_on_app(territory=north, app="crm")

        assign_territories_to_location(
            organization=result.organization,
            location=place(result, "Delhi"),
            territory_ids=[north.pk],
        )
        switch_on_app(territory=fresh(north), app="crm")

    def test_nobody_is_placed_until_it_has_one(self):
        result = found()
        north = dealer(result)
        asha = joined(result.organization, "asha@acme.test")

        with pytest.raises(TerritoryHasNoLocationError):
            assign_to_territory(
                actor=owner_of(result),
                organization=result.organization,
                territory=north,
                person_ids=[asha.pk],
                apps=[an_app(result.organization)],
            )

        assert not asha.grants.exists()

    def test_nobody_is_invited_to_it_until_it_has_one(self):
        result = found()
        north = dealer(result)

        with pytest.raises(TerritoryHasNoLocationError):
            invite_to_app(
                actor=owner_of(result),
                organization=result.organization,
                app=AppCode.DMS,
                email="kiran@acme.test",
                first_name="Kiran",
                last_name="R",
                role="dms.admin",
                position=an_app(result.organization)["position"],
                territory=north.pk,
            )

    def test_a_new_territory_starts_running_nothing(self):
        result = found()

        with pytest.raises(TerritoryHasNoLocationError):
            add_territory(
                organization=result.organization,
                kind=TerritoryKind.DEALER,
                name="Delhi Motors",
                gstin=GSTIN,
                apps=["dms"],
            )

        assert not Territory.objects.filter(name="Delhi Motors").exists()

    def test_the_organisation_s_own_box_is_never_held_up(self):
        result = found()
        asha = joined(result.organization, "asha@acme.test")

        assign_to_territory(
            actor=owner_of(result),
            organization=result.organization,
            territory=Territory.objects.root_for(result.organization),
            person_ids=[asha.pk],
            apps=[an_app(result.organization)],
        )

        assert asha.grants.filter(app_id=AppCode.DMS).exists()

    def test_people_already_there_keep_what_they_have(self):
        """The grant writer itself is not held up -- only the doors that add."""
        result = found()
        north = dealer(result)
        asha = joined(result.organization, "asha@acme.test")

        grant_app_access(
            membership=asha,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.admin"),
            territories=[north],
        )

        assert asha.grants.filter(app_id=AppCode.DMS).exists()


class TestTheEndpoints:
    def test_the_map_with_its_counts(self, client):
        result = found()
        delhi = place(result, "Delhi")
        assign_territories_to_location(
            organization=result.organization, location=delhi, territory_ids=[dealer(result).pk]
        )
        client.force_authenticate(user=result.user)

        rows = client.get(url(result)).json()

        assert [(r["name"], r["is_root"], r["territory_count"]) for r in rows] == [
            ("All locations", True, 0),
            ("Delhi", False, 1),
        ]
        assert rows[1]["parent_id"] == rows[0]["id"]

    def test_new_edit_delete(self, client):
        result = found()
        client.force_authenticate(user=result.user)

        made = client.post(url(result), {"name": "Goa", "parent_id": None}, format="json")
        edited = client.put(
            url(result, f"{made.json()['id']}/"), {"name": "North Goa"}, format="json"
        )
        gone = client.delete(url(result, f"{made.json()['id']}/"))

        assert made.status_code == 201, made.content
        assert edited.json()["name"] == "North Goa"
        assert gone.status_code == 204

    def test_assign_territories_and_the_territories_tab(self, client):
        result = found()
        delhi = place(result, "Delhi")
        head = dealer(result, "Dealer-1")
        client.force_authenticate(user=result.user)

        assigned = client.post(
            url(result, f"{delhi.pk}/territories/"),
            {"territories": [str(head.pk)]},
            format="json",
        )

        assert assigned.status_code == 200, assigned.content
        assert [(r["name"], r["kind"], r["parent_name"]) for r in assigned.json()] == [
            ("Dealer-1", "dealer", "Acme Water")
        ]
        tree = client.get(f"/api/v1/orgs/{result.organization.slug}/admin/territories/").json()
        row = next(r for r in tree if r["name"] == "Dealer-1")
        assert row["location"] == {"id": str(delhi.pk), "name": "Delhi"}

    def test_a_refusal_is_a_named_409(self, client):
        result = found()
        north = dealer(result)
        client.force_authenticate(user=result.user)

        response = client.post(
            f"/api/v1/orgs/{result.organization.slug}/admin/territories/{north.pk}/apps/",
            {"app": "crm"},
            format="json",
        )

        assert response.status_code == 409
        assert response.json()["code"] == "territory_has_no_location"

    def test_another_organisation_s_location_is_not_found(self, client):
        result = found()
        theirs = place(found("Other Co", "boss@other.test", "CODE-OTHER"), "Theirs")
        client.force_authenticate(user=result.user)

        assert (
            client.put(url(result, f"{theirs.pk}/"), {"name": "Mine"}, format="json").status_code
            == 404
        )
        assert client.get(url(result, f"{theirs.pk}/territories/")).status_code == 404

    def test_each_act_needs_its_own_permission(self, client):
        result = found()
        role = Role.objects.create(
            code="admin.map_reader",
            name="Map reader",
            app_id=AppCode.ADMIN,
            level="org",
            summary=".",
            organization_id=result.organization.pk,
        )
        RolePermission.objects.create(
            role=role, permission=Permission.objects.get(code="admin.geography.view")
        )
        reader = joined(result.organization, "reader@acme.test")
        grant_app_access(
            membership=reader,
            app=AppCode.ADMIN,
            role=role,
            territories=[Territory.objects.root_for(result.organization)],
        )
        delhi = place(result, "Delhi")
        client.force_authenticate(user=reader.user)

        assert client.get(url(result)).status_code == 200
        assert client.post(url(result), {"name": "Goa"}, format="json").status_code == 403
        assert (
            client.put(url(result, f"{delhi.pk}/"), {"name": "X"}, format="json").status_code == 403
        )
        assert client.delete(url(result, f"{delhi.pk}/")).status_code == 403
        assert (
            client.post(
                url(result, f"{delhi.pk}/territories/"),
                {"territories": [str(dealer(result).pk)]},
                format="json",
            ).status_code
            == 403
        )

    def test_the_permissions_are_organisation_only_and_organisation_admin_holds_them(self):
        codes = [
            f"admin.geography.{a}"
            for a in ("view", "create", "update", "delete", "assign_territories")
        ]
        rows = Permission.objects.filter(code__in=codes)

        assert rows.count() == 5
        assert all(p.organisation_only for p in rows)
        held = set(
            Role.objects.get(code="admin.org_admin").permissions.values_list("code", flat=True)
        )
        assert set(codes) <= held
