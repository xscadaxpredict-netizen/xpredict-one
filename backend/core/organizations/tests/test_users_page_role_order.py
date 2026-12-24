"""
THE USERS PAGE FOLLOWS THE ADMIN PANEL'S ROLE ORDER (the owner, 2026-12-23):
"a user can delete, edit, deactivate a user under his role, and also in the
application tab edit, disable, unassign".

Highest first: Organization Admin, Lead, Middle, Junior (`test_admin_role_order`).
Somebody with no Admin panel role is under everybody who has one. Nobody acts on
themselves, but for their own name. The owner may act on anybody.

REMOVE FROM TERRITORY TOO (the owner, 2026-12-23, Q156): it takes everything
somebody holds, their Admin panel role included.
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position, add_dealer
from core.organizations.models import (
    GrantStatus,
    Invitation,
    Membership,
    MembershipAppAccess,
    MembershipStatus,
)
from core.organizations.selectors import ORGANISATION_ADMIN_ROLE
from core.organizations.services import grant_app_access, invite_person, switch_on_app
from core.organizations.tests.test_admin_role_order import Acme
from core.permissions.models import AppCode, Role

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

POWERS = [
    "admin.user.view",
    "admin.user.update",
    "admin.user.deactivate",
    "admin.user.delete",
    "admin.user.edit_app",
    "admin.user.disable_app",
    "admin.user.unassign_app",
]

NOT_BELOW = (403, "role_not_below_yours")
BEYOND = (403, "role_beyond_own_access")
OWN = (409, "own_app_access")


class Team(Acme):
    """Everybody also holds DMS, so the Applications tab has a tile to press."""

    def person(self, name, role=None) -> Membership:
        membership = super().person(name, role)
        self.give_dms(membership)
        return membership

    def give_dms(self, membership: Membership) -> None:
        grant_app_access(
            membership=membership,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.admin"),
            territories=[self.root],
        )

    def row(self, viewer: Membership, person: Membership) -> dict:
        rows = self.signed_in_as(viewer).get(self.url("users/")).json()
        return next(r for r in rows if r["id"] == str(person.pk))

    def act(self, actor: Membership, person, act: str):
        """One of the six, as the screen sends it."""
        client = self.signed_in_as(actor)
        one = self.url(f"users/{person.pk}/")
        if act == "edit":
            email = person.email if isinstance(person, Invitation) else person.user.email
            body = {"first_name": "New", "last_name": "Name", "email": email}
            return client.put(one, body, format="json")
        if act == "delete":
            return client.delete(one)
        if act in ("deactivate", "activate"):
            return client.post(f"{one}{act}/")
        if act == "edit_app":
            body = {"role": "dms.admin", "position": self.position}
            return client.put(f"{one}apps/dms/", body, format="json")
        if act in ("disable", "enable"):
            return client.post(f"{one}apps/dms/{act}/")
        assert act == "unassign"
        return client.delete(f"{one}apps/dms/")


SIX = ["edit", "deactivate", "delete", "edit_app", "disable", "unassign"]


def refusal(response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


@pytest.fixture
def team(db):
    team = Team(APIClient())
    team.position = a_dms_position(team.org)
    return team


@pytest.fixture
def ranks(team):
    lead, middle, junior = (team.role(n, POWERS) for n in ("Lead", "Middle", "Junior"))
    return {"lead": lead, "middle": middle, "junior": junior}


@pytest.fixture
def middle(team, ranks) -> Membership:
    return team.person("middle", ranks["middle"])


def everything(person: Membership):
    """All that the six could change, to prove a refusal changed nothing."""
    fresh = Membership.objects.filter(pk=person.pk).select_related("user").first()
    if fresh is None:
        return None
    grant = MembershipAppAccess.objects.filter(membership=fresh, app_id=AppCode.DMS).first()
    return (fresh.user.first_name, fresh.status, grant and grant.status)


@pytest.mark.parametrize("act", SIX)
class TestOnlyPeopleUnderYou:
    def test_somebody_below_you(self, team, ranks, middle, act):
        junior = team.person("junior", ranks["junior"])

        assert team.act(middle, junior, act).status_code in (200, 204)

    def test_somebody_with_no_admin_role(self, team, middle, act):
        plain = team.person("plain")

        assert team.act(middle, plain, act).status_code in (200, 204)

    @pytest.mark.parametrize("theirs", ["lead", "middle", "org admin"])
    def test_never_an_equal_or_higher_one(self, team, ranks, middle, act, theirs):
        role = ranks.get(theirs) or Role.objects.get(code=ORGANISATION_ADMIN_ROLE)
        above = team.person("above", role)
        before = everything(above)

        assert refusal(team.act(middle, above, act)) == NOT_BELOW
        assert everything(above) == before

    def test_never_a_low_role_holding_more_than_you(self, team, ranks, middle, act):
        strong = team.person("strong", team.role("Strong", [*POWERS, "admin.admin.view"]))
        before = everything(strong)

        assert refusal(team.act(middle, strong, act)) == BEYOND
        assert everything(strong) == before

    def test_the_owner_acts_on_anybody(self, team, act):
        admin = team.person("admin", Role.objects.get(code=ORGANISATION_ADMIN_ROLE))
        owner = Membership.objects.get(organization=team.org, is_owner=True)

        assert team.act(owner, admin, act).status_code in (200, 204)

    def test_a_switched_off_admin_role_still_counts(self, team, ranks, middle, act):
        lead = team.person("lead", ranks["lead"])
        lead.grants.filter(app_id=AppCode.ADMIN).update(status=GrantStatus.DISABLED)

        assert refusal(team.act(middle, lead, act)) == NOT_BELOW


class TestUndoing:
    """Reactivate and Enable are the same act the other way."""

    def test_reactivate_and_enable_ask_it_too(self, team, ranks, middle):
        lead = team.person("lead", ranks["lead"])
        lead.grants.filter(app_id=AppCode.DMS).update(status=GrantStatus.DISABLED)
        Membership.objects.filter(pk=lead.pk).update(status=MembershipStatus.DISABLED)

        assert refusal(team.act(middle, lead, "activate")) == NOT_BELOW
        assert refusal(team.act(middle, lead, "enable")) == NOT_BELOW


class TestYourself:
    @pytest.mark.parametrize("act", [a for a in SIX if a != "edit"])
    def test_never_yourself(self, team, middle, act):
        before = everything(middle)

        assert refusal(team.act(middle, middle, act)) == OWN
        assert everything(middle) == before

    def test_but_your_own_name_is_yours(self, team, middle):
        assert team.act(middle, middle, "edit").status_code == 200


class TestTheOwner:
    def test_nobody_edits_the_owners_name(self, team, middle):
        owner = Membership.objects.get(organization=team.org, is_owner=True)

        assert refusal(team.act(middle, owner, "edit")) == NOT_BELOW

    @pytest.mark.parametrize("act", ["deactivate", "delete"])
    def test_the_owner_is_still_protected_by_name(self, team, middle, act):
        owner = Membership.objects.get(organization=team.org, is_owner=True)

        assert team.act(middle, owner, act).status_code == 409


class TestPending:
    def test_a_pending_person_is_under_everybody(self, team, middle):
        owner = Membership.objects.get(organization=team.org, is_owner=True)
        pending = invite_person(
            actor=owner,
            organization=team.org,
            first_name="Siva",
            last_name="",
            email="siva@acme.test",
        )

        assert team.act(middle, pending, "edit").status_code == 200
        assert team.act(middle, pending, "delete").status_code == 204


class TestTheListSaysWhy:
    def test_each_row(self, team, ranks, middle):
        people = {
            "junior": team.person("junior", ranks["junior"]),
            "plain": team.person("plain"),
            "lead": team.person("lead", ranks["lead"]),
            "strong": team.person("strong", team.role("Strong", [*POWERS, "admin.admin.view"])),
            "me": middle,
            "owner": Membership.objects.get(organization=team.org, is_owner=True),
        }

        assert {name: team.row(middle, p)["why_not"] for name, p in people.items()} == {
            "junior": None,
            "plain": None,
            "lead": "not_below",
            "strong": "more_than_you",
            "me": "self",
            "owner": "not_below",
        }

    def test_the_owner_sees_no_reason_anywhere(self, team, middle):
        owner = Membership.objects.get(organization=team.org, is_owner=True)

        assert team.row(owner, middle)["why_not"] is None
        assert team.row(owner, owner)["why_not"] is None

    def test_another_admin_at_a_territory_admins_own_territory(self, team, ranks):
        ours = add_dealer(organization=team.org, name="Delhi Motors")
        lead = super(Team, team).person("lead")
        junior = super(Team, team).person("junior")
        switch_on_app(territory=ours, app=AppCode.ADMIN)
        for who, role in ((lead, ranks["lead"]), (junior, ranks["junior"])):
            grant_app_access(
                membership=who, app=AppCode.ADMIN, role=role, territories=[ours]
            )

        assert team.row(lead, junior)["why_not"] == "peer"
        assert refusal(team.act(lead, junior, "deactivate")) == (403, "peer_admin")


REMOVER = [*POWERS, "admin.territory.view", "admin.territory.assign_people"]


class TestRemoveFromTerritory:
    @pytest.fixture
    def ranks(self, team):
        return {
            name: team.role(name.title(), REMOVER) for name in ("lead", "middle", "junior")
        }

    def people(self, team) -> str:
        return team.url(f"territories/{team.root.pk}/people/")

    def remove(self, team, actor, person):
        return team.signed_in_as(actor).delete(f"{self.people(team)}{person.pk}/?app=dms")

    def test_somebody_below_you_loses_everything(self, team, ranks, middle):
        junior = team.person("junior", ranks["junior"])

        assert self.remove(team, middle, junior).status_code == 204
        assert not junior.grants.exists()

    def test_somebody_with_no_admin_role(self, team, middle):
        assert self.remove(team, middle, team.person("plain")).status_code == 204

    @pytest.mark.parametrize("theirs", ["lead", "middle"])
    def test_never_an_equal_or_higher_one(self, team, ranks, middle, theirs):
        above = team.person("above", ranks[theirs])

        assert refusal(self.remove(team, middle, above)) == NOT_BELOW
        assert above.grants.count() == 2

    def test_never_a_low_role_holding_more_than_you(self, team, middle):
        strong = team.person("strong", team.role("Strong", [*REMOVER, "admin.admin.view"]))

        assert refusal(self.remove(team, middle, strong)) == BEYOND
        assert strong.grants.count() == 2

    def test_never_yourself(self, team, middle):
        assert refusal(self.remove(team, middle, middle)) == OWN
        assert middle.grants.count() == 2

    def test_the_owner_removes_anybody_it_may_leave(self, team, ranks):
        owner = Membership.objects.get(organization=team.org, is_owner=True)

        assert self.remove(team, owner, team.person("lead", ranks["lead"])).status_code == 204

    def test_somebody_not_at_the_territory_is_still_not_found(self, team, ranks, middle):
        """Scope before the order: a refusal must not say who is above you elsewhere."""
        lead = team.person("lead", ranks["lead"])
        dealer = add_dealer(organization=team.org, name="Delhi Motors")
        url = team.url(f"territories/{dealer.pk}/people/{lead.pk}/?app=dms")

        assert team.signed_in_as(middle).delete(url).status_code == 404

    def test_the_people_tab_says_why(self, team, ranks, middle):
        team.person("junior", ranks["junior"])
        team.person("lead", ranks["lead"])
        rows = team.signed_in_as(middle).get(f"{self.people(team)}?app=dms").json()

        assert {r["email"].split("@")[0]: r["why_not"] for r in rows} == {
            "junior": None,
            "middle": "self",
            "lead": "not_below",
        }
