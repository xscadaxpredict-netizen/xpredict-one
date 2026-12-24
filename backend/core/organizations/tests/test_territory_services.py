"""
Arranging the territory tree (C72 piece 1): the placement rule, the services
that create, rename and move territories, and the guards that stop a warehouse
being mistaken for a dealership before C72 piece 2 can place people at one.

THE TENANCY TEST TO READ FIRST is `test_a_parent_in_another_organization_is_a_404`.
Paths are unique across the WHOLE table and every organisation's root is a
treebeard root, so a service that looked a parent up by id alone would graft one
customer's dealership into another customer's tree. Scope fails with 404.

THE ORGANISATION IS THE ROOT (the owner, 2026-11-06): "no parent" means
"directly under the organisation", and the root itself is never moved, renamed
or created by these services.
"""

from __future__ import annotations

import pytest

from conftest import TEST_TENANT_ALIAS, add_dealer
from core.api import home_for
from core.organizations.exceptions import (
    TerritoryIsTheOrganisationError,
    TerritoryMoveIntoItselfError,
    TerritoryNameTakenError,
    TerritoryPlacementError,
)
from core.organizations.models import ActivationCode, Territory, TerritoryKind
from core.organizations.selectors import _summary
from core.organizations.services import (
    accept_invitation,
    add_territory,
    assert_placement_allowed,
    invite_person,
    move_territory,
    sign_up,
    update_person,
    update_territory,
)
from core.permissions.models import AppCode
from shared.exceptions import InvalidInputError, NotFoundError

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]


class DealershipRecord:
    """
    Stands in for a DMS record type such as an enquiry: `core` may not import
    `products` (import-linter's layers), and `home_for()` reads only these two.
    """

    home_kinds = (
        TerritoryKind.ORGANISATION,
        TerritoryKind.DEALER,
        TerritoryKind.BRANCH,
    )
    home_follows = None

ORG, DEALER, BRANCH, WAREHOUSE = (
    TerritoryKind.ORGANISATION,
    TerritoryKind.DEALER,
    TerritoryKind.BRANCH,
    TerritoryKind.WAREHOUSE,
)
# No kind any more (the owner, 2026-12-22: the map is the geography tree's).
REGION = "region"


def found(name="Apex Motors", email="owner@apex.test", code="CODE-APEX"):
    ActivationCode.objects.create(code=code)
    return sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
    )


def fresh(territory: Territory) -> Territory:
    return Territory.objects.get(pk=territory.pk)


class TestThePlacementRule:
    """
    C72's tree, as a table. ORG is "directly under the organisation". No
    region since 2026-12-22; every other rule as it was.
    """

    @pytest.mark.parametrize(
        ("kind", "parent_kind"),
        [
            (DEALER, ORG),
            (BRANCH, DEALER),
            (WAREHOUSE, ORG),
            (WAREHOUSE, DEALER),
            (WAREHOUSE, BRANCH),
        ],
    )
    def test_allowed(self, kind, parent_kind):
        assert_placement_allowed(kind, Territory(kind=parent_kind))

    @pytest.mark.parametrize(
        ("kind", "parent_kind"),
        [
            (DEALER, DEALER),  # no sub-dealers until Q57 says so
            (DEALER, BRANCH),
            (DEALER, WAREHOUSE),
            (BRANCH, ORG),
            (BRANCH, BRANCH),
            (BRANCH, WAREHOUSE),
            (WAREHOUSE, WAREHOUSE),
            # Nothing is ever placed AS an organisation: there is one, and
            # sign-up made it.
            (ORG, ORG),
            (ORG, DEALER),
        ],
    )
    def test_refused(self, kind, parent_kind):
        with pytest.raises(TerritoryPlacementError):
            assert_placement_allowed(kind, Territory(kind=parent_kind))

    @pytest.mark.parametrize("parent_kind", [ORG, DEALER, BRANCH])
    def test_a_region_is_no_kind_at_all(self, parent_kind):
        """Bad input (422), not a placement (409) -- and never a KeyError."""
        with pytest.raises(InvalidInputError):
            assert_placement_allowed(REGION, Territory(kind=parent_kind))

    def test_new_territory_refuses_a_region_and_saves_nothing(self):
        org = found().organization

        with pytest.raises(InvalidInputError):
            add_territory(organization=org, kind=REGION, name="North")

        assert not Territory.objects.filter(name="North").exists()


class TestTheRoot:
    def test_sign_up_gives_the_organisation_its_root(self):
        org = found().organization

        roots = Territory.objects.filter(organization=org, is_root=True)

        assert [(r.kind, r.depth, r.display_name) for r in roots] == [(ORG, 1, "Apex Motors")]

    def test_the_root_cannot_be_moved(self):
        result = found()
        root = Territory.objects.root_for(result.organization)
        north = add_dealer(organization=result.organization, name="North")

        with pytest.raises(TerritoryIsTheOrganisationError):
            move_territory(territory=root, parent_id=north.pk)

    def test_the_root_cannot_be_renamed_here(self):
        """It shows the organisation's name; renaming the organisation renames it."""
        root = Territory.objects.root_for(found().organization)

        with pytest.raises(TerritoryIsTheOrganisationError):
            update_territory(territory=root, name="Something else")

        assert fresh(root).name == ""

    def test_no_parent_means_directly_under_the_organisation(self):
        org = found().organization

        north = add_territory(organization=org, kind=WAREHOUSE, name="North")

        assert fresh(north).depth == 2
        assert fresh(north).path.startswith(Territory.objects.root_for(org).path)


class TestCreating:
    def test_a_dealer_a_branch_in_it_and_a_warehouse_in_that(self):
        org = found().organization

        delhi = add_dealer(organization=org, name="Delhi Motors")
        branch = add_territory(
            organization=org, kind=BRANCH, name="Karol Bagh", parent_id=delhi.pk
        )
        store = add_territory(
            organization=org, kind=WAREHOUSE, name="Karol Bagh Store", parent_id=branch.pk
        )

        assert fresh(branch).path.startswith(fresh(delhi).path)
        assert fresh(store).depth == 4
        assert Territory.objects.find_problems() == ([], [], [], [], [])

    def test_a_branch_directly_under_the_organisation_is_refused(self):
        org = found().organization

        with pytest.raises(TerritoryPlacementError):
            add_territory(organization=org, kind=BRANCH, name="Karol Bagh")

        assert not Territory.objects.filter(name="Karol Bagh").exists()

    def test_a_dealer_inside_a_dealer_is_refused(self):
        org = found().organization
        delhi = add_dealer(organization=org, name="Delhi Motors")

        with pytest.raises(TerritoryPlacementError):
            add_dealer(organization=org, name="Sub Dealer", parent_id=delhi.pk)

    def test_a_parent_in_another_organization_is_a_404(self):
        apex = found().organization
        bharat = found("Bharat Auto", "owner@bharat.test", "CODE-BHARAT").organization
        theirs = add_dealer(organization=bharat, name="West")

        with pytest.raises(NotFoundError):
            add_territory(organization=apex, kind=BRANCH, name="Pune Wheels", parent_id=theirs.pk)

        assert not Territory.objects.filter(name="Pune Wheels").exists()

    def test_one_name_per_organization_across_every_kind(self):
        """A warehouse and a dealership both called "Chennai" read identically in every picker."""
        org = found().organization
        add_dealer(organization=org, name="Chennai")

        with pytest.raises(TerritoryNameTakenError):
            add_territory(organization=org, kind=WAREHOUSE, name="Chennai")


class TestRenamingAndMoving:
    def test_rename(self):
        org = found().organization
        north = add_territory(organization=org, kind=WAREHOUSE, name="North")

        update_territory(territory=north, name="North India")

        assert fresh(north).name == "North India"

    def test_rename_cannot_take_another_territorys_name(self):
        org = found().organization
        add_dealer(organization=org, name="Delhi Motors")
        north = add_territory(organization=org, kind=WAREHOUSE, name="North")

        with pytest.raises(TerritoryNameTakenError):
            update_territory(territory=north, name="Delhi Motors")

    def test_a_warehouse_moves_into_a_dealer(self):
        org = found().organization
        delhi = add_dealer(organization=org, name="Delhi Motors")
        store = add_territory(organization=org, kind=WAREHOUSE, name="Central Store")

        moved = move_territory(territory=fresh(store), parent_id=delhi.pk)

        assert moved.pk == store.pk  # the id every membership and record points at
        assert moved.depth == 3
        assert moved.path.startswith(fresh(delhi).path)
        assert Territory.objects.find_problems() == ([], [], [], [], [])

    def test_and_back_out_to_directly_under_the_organisation(self):
        org = found().organization
        delhi = add_dealer(organization=org, name="Delhi Motors")
        store = add_territory(
            organization=org, kind=WAREHOUSE, name="Central Store", parent_id=delhi.pk
        )

        moved = move_territory(territory=fresh(store), parent_id=None)

        assert moved.depth == 2
        assert moved.path.startswith(Territory.objects.root_for(org).path)
        assert fresh(delhi).numchild == 0
        assert Territory.objects.find_problems() == ([], [], [], [], [])

    def test_a_territory_cannot_move_inside_itself(self):
        """
        Without regions no kind may sit under its own kind, so the placement
        rule refuses this first; `TerritoryMoveIntoItselfError` stays behind it
        for the day kinds nest again (sub-dealers, Q57).
        """
        org = found().organization
        north = add_dealer(organization=org, name="North")
        punjab = add_territory(organization=org, kind=BRANCH, name="Punjab", parent_id=north.pk)

        with pytest.raises((TerritoryPlacementError, TerritoryMoveIntoItselfError)):
            move_territory(territory=fresh(north), parent_id=punjab.pk)
        with pytest.raises((TerritoryPlacementError, TerritoryMoveIntoItselfError)):
            move_territory(territory=fresh(north), parent_id=north.pk)
        assert fresh(north).depth == 2

    def test_a_move_must_still_obey_the_placement_rule(self):
        org = found().organization
        delhi = add_dealer(organization=org, name="Delhi Motors")
        jaipur = add_dealer(organization=org, name="Jaipur Auto")

        with pytest.raises(TerritoryPlacementError):
            move_territory(territory=fresh(jaipur), parent_id=delhi.pk)

    def test_a_move_into_another_organizations_tree_is_a_404(self):
        apex = found().organization
        bharat = found("Bharat Auto", "owner@bharat.test", "CODE-BHARAT").organization
        store = add_territory(organization=apex, kind=WAREHOUSE, name="Central Store")
        theirs = add_dealer(organization=bharat, name="West")

        with pytest.raises(NotFoundError):
            move_territory(territory=fresh(store), parent_id=theirs.pk)

        assert fresh(store).depth == 2


class TestAnotherKindIsNeverTakenForADealership:
    """
    Everything that says "dealership" means kind = dealer. Each of these was a
    plain `filter(organization=...)` once; regions were the case that showed
    it, and warehouses show it now.
    """

    def test_the_launcher_counts_dealerships_not_warehouses(self):
        result = found()
        add_territory(organization=result.organization, kind=WAREHOUSE, name="North Store")
        add_dealer(organization=result.organization, name="Delhi Motors")

        assert _summary(AppCode.DMS, result.membership) == "1 dealership"

    def test_a_person_cannot_be_placed_at_a_warehouse(self):
        result = found()
        north = add_territory(organization=result.organization, kind=WAREHOUSE, name="North")

        invitation = invite_person(
            actor=result.membership,
            organization=result.organization,
            email="ravi@apex.test",
            first_name="Ravi",
            last_name="Kumar",
        )
        member = accept_invitation(token=invitation.token, password="correct horse battery staple")

        with pytest.raises(NotFoundError):
            update_person(
                actor=result.membership,
                organization=result.organization,
                person_id=member.membership.pk,
                first_name="Ravi",
                last_name="Kumar",
                email="ravi@apex.test",
                unit_id=north.pk,
                role="member",
                apps=[{"app": "dms", "role": "dms.manager"}],
            )

    def test_a_dms_request_may_file_at_a_dealer_or_the_root_but_never_a_warehouse(self):
        """
        The root is the "head-office pool", so `X-Unit-Id` naming it or a
        dealer is honoured (the regional pool went with regions, 2026-12-22).
        A warehouse is never a DMS record's home (it is for stock): the header
        is ignored and the request falls back as if it named nothing -- to the
        owner's own place, the root (the head office).
        """
        result = found()
        north = add_dealer(organization=result.organization, name="North Motors")
        store = add_territory(
            organization=result.organization, kind=WAREHOUSE, name="Store", parent_id=north.pk
        )
        root = Territory.objects.root_for(result.organization)

        def filed_at(place):
            return home_for(
                DealershipRecord,
                membership=result.membership,
                organization=result.organization,
                requested=str(place.pk),
                app=AppCode.DMS,
            )

        assert filed_at(north) == north.pk
        assert filed_at(root) == root.pk
        assert filed_at(store) == root.pk
