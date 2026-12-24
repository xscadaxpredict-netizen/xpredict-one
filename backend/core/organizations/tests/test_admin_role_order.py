"""
ADMIN PANEL ROLES ARE ORDERED, highest first, and somebody gives only roles
BELOW their own -- never an equal one (the owner, 2026-12-23).

The order used here, highest first: Organization Admin, Lead, Middle, Junior.
Lead, Middle and Junior are the organisation's own.

- giving (Assign Admin, Manage Roles): below your own, AND holding nothing you
  do not;
- changing or unassigning an admin: only one whose role is below yours;
- editing, deleting and moving a role: only below yours, never past your own;
- a new role starts last; the owner is above every role.
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, joined
from core.organizations.models import ActivationCode, Membership, Territory
from core.organizations.selectors import (
    GRANTS_PREFETCH,
    ORGANISATION_ADMIN_ROLE,
    admin_role_of,
    is_below_own_role,
)
from core.organizations.services import grant_app_access, sign_up
from core.permissions.models import AppCode, Role

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

FULL = [
    "admin.admin.view",
    "admin.admin.assign_admin",
    "admin.admin.unassign_admin",
    "admin.user.view",
    "admin.role.view",
    "admin.role.create",
    "admin.role.update",
    "admin.role.delete",
]


class Acme:
    def __init__(self, client, name="Acme Water", email="owner@acme.test", code="C-ACME"):
        ActivationCode.objects.create(code=code)
        result = sign_up(
            activation_code=code,
            organization_name=name,
            email=email,
            password="correct horse battery staple",
        )
        self.client, self.org, self.owner = client, result.organization, result.user
        self.root = Territory.objects.root_for(self.org)

    def role(self, name, permissions=FULL) -> Role:
        """Made the way New Role makes one, so the order is New Role's."""
        self.client.force_authenticate(user=self.owner)
        made = self.client.post(
            self.url("panel-roles/"),
            {"name": name, "description": "", "permissions": permissions},
            format="json",
        )
        assert made.status_code == 201, made.json()
        return Role.objects.get(code=made.json()["code"])

    def url(self, path) -> str:
        return f"/api/v1/orgs/{self.org.slug}/admin/{path}"

    def person(self, name, role: Role | None = None) -> Membership:
        joined(self.org, f"{name}@acme.test")
        membership = Membership.objects.get(
            organization=self.org, user__email=f"{name}@acme.test"
        )
        if role is not None:
            grant_app_access(
                membership=membership, app=AppCode.ADMIN, role=role, territories=[self.root]
            )
        return membership

    def signed_in_as(self, membership: Membership):
        self.client.force_authenticate(user=membership.user)
        return self.client

    def names(self) -> list[str]:
        self.client.force_authenticate(user=self.owner)
        return [r["name"] for r in self.client.get(self.url("panel-roles/")).json()][2:]

    def move(self, role: Role, direction: str):
        return self.client.post(
            self.url(f"panel-roles/{role.code}/move/"), {"direction": direction}, format="json"
        )


def held_by(membership: Membership) -> str | None:
    fresh = Membership.objects.prefetch_related(*GRANTS_PREFETCH).get(pk=membership.pk)
    role = admin_role_of(fresh)
    return role.name if role else None


@pytest.fixture
def acme():
    return Acme(APIClient())


@pytest.fixture
def three(acme):
    return acme.role("Lead"), acme.role("Middle"), acme.role("Junior")


@pytest.fixture
def org_admin_role():
    return Role.objects.get(code=ORGANISATION_ADMIN_ROLE)


class TestTheOrder:
    def test_a_new_role_starts_last(self, acme, three):
        assert acme.names() == ["Lead", "Middle", "Junior"]

    def test_a_new_role_starts_last_after_a_move_too(self, acme, three):
        lead, _middle, _junior = three
        acme.move(lead, "down")
        acme.role("Newest")

        assert acme.names() == ["Middle", "Lead", "Junior", "Newest"]

    def test_each_row_says_its_place_and_what_the_owner_may_do(self, acme, three):
        acme.client.force_authenticate(user=acme.owner)
        rows = acme.client.get(acme.url("panel-roles/")).json()

        assert [
            (r["name"], r["order"], r["below_yours"], r["can_move_up"], r["can_move_down"])
            for r in rows
        ] == [
            ("Organization Owner", None, False, False, False),
            ("Organization Admin", 1, True, False, False),
            ("Lead", 2, True, False, True),
            ("Middle", 3, True, True, True),
            ("Junior", 4, True, True, False),
        ]

    def test_each_row_says_what_a_role_holder_may_do(self, acme, three):
        """Middle is Lead's to give and change, but may not pass Lead."""
        lead = acme.person("lead", three[0])
        rows = acme.signed_in_as(lead).get(acme.url("panel-roles/")).json()

        assert [
            (r["name"], r["below_yours"], r["grantable"], r["editable"], r["can_move_up"])
            for r in rows
        ][1:] == [
            ("Organization Admin", False, False, False, False),
            ("Lead", False, False, False, False),
            ("Middle", True, True, True, False),
            ("Junior", True, True, True, True),
        ]


class TestMoving:
    def test_up_and_down_swap_with_the_neighbour(self, acme, three):
        _lead, _middle, junior = three
        answer = acme.move(junior, "up")

        assert answer.status_code == 200
        assert [r["name"] for r in answer.json()][2:] == ["Lead", "Junior", "Middle"]
        acme.move(junior, "down")
        assert acme.names() == ["Lead", "Middle", "Junior"]

    def test_roles_made_before_there_was_an_order(self, acme, three):
        """All 100 in the database: the oldest first, and a move numbers them."""
        Role.objects.filter(organization_id=acme.org.id).update(display_order=100)
        assert acme.names() == ["Lead", "Middle", "Junior"]

        acme.move(three[2], "up")

        assert acme.names() == ["Lead", "Junior", "Middle"]

    def test_never_past_either_end(self, acme, three):
        """The first of them never passes Organization Admin."""
        for role, direction in [(three[0], "up"), (three[2], "down")]:
            answer = acme.move(role, direction)
            assert (answer.status_code, answer.json()["code"]) == (409, "role_cannot_move")

    def test_never_above_your_own(self, acme, three):
        lead, middle, _junior = three
        acme.signed_in_as(acme.person("lead", lead))

        answer = acme.move(middle, "up")

        assert (answer.status_code, answer.json()["code"]) == (403, "role_not_below_yours")
        assert acme.names() == ["Lead", "Middle", "Junior"]

    def test_below_your_own_is_yours_to_order(self, acme, three):
        lead, _middle, junior = three
        acme.signed_in_as(acme.person("lead", lead))

        assert acme.move(junior, "up").status_code == 200
        assert acme.names() == ["Lead", "Junior", "Middle"]

    def test_never_your_own_role(self, acme, three):
        """Or a Middle could make themselves a Lead."""
        acme.signed_in_as(acme.person("mid", three[1]))

        for direction in ("up", "down"):
            assert acme.move(three[1], direction).json()["code"] == "role_not_below_yours"

    def test_the_built_in_never_moves(self, acme, three, org_admin_role):
        acme.client.force_authenticate(user=acme.owner)

        assert acme.move(org_admin_role, "down").json()["code"] == "built_in_role_unchangeable"

    def test_it_needs_edit_role(self, acme, three):
        viewer = acme.role("Viewer", ["admin.role.view"])
        acme.move(viewer, "up")
        acme.signed_in_as(acme.person("viewer", viewer))

        # Junior is below Viewer, so only the permission stands in the way.
        assert acme.move(three[2], "down").status_code == 403

    def test_another_organisations_role_is_not_found(self, acme):
        theirs = Acme(APIClient(), "Other Co", "owner@other.test", "C-OTHER").role("Theirs")
        acme.client.force_authenticate(user=acme.owner)

        assert acme.move(theirs, "up").status_code == 404


class TestGiving:
    def give(self, acme, person, role):
        return acme.client.post(
            acme.url("admins/"), {"users": [str(person.pk)], "role": role.code}, format="json"
        )

    def test_only_a_role_below_the_givers_own(self, acme, three, org_admin_role):
        lead, middle, junior = three
        new = acme.person("new")
        acme.signed_in_as(acme.person("mid", middle))

        for role in (org_admin_role, lead, middle):
            answer = self.give(acme, new, role)
            assert (answer.status_code, answer.json()["code"]) == (403, "role_not_below_yours")
        assert held_by(new) is None
        assert self.give(acme, new, junior).status_code == 200
        assert held_by(new) == "Junior"

    def test_the_owner_gives_any(self, acme, three, org_admin_role):
        acme.client.force_authenticate(user=acme.owner)

        assert self.give(acme, acme.person("a"), org_admin_role).status_code == 200
        assert self.give(acme, acme.person("b"), three[0]).status_code == 200

    def test_a_low_role_holding_more_than_you_is_still_refused(self, acme, three):
        """Low in the order by mistake: its permissions are asked too."""
        strong = acme.role("Strong", ["admin.user.view", "admin.user.delete"])
        acme.signed_in_as(acme.person("lead", three[0]))

        answer = self.give(acme, acme.person("new"), strong)

        assert (answer.status_code, answer.json()["code"]) == (403, "role_beyond_own_access")

    def test_moving_a_role_up_takes_it_out_of_reach(self, acme, three):
        """The order decides, not the permissions: these three hold the same."""
        _lead, middle, junior = three
        acme.move(junior, "up")
        acme.signed_in_as(acme.person("mid", middle))

        assert self.give(acme, acme.person("new"), junior).status_code == 403

    def test_a_switched_off_role_is_above_nothing(self, acme, three):
        lead = acme.person("lead", three[0])
        lead.grants.update(status="disabled")

        assert is_below_own_role(Membership.objects.get(pk=lead.pk), three[2]) is False


class TestActingOnAnAdmin:
    def change(self, acme, person, role):
        return acme.client.put(
            acme.url(f"admins/{person.pk}/"), {"role": role.code}, format="json"
        )

    def test_only_one_whose_role_is_below_yours(self, acme, three, org_admin_role):
        lead, middle, junior = three
        above, equal = acme.person("above", lead), acme.person("equal", middle)
        below = acme.person("below", junior)
        acme.signed_in_as(acme.person("mid", middle))

        for person in (above, equal):
            assert self.change(acme, person, junior).json()["code"] == "role_not_below_yours"
            answer = acme.client.delete(acme.url(f"admins/{person.pk}/"))
            assert answer.json()["code"] == "role_not_below_yours"
        assert (held_by(above), held_by(equal)) == ("Lead", "Middle")
        assert acme.client.delete(acme.url(f"admins/{below.pk}/")).status_code == 200

    def test_never_raised_to_your_own_or_above(self, acme, three, org_admin_role):
        lead, middle, junior = three
        below = acme.person("below", junior)
        acme.signed_in_as(acme.person("mid", middle))

        for role in (org_admin_role, lead, middle):
            assert self.change(acme, below, role).json()["code"] == "role_not_below_yours"
        assert held_by(below) == "Junior"


class TestChangingARole:
    def test_edit_and_delete_only_below_your_own(self, acme, three):
        lead, middle, junior = three
        acme.signed_in_as(acme.person("mid", middle))
        body = {"name": "Renamed", "description": "", "permissions": ["admin.user.view"]}

        for role in (lead, middle):
            at = acme.url(f"panel-roles/{role.code}/")
            assert acme.client.put(at, body, format="json").json()["code"] == "role_not_below_yours"
            assert acme.client.delete(at).json()["code"] == "role_not_below_yours"
        at = acme.url(f"panel-roles/{junior.code}/")
        assert acme.client.put(at, body, format="json").status_code == 200
        assert acme.client.delete(at).status_code == 204
