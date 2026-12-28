"""
DMS'S ROLES ARE ORDERED TOO (the owner, 2026-12-23; the Admin panel's:
`core/organizations/tests/test_admin_role_order.py`).

The order used here, highest first: DMS Admin, Lead, Middle, Junior.

INSIDE DMS (DMS settings) somebody:
- gives only a role below their own, holding nothing they do not;
- edits, switches off, removes -- and opens the join link of -- only people
  whose DMS role is below theirs;
- on their own row corrects their name and nothing else;
- edits, deletes and moves only roles below their own.

FROM THE ADMIN PANEL any DMS role may be given to OTHER people, never to
oneself (the owner: "Yes, any role").
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position, add_dealer, joined
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    MembershipAppAccess,
    Position,
    Territory,
)
from core.organizations.services import create_app_role, grant_app_access, sign_up
from core.permissions.models import AppCode, Role

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

FULL = [
    "dms.user.view",
    "dms.user.create",
    "dms.user.update",
    "dms.user.deactivate",
    "dms.user.delete",
    "dms.role.view",
    "dms.role.create",
    "dms.role.update",
    "dms.role.delete",
]
NOT_BELOW = "role_not_below_yours"
OWN = "own_app_access"


class Acme:
    def __init__(self):
        ActivationCode.objects.create(code="C-ACME")
        result = sign_up(
            activation_code="C-ACME",
            organization_name="Acme Water",
            email="owner@acme.test",
            password="correct horse battery staple",
        )
        self.org, self.owner_user = result.organization, result.user
        self.owner = Membership.objects.get(user=result.user)
        self.root = Territory.objects.root_for(self.org)
        self.position = Position.objects.get(pk=a_dms_position(self.org))
        self.client = APIClient()
        self.admin_role = Role.objects.get(code="dms.admin")

    def role(self, name, permissions=FULL, territory=None) -> Role:
        """The organisation's are shared, so they fit people placed nowhere yet too (R2)."""
        return create_app_role(
            actor=self.owner,
            organization=self.org,
            app=AppCode.DMS,
            name=name,
            description="",
            permissions=permissions,
            territory=territory.pk if territory else None,
            shared=territory is None,
        )

    def person(self, name, role=None, place=None, app=AppCode.DMS) -> Membership:
        joined(self.org, f"{name}@acme.test")
        membership = Membership.objects.get(
            organization=self.org, user__email=f"{name}@acme.test"
        )
        if role is not None:
            grant_app_access(
                membership=membership,
                app=app,
                role=role,
                territories=[place or self.root],
                position=self.position if app == AppCode.DMS else None,
            )
        return membership

    def as_(self, membership) -> APIClient:
        self.client.force_authenticate(user=membership.user)
        return self.client

    def dms(self, path) -> str:
        return f"/api/v1/orgs/{self.org.slug}/dms/settings/{path}"

    def admin(self, path) -> str:
        return f"/api/v1/orgs/{self.org.slug}/admin/{path}"

    def form(self, name, role: Role, **more) -> dict:
        return {
            "first_name": name.title(),
            "last_name": "K",
            "email": f"{name}@acme.test",
            "role": role.code,
            "position": str(self.position.pk),
            **more,
        }

    def invite(self, name, role):
        """To work at the organisation: an app's admin must say where (2026-12-28)."""
        body = self.form(name, role, territory=str(self.root.pk))
        return self.client.post(self.dms("users/"), body, format="json")

    def edit(self, person, name, role, **more):
        return self.client.put(
            self.dms(f"users/{person.pk}/"), self.form(name, role, **more), format="json"
        )

    def roles(self, viewer) -> list[dict]:
        return self.as_(viewer).get(self.dms("roles/")).json()

    def own_names(self) -> list[str]:
        return [r["name"] for r in self.roles(self.owner) if not r["built_in"]]

    def move(self, role, direction):
        return self.client.post(
            self.dms(f"roles/{role.code}/move/"), {"direction": direction}, format="json"
        )

    def held(self, person) -> str | None:
        grant = MembershipAppAccess.objects.filter(membership=person, app_id=AppCode.DMS).first()
        return grant.roles.get().role.name if grant else None


@pytest.fixture
def acme():
    return Acme()


@pytest.fixture
def three(acme):
    return acme.role("Lead"), acme.role("Middle"), acme.role("Junior")


def refused(answer, code=NOT_BELOW):
    assert answer.json()["code"] == code, answer.json()
    return True


class TestGivingInsideDms:
    def test_add_user_gives_only_a_role_below_your_own(self, acme, three):
        lead, middle, junior = three
        acme.as_(acme.person("mid", middle))

        for role in (acme.admin_role, lead, middle):
            answer = acme.invite("new", role)
            assert answer.status_code == 403 and refused(answer)
        # The whole invitation is refused, not left behind without its app.
        assert not Invitation.objects.filter(organization=acme.org).exists()
        assert acme.invite("new", junior).status_code == 201

    def test_edit_gives_only_a_role_below_your_own(self, acme, three):
        lead, middle, junior = three
        jo = acme.person("jo", junior)
        acme.as_(acme.person("mid", middle))

        for role in (acme.admin_role, lead, middle):
            assert refused(acme.edit(jo, "jo", role))
        assert acme.held(jo) == "Junior"
        assert acme.edit(jo, "jo", junior).status_code == 200

    def test_a_pending_persons_role_too(self, acme, three):
        _lead, middle, junior = three
        acme.as_(acme.owner)
        waiting = acme.invite("new", junior).json()["id"]
        acme.as_(acme.person("mid", middle))

        answer = acme.client.put(
            acme.dms(f"users/{waiting}/"), acme.form("new", acme.admin_role), format="json"
        )

        assert refused(answer)

    def test_a_low_role_holding_more_than_you_is_still_refused(self, acme, three):
        strong = acme.role("Strong", ["dms.enquiry.view"])
        acme.as_(acme.person("lead", three[0]))

        assert refused(acme.invite("new", strong), "role_beyond_own_access")

    def test_a_dms_admin_gives_any_custom_role_but_never_dms_admin(self, acme, three):
        acme.as_(acme.person("boss", acme.admin_role))

        assert refused(acme.invite("a", acme.admin_role))
        assert acme.invite("b", three[0]).status_code == 201

    def test_the_owner_gives_any(self, acme, three):
        acme.as_(acme.owner)

        assert acme.invite("a", acme.admin_role).status_code == 201

    def test_the_pickers_say_which_and_why(self, acme, three):
        strong = acme.role("Strong", ["dms.enquiry.view"])
        jo = acme.person("jo", three[2])
        client = acme.as_(acme.person("mid", three[1]))
        expected = {
            "DMS Admin": (False, False),
            "Lead": (False, False),
            "Middle": (False, False),
            "Junior": (True, True),
            strong.name: (False, True),
        }

        for path in ("invite-roles/", f"users/{jo.pk}/roles/"):
            rows = client.get(acme.dms(path)).json()
            assert [r["name"] for r in rows if r["name"] in expected] == list(expected)
            assert {
                r["name"]: (r["grantable"], r["below_yours"])
                for r in rows
                if r["name"] in expected
            } == expected


class TestActingOnPeople:
    def test_only_people_whose_role_is_below_yours(self, acme, three):
        lead, middle, junior = three
        above, equal = acme.person("above", lead), acme.person("equal", middle)
        below = acme.person("below", junior)
        client = acme.as_(acme.person("mid", middle))

        for person, name in ((above, "above"), (equal, "equal")):
            at = acme.dms(f"users/{person.pk}/")
            assert refused(acme.edit(person, name, junior))
            assert refused(client.post(f"{at}deactivate/"))
            assert refused(client.delete(at))
        assert (acme.held(above), acme.held(equal)) == ("Lead", "Middle")
        at = acme.dms(f"users/{below.pk}/")
        assert client.post(f"{at}deactivate/").status_code == 200
        assert client.post(f"{at}activate/").status_code == 200
        assert client.delete(at).status_code == 204

    def test_a_higher_persons_join_link_is_not_yours(self, acme, three):
        """Whoever holds the link joins as them, with their role."""
        _lead, middle, junior = three
        acme.as_(acme.owner)
        high = acme.invite("high", acme.admin_role).json()["id"]
        low = acme.invite("low", junior).json()["id"]
        client = acme.as_(acme.person("mid", middle))

        assert refused(client.get(acme.dms(f"users/{high}/invite-link/")))
        assert refused(client.post(acme.dms(f"users/{high}/resend-invitation/")))
        assert client.get(acme.dms(f"users/{low}/invite-link/")).status_code == 200
        assert client.post(acme.dms(f"users/{low}/resend-invitation/")).status_code == 204

    def test_the_list_says_who_is_yours_to_change(self, acme, three):
        lead, middle, junior = three
        acme.person("above", lead)
        acme.person("below", junior)
        acme.as_(acme.owner)
        acme.invite("waiting", acme.admin_role)
        client = acme.as_(acme.person("mid", middle))

        rows = client.get(acme.dms("users/")).json()

        assert {
            r["email"].split("@")[0]: (r["below_yours"], r["is_you"]) for r in rows
        } == {
            "owner": (False, False),
            "above": (False, False),
            "below": (True, False),
            "waiting": (False, False),
            "mid": (False, True),
        }


class TestYourself:
    @pytest.mark.usefixtures("exact_sight")
    def test_your_name_and_nothing_else(self, acme, three):
        _lead, middle, junior = three
        mid = acme.person("mid", middle)
        other = Position.objects.create(organization=acme.org, name="Another chair")
        dealer = add_dealer(organization=acme.org, name="Delhi")
        acme.as_(mid)

        assert refused(acme.edit(mid, "mid", acme.admin_role), OWN)
        assert refused(acme.edit(mid, "mid", junior), OWN)
        assert refused(acme.edit(mid, "mid", middle, position=str(other.pk)), OWN)
        assert refused(acme.edit(mid, "mid", middle, can_see=[str(dealer.pk)]), OWN)
        assert acme.held(mid) == "Middle"
        answer = acme.edit(mid, "mid", middle)
        assert (answer.status_code, answer.json()["first_name"]) == (200, "Mid")

    def test_nobody_switches_off_or_removes_themselves(self, acme, three):
        mid = acme.person("mid", three[1])
        client = acme.as_(mid)

        assert refused(client.post(acme.dms(f"users/{mid.pk}/deactivate/")), OWN)
        assert refused(client.delete(acme.dms(f"users/{mid.pk}/")), OWN)


class TestFromTheAdminPanel:
    DESK = (
        "admin.user.view",
        "admin.user.assign_app",
        "admin.user.edit_app",
        "admin.user.disable_app",
        "admin.territory.view",
        "admin.territory.assign_people",
    )

    @pytest.fixture
    def desk(self, acme):
        """Somebody giving apps from the Admin panel, holding no DMS role."""
        role = create_app_role(
            actor=acme.owner,
            organization=acme.org,
            app=AppCode.ADMIN,
            name="Desk",
            description="",
            permissions=list(self.DESK),
        )
        return acme.person("desk", role, app=AppCode.ADMIN)

    def assign(self, acme, person, role):
        return acme.client.post(
            acme.admin(f"territories/{acme.root.pk}/people/"),
            {
                "users": [str(person.pk)],
                "apps": [
                    {"app": "dms", "role": role.code, "position": str(acme.position.pk)}
                ],
            },
            format="json",
        )

    def tile(self, acme, person, role):
        return acme.client.put(
            acme.admin(f"users/{person.pk}/apps/dms/"),
            {"role": role.code, "position": str(acme.position.pk)},
            format="json",
        )

    def test_any_role_to_other_people(self, acme, three, desk):
        new, jo = acme.person("new"), acme.person("jo", three[2])
        acme.as_(desk)

        assert self.assign(acme, new, acme.admin_role).status_code in (200, 201)
        assert acme.held(new) == "DMS Admin"
        assert self.tile(acme, jo, acme.admin_role).status_code == 200
        assert acme.held(jo) == "DMS Admin"

    def test_never_to_yourself(self, acme, three, desk):
        acme.as_(desk)
        assert refused(self.assign(acme, desk, three[2]), OWN)
        assert acme.held(desk) is None

        grant_app_access(
            membership=desk,
            app=AppCode.DMS,
            role=three[2],
            territories=[acme.root],
            position=acme.position,
        )
        assert refused(self.tile(acme, desk, acme.admin_role), OWN)
        assert acme.held(desk) == "Junior"

    def test_nobody_switches_their_own_off_or_on(self, acme, three, desk):
        grant_app_access(
            membership=desk,
            app=AppCode.DMS,
            role=three[2],
            territories=[acme.root],
            position=acme.position,
        )
        client = acme.as_(desk)
        at = acme.admin(f"users/{desk.pk}/apps/dms/")

        # Off too, since the Users page follows the order (2026-12-23).
        assert refused(client.post(f"{at}disable/"), OWN)
        assert refused(client.post(f"{at}enable/"), OWN)


class TestTheOrder:
    def test_highest_first_a_new_role_last(self, acme, three):
        rows = [r for r in acme.roles(acme.owner) if r["name"] != "DMS Owner"]
        own = [r for r in rows if not r["built_in"]]

        assert rows[0]["name"] == "DMS Admin" and rows[0]["order"] == 1
        assert [r["order"] for r in rows] == list(range(1, len(rows) + 1))
        assert [
            (r["name"], r["grantable"], r["can_move_up"], r["can_move_down"]) for r in own
        ] == [
            ("Lead", True, False, True),
            ("Middle", True, True, True),
            ("Junior", True, True, False),
        ]

    def test_dms_owner_has_no_place_and_is_never_given(self, acme):
        row = next(r for r in acme.roles(acme.owner) if r["name"] == "DMS Owner")

        assert (row["order"], row["grantable"], row["below_yours"]) == (None, False, False)

    def test_what_a_role_holder_may_do(self, acme, three):
        rows = {r["name"]: r for r in acme.roles(acme.person("lead", three[0]))}

        assert [
            (rows[n]["below_yours"], rows[n]["editable"], rows[n]["can_move_up"])
            for n in ("DMS Admin", "Lead", "Middle", "Junior")
        ] == [
            (False, False, False),
            (False, False, False),
            (True, True, False),
            (True, True, True),
        ]

    def test_moving_only_below_your_own(self, acme, three):
        lead, middle, junior = three
        acme.as_(acme.person("lead", lead))

        assert refused(acme.move(lead, "down"))
        assert refused(acme.move(middle, "up"))
        assert acme.move(junior, "up").status_code == 200
        assert acme.own_names() == ["Lead", "Junior", "Middle"]

    def test_editing_and_deleting_only_below_your_own(self, acme, three):
        lead, middle, junior = three
        client = acme.as_(acme.person("mid", middle))
        body = {"name": "Renamed", "description": "", "permissions": ["dms.user.view"]}

        for role in (lead, middle):
            at = acme.dms(f"roles/{role.code}/")
            assert refused(client.put(at, body, format="json"))
            assert refused(client.delete(at))
        assert client.delete(acme.dms(f"roles/{junior.code}/")).status_code == 204

    def test_it_needs_edit_role(self, acme, three):
        viewer = acme.role("Viewer", ["dms.role.view"])
        acme.as_(acme.owner)
        acme.move(viewer, "up")
        acme.as_(acme.person("viewer", viewer))

        assert acme.move(three[2], "down").status_code == 403


class TestATerritorysOwnRoles:
    """One order for the organisation; everybody moves among the roles they see."""

    @pytest.fixture
    def places(self, acme):
        a = add_dealer(organization=acme.org, name="Dealer A")
        b = add_dealer(organization=acme.org, name="Dealer B")
        roles = {
            "Head": acme.role("Head", territory=a),
            "Hidden": acme.role("Hidden", territory=b),
            "Shared": acme.role("Shared"),
            "Hand": acme.role("Hand", territory=a),
        }
        return a, roles

    def test_moving_passes_what_you_do_not_see_and_leaves_its_order(self, acme, places):
        a, roles = places
        other = acme.role("Extra", territory=a)
        acme.as_(acme.person("head", roles["Head"], place=a))

        # Hand's neighbour above is Shared; Hidden belongs to the other dealer.
        assert acme.move(roles["Hand"], "up").status_code == 200
        assert acme.own_names() == ["Head", "Hidden", "Hand", "Shared", "Extra"]
        acme.as_(Membership.objects.get(user__email="head@acme.test"))
        assert acme.move(roles["Hand"], "up").json()["code"] == NOT_BELOW
        assert acme.move(other, "up").status_code == 200
        assert acme.own_names() == ["Head", "Hidden", "Hand", "Extra", "Shared"]

    def test_a_hidden_role_in_between_keeps_its_place_beside_the_others(self, acme, places):
        """Head, Hidden, Shared, Hand, Hidden too, Extra: Extra passes two, neither swaps."""
        a, roles = places
        acme.role("Hidden too", territory=Territory.objects.get(name="Dealer B"))
        extra = acme.role("Extra", territory=a)
        acme.as_(acme.person("head", roles["Head"], place=a))

        assert acme.move(extra, "up").status_code == 200
        assert acme.own_names() == ["Head", "Hidden", "Shared", "Extra", "Hand", "Hidden too"]

    def test_the_places_are_numbered_as_you_see_them(self, acme, places):
        a, roles = places
        rows = acme.roles(acme.person("head", roles["Head"], place=a))
        own = [r for r in rows if not r["built_in"]]

        assert [r["name"] for r in own] == ["Head", "Shared", "Hand"]
        assert [r["order"] for r in own] == list(range(own[0]["order"], own[0]["order"] + 3))
        assert "Hidden" not in {r["name"] for r in rows}

    def test_the_organisations_shared_role_is_given_but_not_moved(self, acme, places):
        a, roles = places
        acme.as_(acme.person("head", roles["Head"], place=a))

        answer = acme.client.post(
            acme.dms("users/"),
            acme.form("new", roles["Shared"], territory=str(a.pk)),
            format="json",
        )

        assert answer.status_code == 201, answer.json()
        assert acme.move(roles["Shared"], "up").json()["code"] == "shared_role_read_only"
