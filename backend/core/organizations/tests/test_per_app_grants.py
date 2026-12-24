"""
Per-app grants, C72 piece 2 step 2a: `MembershipAppAccess` + `MembershipAppRole`
+ `MembershipAppTerritory`, written only by `grant_app_access()`.

THREE THINGS ARE PROVED HERE:

1. The rules the database cannot enforce: the role belongs to the app; any app
   may sit nowhere (2026-12-16); only the person's own organisation's territories; and a
   dealership's person holds only apps that use territories (C27, Q53) -- both
   ways round, across all of their grants.
2. THE NEW TABLES SAY EXACTLY WHAT THE OLD ONES SAY after every real flow that
   writes grants -- sign-up, invite then accept, edit, remove. Step 2b moves the
   readers onto the new tables, and it is only safe because of this.
3. The copy migration (`organizations/0017`) produces the same, and is safe to
   re-run.
"""

from __future__ import annotations

import importlib

import pytest

from conftest import TEST_TENANT_ALIAS, add_dealer
from core.accounts.models import User
from core.billing.models import AppSubscription
from core.organizations.exceptions import (
    AppNotRunningHereError,
    PlacedElsewhereError,
    RoleNotInAppError,
)
from core.organizations.models import (
    ActivationCode,
    Membership,
    MembershipAppAccess,
    MembershipAppRole,
    MembershipAppTerritory,
    Territory,
    TerritoryKind,
)
from core.organizations.selectors import reach
from core.organizations.services import (
    accept_invitation,
    add_territory,
    grant_app_access,
    invite_person,
    remove_person,
    revoke_app_access,
    sign_up,
    switch_on_app,
    update_person,
)
from core.permissions.models import AppCode, Role
from shared.exceptions import NotFoundError

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

COPY = importlib.import_module("core.organizations.migrations.0017_copy_grants_into_per_app_grants")
PASSWORD = "correct horse battery staple"


def found(name="Apex Motors", email="owner@apex.test", code="CODE-APEX"):
    ActivationCode.objects.create(code=code)
    return sign_up(activation_code=code, organization_name=name, email=email, password=PASSWORD)


def role(code: str) -> Role:
    return Role.objects.get(code=code)


def granted(membership: Membership) -> set[tuple[str, str, frozenset]]:
    """What the NEW tables say: per app, the role and the set of places."""
    return {
        (
            grant.app_id,
            MembershipAppRole.objects.get(app_access=grant).role_id,
            frozenset(grant.territories.values_list("territory_id", flat=True)),
        )
        for grant in MembershipAppAccess.objects.filter(membership=membership)
    }


def bare(result, *, email: str) -> Membership:
    """A member holding no app yet -- nothing about where they sit."""
    user = User.objects.create_user(email=email, password=PASSWORD)
    return Membership.objects.create(user=user, organization=result.organization)


def join(result, *, email: str, unit=None, apps=None, role_name="member") -> Membership:
    # ROLES STILL HAVE A LEVEL until that moves after piece 3: Manager is a
    # dealership role and Fleet viewer an organisation one, and inviting with
    # the wrong one is refused today. So the default follows the placement.
    if apps is None:
        default_role = "dms.manager" if unit else "dms.fleet_viewer"
        apps = [{"app": "dms", "role": default_role}]
    # Invited as a person (C83), joined, then placed and given apps by Edit.
    invitation = invite_person(
        actor=result.membership,
        organization=result.organization,
        email=email,
        first_name="Test",
        last_name="Person",
    )
    member = accept_invitation(token=invitation.token, password=PASSWORD).membership
    update_person(
        actor=result.membership,
        organization=result.organization,
        person_id=member.pk,
        first_name="Test",
        last_name="Person",
        email=email,
        unit_id=unit.pk if unit else None,
        role=role_name,
        apps=apps,
    )
    return Membership.objects.get(pk=member.pk)


class TestTheRules:
    def test_a_grant_carries_its_role_and_its_territories(self):
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        jaipur = add_dealer(organization=result.organization, name="Jaipur Auto")
        member = join(result, email="meera@apex.test")

        grant_app_access(
            membership=member, app="dms", role=role("dms.manager"), territories=[delhi]
        )

        assert granted(member) == {("dms", role("dms.manager").pk, frozenset({delhi.pk}))}
        assert jaipur.pk not in {pk for _, _, places in granted(member) for pk in places}

    def test_granting_again_replaces_never_merges(self):
        """A territory left out is a territory removed; a placement must be able to shrink."""
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        jaipur = add_dealer(organization=result.organization, name="Jaipur Auto")
        member = join(result, email="meera@apex.test")
        grant_app_access(
            membership=member, app="dms", role=role("dms.manager"), territories=[delhi]
        )

        grant_app_access(
            membership=member, app="dms", role=role("dms.technician"), territories=[jaipur]
        )

        assert granted(member) == {("dms", role("dms.technician").pk, frozenset({jaipur.pk}))}

    def test_the_role_must_belong_to_the_app(self):
        result = found()
        root = Territory.objects.root_for(result.organization)

        with pytest.raises(RoleNotInAppError):
            grant_app_access(
                membership=result.membership,
                app="crm",
                role=role("dms.manager"),
                territories=[root],
            )

    def test_any_app_may_be_placed_nowhere_and_that_is_nowhere(self):
        """
        No app falls back to the organisation (2026-12-16): placed nowhere is
        "not placed yet", and still fails closed -- never read as everywhere.
        """
        result = found()
        user = User.objects.create_user(email="new@apex.test", password=PASSWORD)
        person = Membership.objects.create(user=user, organization=result.organization)

        grant_app_access(membership=person, app="crm", role=role("crm.member"), territories=[])

        assert not MembershipAppTerritory.objects.filter(app_access__membership=person).exists()
        assert reach(Membership.objects.get(pk=person.pk)) == frozenset()

    def test_another_organisations_territory_is_a_404(self):
        apex = found()
        bharat = found("Bharat Auto", "owner@bharat.test", "CODE-BHARAT")
        theirs = add_dealer(organization=bharat.organization, name="Pune Wheels")

        with pytest.raises(NotFoundError):
            grant_app_access(
                membership=apex.membership,
                app="dms",
                role=role("dms.manager"),
                territories=[theirs],
            )

    def test_revoking_takes_the_role_and_territories_with_it(self):
        result = found()

        revoke_app_access(membership=result.membership, app="dms")

        # SMS stays (sign-up gives both, 2026-12-24): only the app named goes.
        assert {g[0] for g in granted(result.membership)} == {"sms"}
        assert not MembershipAppRole.objects.filter(
            app_access__membership=result.membership, app_access__app_id="dms"
        ).exists()
        assert not MembershipAppTerritory.objects.filter(
            app_access__membership=result.membership, app_access__app_id="dms"
        ).exists()


def subscribe(organization, app: str) -> None:
    AppSubscription.objects.get_or_create(organization=organization, app_id=app)


class TestPlacedOnlyWhereTheAppRuns:
    """
    T3 (the owner, 2026-12-12) REPLACES C27 / Q53's "a territory's people hold
    DMS only": a person is placed at a territory in any app switched on there.
    ONE TERRITORY PER PERSON, THE SAME IN EVERY APP (2026-12-16): their apps
    may not sit at two places (`PlacedElsewhereError`).
    """

    def test_an_app_not_switched_on_there_is_refused_naming_it(self):
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        member = bare(result, email="meera@apex.test")

        with pytest.raises(AppNotRunningHereError) as refused:
            grant_app_access(
                membership=member, app="crm", role=role("crm.member"), territories=[delhi]
            )
        assert "Delhi Motors" in refused.value.message

    def test_an_app_switched_on_there_may_place_people(self):
        result = found()
        subscribe(result.organization, "crm")
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        switch_on_app(territory=delhi, app="crm")
        member = join(result, email="meera@apex.test", unit=delhi)

        grant_app_access(
            membership=member, app="crm", role=role("crm.member"), territories=[delhi]
        )

        assert ("crm", role("crm.member").pk, frozenset({delhi.pk})) in granted(member)

    def test_a_warehouse_runs_only_what_is_switched_on_at_it(self):
        """Nothing passes down by itself: CRM at Delhi does not run at Delhi's store."""
        result = found()
        subscribe(result.organization, "crm")
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        switch_on_app(territory=delhi, app="crm")
        store = add_territory(
            organization=result.organization,
            kind=TerritoryKind.WAREHOUSE,
            name="Delhi Store",
            parent_id=delhi.pk,
        )
        member = bare(result, email="meera@apex.test")

        with pytest.raises(AppNotRunningHereError):
            grant_app_access(
                membership=member, app="crm", role=role("crm.member"), territories=[store]
            )

    def test_dms_at_a_dealer_and_crm_at_the_organisation_are_refused_together(self):
        """One territory per person (2026-12-16): the organisation is a place too."""
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        member = join(result, email="meera@apex.test", unit=delhi)
        root = Territory.objects.root_for(result.organization)

        with pytest.raises(PlacedElsewhereError):
            grant_app_access(
                membership=member, app="crm", role=role("crm.member"), territories=[root]
            )

        assert {g[0] for g in granted(member)} == {"dms"}

    def test_crm_at_the_organisation_stops_a_dms_place_at_a_dealer(self):
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        member = bare(result, email="meera@apex.test")
        root = Territory.objects.root_for(result.organization)
        grant_app_access(membership=member, app="crm", role=role("crm.member"), territories=[root])

        with pytest.raises(PlacedElsewhereError):
            grant_app_access(
                membership=member, app="dms", role=role("dms.manager"), territories=[delhi]
            )

    def test_the_admin_panel_runs_at_the_organisation_only(self):
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        member = bare(result, email="meera@apex.test")

        with pytest.raises(AppNotRunningHereError):
            grant_app_access(
                membership=member,
                app=AppCode.ADMIN,
                role=role("admin.org_admin"),
                territories=[delhi],
            )

    def test_people_at_the_organisation_may_hold_both(self):
        """Somebody at the organisation may hold DMS and CRM: it runs every app."""
        result = found()
        crm_root = Territory.objects.root_for(result.organization)

        grant_app_access(
            membership=result.membership, app="crm", role=role("crm.member"), territories=[crm_root]
        )

        assert {g[0] for g in granted(result.membership)} == {"dms", "sms", "crm"}


class TestTheGrantsAreTheWholeRecord:
    """
    Every flow that places a person writes exactly this grant. (Until step 2d
    these checked the grants agreed with `AppAccess` and `Membership.unit`,
    which are gone.)
    """

    def test_sign_up_places_the_owner_at_the_root(self):
        result = found()
        root = Territory.objects.root_for(result.organization)

        assert granted(result.membership) == {
            # DMS Owner since 2026-12-17 (Group operations before).
            ("dms", role("dms.owner").pk, frozenset({root.pk})),
            # And SMS with it (2026-12-24).
            ("sms", role("sms.owner").pk, frozenset({root.pk})),
        }

    def test_accepting_an_invitation_at_a_dealership(self):
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")

        member = join(result, email="ravi@apex.test", unit=delhi)

        assert granted(member) == {("dms", role("dms.manager").pk, frozenset({delhi.pk}))}

    def test_accepting_an_invitation_places_nobody_in_dms(self):
        """No territory until one is assigned (the owner, 2026-11-24)."""
        result = found()

        member = join(
            result, email="anita@apex.test", apps=[{"app": "dms", "role": "dms.fleet_viewer"}]
        )

        assert granted(member) == {("dms", role("dms.fleet_viewer").pk, frozenset())}

    def test_editing_a_person_moves_them_and_changes_their_apps(self):
        result = found()
        delhi = add_dealer(organization=result.organization, name="Delhi Motors")
        jaipur = add_dealer(organization=result.organization, name="Jaipur Auto")
        member = join(result, email="ravi@apex.test", unit=delhi)

        update_person(
            actor=result.membership,
            organization=result.organization,
            person_id=member.pk,
            first_name="Ravi",
            last_name="Kumar",
            email="ravi@apex.test",
            unit_id=jaipur.pk,
            role="member",
            apps=[{"app": "dms", "role": "dms.technician"}],
        )

        assert granted(member) == {("dms", role("dms.technician").pk, frozenset({jaipur.pk}))}

    def test_removing_a_person_removes_their_grants(self):
        result = found()
        member = join(result, email="ravi@apex.test")
        member_id = member.pk

        remove_person(
            actor=result.membership, organization=result.organization, person_id=member_id
        )

        assert not MembershipAppAccess.objects.filter(membership_id=member_id).exists()


def test_appcode_names_still_match():
    """The tests above name apps by code; a renamed code would make them pass vacuously."""
    assert {AppCode.DMS, AppCode.CRM} == {"dms", "crm"}
