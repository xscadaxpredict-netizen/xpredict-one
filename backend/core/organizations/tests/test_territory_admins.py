"""
TERRITORY ADMINS (the owner, 2026-12-16; TB1).

Xpredict: North (DMS) and South (DMS, Admin panel), South holding Dealer-01 and
Dealer-02. Ravi works at South and holds the organisation's own "Territory
admin" role there, with Dealer-01 ticked for him.

- The Admin panel is switched on at a territory like any app; a role there is
  placed where its holder works.
- ORGANISATION-ONLY permissions (turning apps on, building roles, Add User):
  a role holding any is never given below the organisation -- Organisation
  admin holds them all, so it stays there; Edit Role may not add one to a role
  held below; refusals name them.
- Reach: his territory + what is ticked for him on the Admin panel grant,
  exactly; nobody once he is removed. A role at the organisation stays
  organisation-wide.
- Every Admin panel list and act is limited to that reach (404 outside).
- PEERS: he may make somebody at South an admin, but not change, remove or
  edit another admin at South (403).
- Territory Management: South read-only, Dealer-01 his to change, Dealer-02
  and North not there (404); what he adds is ticked for him; his own ticks are
  set from above.

Tenant isolation and the scope/capability/state split are the rest of the
suite's; these are the territory-admin rules.
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, an_app, joined, kind_under
from core.accounts.models import User
from core.billing.models import AppSubscription
from core.organizations.exceptions import (
    AppNotRunningHereError,
    OrganisationOnlyRoleError,
    OwnTicksFromAboveError,
    PeerAdminError,
)
from core.organizations.models import (
    ActivationCode,
    Membership,
    MembershipAppViewTerritory,
    Territory,
    TerritoryApp,
    TerritoryKind,
)
from core.organizations.selectors import administers_within
from core.organizations.services import (
    add_territory,
    assign_admin_role,
    create_admin_role,
    grant_app_access,
    remove_from_territory,
    set_can_see,
    sign_up,
    switch_on_app,
    unassign_admin_role,
    update_admin_role,
)
from core.permissions.models import AppCode, Role

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("territories_run_nothing", "exact_sight"),
]

GSTIN = "27AAPFU0939F1ZV"

TERRITORY_ADMIN = [
    "admin.user.view",
    "admin.user.update",
    "admin.admin.view",
    "admin.admin.assign_admin",
    "admin.admin.unassign_admin",
    "admin.territory.view",
    "admin.territory.create",
    "admin.territory.update",
    "admin.territory.set_status",
    "admin.territory.assign_people",
]


def box(org, name, parent=None, kind=None, apps=("dms",)):
    kind = kind or kind_under(parent)
    territory = add_territory(
        organization=org,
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


def at(org, email, place):
    user = User.objects.create_user(email=email, password="x", first_name=email.split("@")[0])
    person = Membership.objects.create(user=user, organization=org)
    grant_app_access(
        membership=person,
        app=AppCode.DMS,
        role=Role.objects.get(code="dms.manager"),
        territories=[place] if place else [],
    )
    return person


class Acme:
    def __init__(self):
        ActivationCode.objects.create(code="CODE-ACME")
        result = sign_up(
            activation_code="CODE-ACME",
            organization_name="Acme Water",
            email="owner@acme.test",
            password="correct horse battery staple",
        )
        result.organization.db_name = TEST_TENANT_ALIAS
        result.organization.save(update_fields=["db_name"])
        AppSubscription.objects.get_or_create(organization=result.organization, app_id="crm")
        self.org = result.organization
        self.owner_user = result.user
        self.owner = Membership.objects.get(user=result.user)
        self.root = Territory.objects.root_for(self.org)
        self.north = box(self.org, "North")
        self.south = box(self.org, "South", apps=("dms", "admin"))
        self.dealer1 = box(self.org, "Dealer-01", self.south)
        self.dealer2 = box(self.org, "Dealer-02", self.south)
        self.role = create_admin_role(
            actor=self.owner,
            organization=self.org,
            name="Territory admin",
            description="",
            permissions=TERRITORY_ADMIN,
        )
        self.ravi = at(self.org, "ravi@acme.test", self.south)
        self.make_admin(self.ravi)
        set_can_see(
            actor=self.owner,
            organization=self.org,
            person_id=self.ravi.pk,
            app=AppCode.ADMIN,
            territory_ids=[self.dealer1.pk],
        )
        self.meena = at(self.org, "meena@acme.test", self.south)
        self.kumar = at(self.org, "kumar@acme.test", self.dealer1)
        self.suresh = at(self.org, "suresh@acme.test", self.dealer2)
        self.arjun = at(self.org, "arjun@acme.test", self.north)

    def make_admin(self, person, role=None):
        assign_admin_role(
            actor=self.owner,
            organization=self.org,
            person_ids=[person.pk],
            role_code=(role or self.role).code,
        )

    def fresh(self, person):
        return Membership.objects.get(pk=person.pk)

    def client_for(self, person):
        client = APIClient()
        client.force_authenticate(user=person.user)
        return client

    def url(self, rest):
        return f"/api/v1/orgs/{self.org.slug}/admin/{rest}"


@pytest.fixture
def acme():
    return Acme()


class TestOrganisationOnly:
    def test_organisation_admin_is_never_given_below_the_organisation(self, acme):
        with pytest.raises(OrganisationOnlyRoleError, match="only for the whole organisation"):
            acme.make_admin(acme.meena, Role.objects.get(code="admin.org_admin"))

    def test_a_role_that_builds_roles_is_not_given_at_a_territory_naming_it(self, acme):
        builder = create_admin_role(
            actor=acme.owner,
            organization=acme.org,
            name="Role builder",
            description="",
            permissions=["admin.role.view", "admin.role.create"],
        )

        with pytest.raises(OrganisationOnlyRoleError, match="Role builder includes"):
            acme.make_admin(acme.meena, builder)

        assert not acme.meena.grants.filter(app_id=AppCode.ADMIN).exists()

    def test_a_role_that_manages_positions_is_not_given_at_a_territory(self, acme):
        """The position chart is the organisation's alone (the owner, 2026-12-17):
        `admin.position.*` is organisation-only, even just seeing it."""
        charter = create_admin_role(
            actor=acme.owner,
            organization=acme.org,
            name="Chart keeper",
            description="",
            permissions=["admin.position.view"],
        )

        with pytest.raises(OrganisationOnlyRoleError, match="Chart keeper includes"):
            acme.make_admin(acme.meena, charter)

        assert not acme.meena.grants.filter(app_id=AppCode.ADMIN).exists()

    def test_edit_role_may_not_add_one_while_it_is_held_below(self, acme):
        with pytest.raises(OrganisationOnlyRoleError, match="held by 1 person below"):
            update_admin_role(
                actor=acme.owner,
                organization=acme.org,
                code=acme.role.code,
                name="Territory admin",
                description="",
                permissions=[*TERRITORY_ADMIN, "admin.user.create"],
            )

    def test_the_territory_must_run_the_admin_panel(self, acme):
        with pytest.raises(AppNotRunningHereError, match="North"):
            acme.make_admin(acme.arjun)

    def test_a_role_at_the_organisation_may_hold_them(self, acme):
        boss = at(acme.org, "boss@acme.test", acme.root)
        acme.make_admin(boss, Role.objects.get(code="admin.org_admin"))

        assert administers_within(acme.fresh(boss)) is None


class TestReach:
    def test_his_territory_and_what_is_ticked_exactly(self, acme):
        assert administers_within(acme.fresh(acme.ravi)) == frozenset(
            {acme.south.pk, acme.dealer1.pk}
        )

    def test_removed_from_his_territory_he_reaches_nobody(self, acme):
        remove_from_territory(
            actor=acme.owner,
            organization=acme.org,
            territory=acme.south,
            person_id=acme.ravi.pk,
            app=AppCode.DMS,
        )

        assert administers_within(acme.fresh(acme.ravi)) == frozenset()

    def test_a_custom_role_at_the_organisation_stays_organisation_wide(self, acme):
        boss = at(acme.org, "boss@acme.test", acme.root)
        acme.make_admin(boss)

        assert administers_within(acme.fresh(boss)) is None

    def test_the_users_list_is_his_reach(self, acme):
        rows = acme.client_for(acme.ravi).get(acme.url("users/")).json()

        assert {row["email"] for row in rows} == {
            "ravi@acme.test",
            "meena@acme.test",
            "kumar@acme.test",
        }
        ravi = next(row for row in rows if row["email"] == "ravi@acme.test")
        assert ravi["administers"] == "territory"

    def test_somebody_outside_it_does_not_exist_for_him(self, acme):
        response = acme.client_for(acme.ravi).put(
            acme.url(f"users/{acme.suresh.pk}/"),
            {"first_name": "S", "last_name": "K", "email": "suresh@acme.test"},
            format="json",
        )

        assert response.status_code == 404

    def test_the_admins_tab_is_his_reach_never_the_owner(self, acme):
        boss = at(acme.org, "boss@acme.test", acme.root)
        acme.make_admin(boss, Role.objects.get(code="admin.org_admin"))

        rows = acme.client_for(acme.ravi).get(acme.url("admins/")).json()

        assert [row["email"] for row in rows] == ["ravi@acme.test"]


def a_lower_role(acme):
    """Below the Territory admin role: a new role starts last (2026-12-23)."""
    return create_admin_role(
        actor=acme.owner,
        organization=acme.org,
        name="People viewer",
        description="",
        permissions=["admin.user.view"],
    )


class TestPeers:
    def test_never_his_own_role(self, acme):
        """Only roles below his own (the owner, 2026-12-23)."""
        response = acme.client_for(acme.ravi).post(
            acme.url("admins/"),
            {"users": [str(acme.meena.pk)], "role": acme.role.code},
            format="json",
        )

        assert response.status_code == 403
        assert response.json()["code"] == "role_not_below_yours"

    def test_he_may_make_somebody_at_his_territory_a_lower_admin(self, acme):
        role = a_lower_role(acme)
        response = acme.client_for(acme.ravi).post(
            acme.url("admins/"),
            {"users": [str(acme.meena.pk)], "role": role.code},
            format="json",
        )

        assert response.status_code == 200, response.content
        admin = acme.fresh(acme.meena).grants.get(app_id=AppCode.ADMIN)
        assert [p.territory.name for p in admin.territories.all()] == ["South"]

    def test_but_not_remove_an_admin_at_his_own_territory(self, acme):
        acme.make_admin(acme.meena)

        with pytest.raises(PeerAdminError):
            unassign_admin_role(
                actor=acme.fresh(acme.ravi), organization=acme.org, person_id=acme.meena.pk
            )
        response = acme.client_for(acme.ravi).delete(acme.url(f"admins/{acme.meena.pk}/"))

        assert response.status_code == 403
        assert response.json()["code"] == "peer_admin"

    def test_an_admin_below_him_is_his_to_change(self, acme):
        switch_on_app(territory=acme.dealer1, app=AppCode.ADMIN)
        acme.make_admin(acme.kumar, a_lower_role(acme))

        unassign_admin_role(
            actor=acme.fresh(acme.ravi), organization=acme.org, person_id=acme.kumar.pk
        )

        assert not acme.fresh(acme.kumar).grants.filter(app_id=AppCode.ADMIN).exists()


class TestTerritoryManagement:
    def test_the_tree_is_his_territory_and_what_is_ticked(self, acme):
        rows = acme.client_for(acme.ravi).get(acme.url("territories/")).json()

        assert {row["name"] for row in rows} == {"South", "Dealer-01"}

    def test_his_own_territory_is_read_only(self, acme):
        response = acme.client_for(acme.ravi).post(
            acme.url(f"territories/{acme.south.pk}/close/")
        )

        assert response.status_code == 403
        assert response.json()["code"] == "own_territory_read_only"

    def test_what_is_ticked_is_his_to_change_and_the_rest_is_not_there(self, acme):
        client = acme.client_for(acme.ravi)

        closed = client.post(acme.url(f"territories/{acme.dealer1.pk}/close/"))
        hidden = client.post(acme.url(f"territories/{acme.dealer2.pk}/close/"))
        north = client.post(acme.url(f"territories/{acme.north.pk}/close/"))

        assert closed.status_code == 200, closed.content
        assert (hidden.status_code, north.status_code) == (404, 404)

    def test_what_he_adds_is_ticked_for_him(self, acme):
        response = acme.client_for(acme.ravi).post(
            acme.url("territories/"),
            {
                "kind": "warehouse",
                "name": "Adyar",
                "code": "ADY",
                "parent_id": str(acme.dealer1.pk),
            },
            format="json",
        )

        assert response.status_code == 201, response.content
        adyar = Territory.objects.get(organization=acme.org, name="Adyar")
        assert MembershipAppViewTerritory.objects.filter(
            app_access__membership=acme.ravi, app_access__app_id=AppCode.ADMIN, territory=adyar
        ).exists()

    def test_nothing_is_added_under_a_territory_he_does_not_see(self, acme):
        response = acme.client_for(acme.ravi).post(
            acme.url("territories/"),
            {
                "kind": "dealer",
                "name": "Dealer-09",
                "code": "D09",
                "parent_id": str(acme.north.pk),
                "gstin": GSTIN,
            },
            format="json",
        )

        assert response.status_code == 404

    def test_his_own_ticks_are_set_from_above(self, acme):
        with pytest.raises(OwnTicksFromAboveError):
            set_can_see(
                actor=acme.fresh(acme.ravi),
                organization=acme.org,
                person_id=acme.ravi.pk,
                app=AppCode.ADMIN,
                territory_ids=[acme.dealer1.pk, acme.dealer2.pk],
            )

    def test_he_ticks_for_others_only_what_he_sees(self, acme):
        response = acme.client_for(acme.ravi).put(
            acme.url(f"users/{acme.meena.pk}/apps/dms/can-see/"),
            {"territories": [str(acme.dealer2.pk)]},
            format="json",
        )

        assert response.status_code == 404


class TestTheScreensAreTold:
    """TB2: what the screens need to grey and label, read only."""

    def test_me_says_where_he_works_and_that_he_is_a_territory_admin(self, acme):
        body = acme.client_for(acme.ravi).get("/api/v1/me/").json()
        [membership] = body["memberships"]

        assert membership["territory"] == {"id": str(acme.south.pk), "name": "South"}
        assert membership["territory_admin"] is True

    def test_the_users_list_says_who_works_at_the_organisation_itself(self, acme):
        boss = at(acme.org, "boss@acme.test", acme.root)
        rows = {
            row["email"]: row["territory_is_root"]
            for row in acme.client_for(acme.owner).get(acme.url("users/")).json()
        }

        assert rows[boss.user.email] is True
        assert rows["ravi@acme.test"] is False

    def test_somebody_else_is_not_one(self, acme):
        body = acme.client_for(acme.kumar).get("/api/v1/me/").json()
        [membership] = body["memberships"]

        assert membership["territory"] == {"id": str(acme.dealer1.pk), "name": "Dealer-01"}
        assert membership["territory_admin"] is False

    def test_roles_say_which_are_only_for_the_whole_organisation(self, acme):
        rows = {
            row["code"]: row["organisation_only"]
            for row in acme.client_for(acme.owner).get(acme.url("panel-roles/")).json()
        }

        assert rows["owner"] is True
        assert rows["admin.org_admin"] is True
        assert rows[acme.role.code] is False

    def test_the_role_builder_tags_each_organisation_only_permission(self, acme):
        body = acme.client_for(acme.owner).get(acme.url("role-builder/")).json()
        tagged = {
            action["permission"]
            for module in body["modules"]
            for row in module["rows"]
            for action in row["actions"]
            if action["organisation_only"]
        }

        assert tagged == {
            "admin.application.create",
            "admin.role.create",
            "admin.role.update",
            "admin.role.delete",
            "admin.user.create",
            # The position chart (`permissions/0048`, 2026-12-17).
            "admin.position.view",
            "admin.position.create",
            "admin.position.update",
            "admin.position.delete",
            # The geography tree (`permissions/0052`, 2026-12-22).
            "admin.geography.view",
            "admin.geography.create",
            "admin.geography.update",
            "admin.geography.delete",
            "admin.geography.assign_territories",
        }


class TestPlacingPeople:
    """
    Assign users gives apps (the owner, 2026-12-22): a territory admin who may
    place people and give apps does both only inside his reach (TB1).
    """

    @pytest.fixture
    def lata(self, acme):
        role = create_admin_role(
            actor=acme.owner,
            organization=acme.org,
            name="Territory placer",
            description="",
            permissions=[*TERRITORY_ADMIN, "admin.user.assign_app"],
        )
        lata = at(acme.org, "lata@acme.test", acme.south)
        acme.make_admin(lata, role)
        set_can_see(
            actor=acme.owner,
            organization=acme.org,
            person_id=lata.pk,
            app=AppCode.ADMIN,
            territory_ids=[acme.dealer1.pk],
        )
        return lata

    def _place(self, acme, actor, people):
        return acme.client_for(actor).post(
            acme.url(f"territories/{acme.dealer1.pk}/people/"),
            {"users": [str(p.pk) for p in people], "apps": [an_app(acme.org)]},
            format="json",
        )

    def test_candidates_are_his_reach(self, acme, lata):
        newcomer = joined(acme.org, "new@acme.test")

        rows = (
            acme.client_for(lata)
            .get(acme.url(f"territories/{acme.dealer1.pk}/people/candidates/"))
            .json()
        )

        emails = {row["email"] for row in rows}
        assert "meena@acme.test" in emails
        # Outside his reach: Dealer-02, North, and somebody seated nowhere.
        assert not emails & {"suresh@acme.test", "arjun@acme.test", newcomer.user.email}

    def test_somebody_outside_his_reach_does_not_exist_for_him(self, acme, lata):
        newcomer = joined(acme.org, "new@acme.test")

        outside = self._place(acme, lata, [newcomer])

        assert outside.status_code == 404
        assert not newcomer.grants.exists()
