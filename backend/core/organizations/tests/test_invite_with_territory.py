"""
INVITING FROM AN APP WITH A TERRITORY (the owner, 2026-12-16; TC1).

The same Acme as `test_territory_admins.py`: Ravi is a territory admin at
South with Dealer-01 ticked, and now also holds a DMS role that may add users.

- DMS -> Users -> Add User takes a TERRITORY: inside the inviter's reach (404
  otherwise), running DMS (refused, naming it), and required of anybody
  narrower than the organisation, so nobody they invite vanishes from sight.
- Accepting places the person there in every app -- checked again: a territory
  closed since, or no longer running the app, is refused with the reason.
- The pending person is seen by whoever's reach covers that territory; the DMS
  Users list is the viewer's reach (never the owner, for a territory admin).
- A DMS-only inviter (no Admin panel role) reaches their territory and what is
  ticked for them in DMS (Q140 item 6).
- Delete territory moves its pending invitations to the target.
"""

from __future__ import annotations

import pytest

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_dms_position
from core.organizations.exceptions import InvitationTerritoryGoneError
from core.organizations.models import Invitation, Membership, MembershipAppAccess
from core.organizations.services import (
    accept_invitation,
    close_territory,
    create_admin_role,
    create_app_role,
    delete_territory,
    grant_app_access,
    invite_person,
    invite_to_app,
    set_can_see,
)
from core.organizations.tests.test_territory_admins import Acme, at, box
from core.permissions.models import AppCode, Role
from shared.base_models import people_scope, territory_scope
from shared.exceptions import NotFoundError

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("territories_run_nothing", "exact_sight"),
]


def may_add_users(acme, person, place):
    """Give `person` a DMS role that may add users, keeping where they work."""
    role = create_app_role(
        actor=acme.owner,
        organization=acme.org,
        app=AppCode.DMS,
        name=f"People {person.pk.hex[:6]}",
        description="",
        permissions=["dms.user.view", "dms.user.create"],
    )
    grant_app_access(membership=person, app=AppCode.DMS, role=role, territories=[place])
    return Membership.objects.get(pk=person.pk)


@pytest.fixture
def acme():
    acme = Acme()
    acme.ravi = may_add_users(acme, acme.ravi, acme.south)
    return acme


def a_lower_role(acme) -> Role:
    """
    What these inviters give: a role BELOW their own (the owner, 2026-12-23) --
    made at the first invite, so after theirs, and shared so it fits anywhere.
    """
    return Role.objects.filter(
        organization_id=acme.org.id, name="Newcomer"
    ).first() or create_app_role(
        actor=acme.owner,
        organization=acme.org,
        app=AppCode.DMS,
        name="Newcomer",
        description="",
        permissions=["dms.user.view"],
        shared=True,
    )


def invite(acme, actor, *, email="new@acme.test", territory=None):
    return acme.client_for(actor).post(
        f"/api/v1/orgs/{acme.org.slug}/dms/settings/users/",
        {
            "first_name": "New",
            "last_name": "Person",
            "email": email,
            "role": a_lower_role(acme).code,
            "position": str(a_dms_position(acme.org)),
            "territory": str(territory.pk) if territory else None,
        },
        format="json",
    )


def dms_users(acme, viewer):
    rows = acme.client_for(viewer).get(f"/api/v1/orgs/{acme.org.slug}/dms/settings/users/").json()
    return {row["email"]: row for row in rows}


class TestInvitingWithATerritory:
    def test_inside_his_reach_the_invitation_carries_it(self, acme):
        response = invite(acme, acme.ravi, territory=acme.dealer1)

        assert response.status_code == 201, response.content
        assert Invitation.objects.get(email="new@acme.test").territory == acme.dealer1
        assert [p["name"] for p in response.json()["places"]] == ["Dealer-01"]

    def test_outside_his_reach_is_not_there(self, acme):
        assert invite(acme, acme.ravi, territory=acme.dealer2).status_code == 404
        assert invite(acme, acme.ravi, territory=acme.north).status_code == 404
        assert not Invitation.objects.filter(email="new@acme.test").exists()

    def test_inviting_a_person_there_is_checked_on_its_own(self, acme):
        """`invite_person()` itself refuses a territory outside the inviter's reach."""
        with pytest.raises(NotFoundError):
            invite_person(
                actor=Membership.objects.get(pk=acme.ravi.pk),
                organization=acme.org,
                email="other@acme.test",
                first_name="O",
                last_name="P",
                territory=acme.dealer2,
            )

    def test_somebody_narrower_than_the_organisation_must_name_one(self, acme):
        response = invite(acme, acme.ravi)

        assert response.status_code == 422
        assert response.json()["errors"][0]["field"] == "territory"

    def test_the_owner_may_leave_it_for_later(self, acme):
        response = invite(acme, acme.owner)

        assert response.status_code == 201, response.content
        assert Invitation.objects.get(email="new@acme.test").territory is None

    def test_a_territory_not_running_dms_is_refused_naming_it(self, acme):
        quiet = box(acme.org, "Quiet Dealer", acme.south, apps=())
        set_can_see(
            actor=acme.owner,
            organization=acme.org,
            person_id=acme.ravi.pk,
            app=AppCode.ADMIN,
            territory_ids=[acme.dealer1.pk, quiet.pk],
        )

        response = invite(acme, acme.ravi, territory=quiet)

        assert response.status_code == 409
        assert "Quiet Dealer" in response.json()["detail"]


class TestAccepting:
    def _invitation(self, acme, territory):
        return invite_to_app(
            actor=acme.owner,
            organization=acme.org,
            app=AppCode.DMS,
            email="new@acme.test",
            first_name="New",
            last_name="Person",
            role="dms.manager",
            position=a_dms_position(acme.org),
            territory=territory.pk,
        )

    def test_places_them_where_they_were_invited(self, acme):
        invitation = self._invitation(acme, acme.dealer1)

        accepted = accept_invitation(token=invitation.token, password="correct horse battery")
        joined = accepted.membership

        grant = joined.grants.get(app_id=AppCode.DMS)
        assert [p.territory.name for p in grant.territories.all()] == ["Dealer-01"]

    def test_a_territory_closed_since_is_refused_with_the_reason(self, acme):
        invitation = self._invitation(acme, acme.dealer1)
        close_territory(territory=acme.dealer1)

        with pytest.raises(InvitationTerritoryGoneError, match="Dealer-01 has closed"):
            accept_invitation(token=invitation.token, password="correct horse battery")

        assert not Membership.objects.filter(user__email="new@acme.test").exists()

    def test_delete_territory_moves_the_invitation_to_its_target(self, acme):
        invitation = self._invitation(acme, acme.dealer1)
        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), people_scope(None):
                delete_territory(
                    actor=acme.owner, territory=acme.dealer1, transfer_to_id=acme.dealer2.pk
                )
        finally:
            current_tenant_db.reset(token)

        invitation.refresh_from_db()
        assert invitation.territory == acme.dealer2


class TestWhoSeesThem:
    def test_the_pending_person_is_in_his_lists(self, acme):
        invite(acme, acme.ravi, territory=acme.dealer1)

        assert "new@acme.test" in dms_users(acme, acme.ravi)
        admin_rows = acme.client_for(acme.ravi).get(acme.url("users/")).json()
        assert "new@acme.test" in {row["email"] for row in admin_rows}

    def test_his_dms_users_list_is_his_reach_never_the_owner(self, acme):
        rows = dms_users(acme, acme.ravi)

        assert set(rows) == {"ravi@acme.test", "meena@acme.test", "kumar@acme.test"}

    def test_the_owner_sees_everybody(self, acme):
        rows = dms_users(acme, acme.owner)

        assert {"owner@acme.test", "suresh@acme.test", "arjun@acme.test"} <= set(rows)


class TestADmsOnlyInviter:
    """No Admin panel role: their DMS territory and what is ticked for them in DMS."""

    def test_invites_at_his_territory_but_not_beside_or_above_it(self, acme):
        kumar = may_add_users(acme, acme.kumar, acme.dealer1)

        assert invite(acme, kumar, territory=acme.dealer1).status_code == 201
        assert (
            invite(acme, kumar, email="other@acme.test", territory=acme.south).status_code == 404
        )

    def test_and_what_is_ticked_for_him_in_dms(self, acme):
        branch = box(acme.org, "Adyar", acme.dealer1)
        kumar = may_add_users(acme, acme.kumar, acme.dealer1)
        set_can_see(
            actor=acme.owner,
            organization=acme.org,
            person_id=kumar.pk,
            app=AppCode.DMS,
            territory_ids=[branch.pk],
        )

        fresh = Membership.objects.get(pk=kumar.pk)
        assert invite(acme, fresh, territory=branch).status_code == 201

    def test_but_not_a_territory_under_his_that_is_not_ticked(self, acme):
        branch = box(acme.org, "Adyar", acme.dealer1)
        kumar = may_add_users(acme, acme.kumar, acme.dealer1)

        assert invite(acme, kumar, territory=branch).status_code == 404

    def test_a_dms_only_inviter_at_the_organisation_adds_there_and_where_ticked(self, acme):
        """The organisation is a business like any other (the owner, 2026-12-28)."""
        boss = may_add_users(acme, at(acme.org, "boss@acme.test", acme.root), acme.root)

        assert invite(acme, boss, territory=acme.dealer2).status_code == 404
        assert invite(acme, boss, territory=acme.root).status_code == 201

        MembershipAppAccess.objects.get(membership=boss, app_id="dms").view_territories.create(
            territory=acme.dealer2
        )
        boss = Membership.objects.get(pk=boss.pk)
        assert invite(acme, boss, territory=acme.dealer2, email="two@acme.test").status_code == 201


class TestWhereAddUserOffers:
    def test_his_reach_where_dms_runs_and_he_must_choose(self, acme):
        body = acme.client_for(acme.ravi).get(
            f"/api/v1/orgs/{acme.org.slug}/dms/settings/invite-territories/"
        ).json()

        assert body["required"] is True
        assert [t["name"] for t in body["territories"]] == ["South", "Dealer-01"]

    def test_the_owner_may_leave_it_and_sees_all(self, acme):
        body = acme.client_for(acme.owner).get(
            f"/api/v1/orgs/{acme.org.slug}/dms/settings/invite-territories/"
        ).json()

        assert body["required"] is False
        assert {"Acme Water", "North", "South", "Dealer-01", "Dealer-02"} <= {
            t["name"] for t in body["territories"]
        }


class TestTheLink:
    """DMS's own door to a pending person's link (2026-12-16)."""

    def _link(self, acme, viewer, person_id):
        return acme.client_for(viewer).get(
            f"/api/v1/orgs/{acme.org.slug}/dms/settings/users/{person_id}/invite-link/"
        )

    def test_a_territory_admin_gets_the_link_of_somebody_he_added(self, acme):
        created = invite(acme, acme.ravi, territory=acme.dealer1).json()

        response = self._link(acme, acme.ravi, created["id"])

        assert response.status_code == 200, response.content
        assert "/invite/" in response.json()["link"]

    def test_never_somebody_invited_outside_his_reach(self, acme):
        created = invite(acme, acme.owner, territory=acme.dealer2).json()

        assert self._link(acme, acme.ravi, created["id"]).status_code == 404

    def test_never_an_invitation_that_is_not_into_dms(self, acme):
        person = invite_person(
            actor=acme.owner,
            organization=acme.org,
            email="adminonly@acme.test",
            first_name="A",
            last_name="O",
        )

        assert self._link(acme, acme.owner, person.pk).status_code == 404


class TestResend:
    """DMS's own Resend, and the Admin panel's Show link for Resend holders (2026-12-16)."""

    def test_a_territory_admin_resends_from_dms_and_the_old_link_dies(self, acme):
        created = invite(acme, acme.ravi, territory=acme.dealer1).json()
        before = Invitation.objects.get(pk=created["id"]).token

        response = acme.client_for(acme.ravi).post(
            f"/api/v1/orgs/{acme.org.slug}/dms/settings/users/{created['id']}/resend-invitation/"
        )

        assert response.status_code == 204, response.content
        assert Invitation.objects.get(pk=created["id"]).token != before

    def test_never_outside_his_reach(self, acme):
        created = invite(acme, acme.owner, territory=acme.dealer2).json()

        response = acme.client_for(acme.ravi).post(
            f"/api/v1/orgs/{acme.org.slug}/dms/settings/users/{created['id']}/resend-invitation/"
        )

        assert response.status_code == 404

    def test_the_admin_panels_show_link_opens_to_whoever_may_resend(self, acme):
        role = create_admin_role(
            actor=acme.owner,
            organization=acme.org,
            name="Resender",
            description="",
            permissions=["admin.user.view", "admin.user.resend_invitation"],
        )
        acme.make_admin(acme.meena, role)
        created = invite(acme, acme.owner, territory=acme.south).json()

        response = acme.client_for(acme.meena).get(
            acme.url(f"users/{created['id']}/invite-link/")
        )

        assert response.status_code == 200, response.content

    def test_dms_never_resends_an_invitation_that_is_not_into_dms(self, acme):
        person = invite_person(
            actor=acme.owner,
            organization=acme.org,
            email="adminonly@acme.test",
            first_name="A",
            last_name="O",
        )

        response = acme.client_for(acme.owner).post(
            f"/api/v1/orgs/{acme.org.slug}/dms/settings/users/{person.pk}/resend-invitation/"
        )

        assert response.status_code == 404
