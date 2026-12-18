"""
R2 (the owner, 2026-12-18; 02 "R2 SHAPE"): DMS ROLES BELONG TO A TERRITORY.

- A custom DMS role belongs to one territory: the owner chooses (default the
  organisation); anybody else's goes to the territory they work at; somebody
  placed nowhere builds none.
- Only an organisation role may be shared with territories.
- Names are unique per territory; a territory never takes a shared role's
  name, and a role is never shared under a name a territory uses.
- Who sees which: the owner every one; anybody else the built-ins, their own
  territory's and the organisation's shared ones -- never a territory's below.
  Only the owner and the role's own territory edit or delete it.
- Who may hold which (`role_fits_territory()`): a territory's role at that
  territory only; the organisation's unshared role at the organisation only;
  placed nowhere, a built-in or a shared role only (the owner kept that).
- Delete territory moves its roles to the target, refused on a name clash.
- `organizations/0043` puts the existing custom DMS roles at the organisation,
  shared.
"""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps as django_apps
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_dms_position
from core.accounts.models import User
from core.organizations.exceptions import (
    RoleHasNoTerritoryError,
    RoleNameClashAtTargetError,
    RoleNameTakenError,
    RoleNotForThisTerritoryError,
    SharedRoleReadOnlyError,
)
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    Territory,
    TerritoryKind,
)
from core.organizations.selectors import roles_for_app_person
from core.organizations.services import (
    _assert_territory_role_here,
    _place_person,
    assign_apps,
    change_app_role,
    create_app_role,
    delete_app_role,
    delete_territory,
    grant_app_access,
    sign_up,
    update_app_role,
)
from core.permissions.models import TERRITORY_ROLE_APPS, AppCode, Role
from shared.exceptions import InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

PERMS = ["dms.enquiry.view", "dms.enquiry.create"]


class Acme:
    """
    The owner; North (a region) with Dealer-A under it; Dealer-B; a DMS Admin
    at the organisation (Olga), at North (Nora), at Dealer-A (Asha), at
    Dealer-B (Bala), and one placed nowhere (Neel).
    """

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
        self.org = result.organization
        self.owner_user = result.user
        self.owner = Membership.objects.get(user=result.user)
        self.root = Territory.objects.root_for(self.org)
        self.north = Territory.objects.create(
            organization=self.org, kind=TerritoryKind.REGION, name="North"
        )
        self.dealer_a = Territory.objects.add_child(
            self.north, {"organization": self.org, "kind": TerritoryKind.DEALER, "name": "Dealer-A"}
        )
        self.dealer_b = Territory.objects.create(
            organization=self.org, kind=TerritoryKind.DEALER, name="Dealer-B"
        )
        self.olga = self.person("olga", self.root)
        self.nora = self.person("nora", self.north)
        self.asha = self.person("asha", self.dealer_a)
        self.bala = self.person("bala", self.dealer_b)
        self.neel = self.person("neel", None)

    def person(self, name, place, role="dms.admin"):
        user = User.objects.create_user(email=f"{name}@acme.test", password="x", first_name=name)
        membership = Membership.objects.create(user=user, organization=self.org)
        grant_app_access(
            membership=membership,
            app=AppCode.DMS,
            role=Role.objects.get(code=role),
            territories=[place] if place else [],
        )
        return membership

    def role(self, name, actor=None, territory=None, shared=False):
        return create_app_role(
            actor=actor or self.owner,
            organization=self.org,
            app=AppCode.DMS,
            name=name,
            description="",
            permissions=PERMS,
            territory=territory.pk if territory else None,
            shared=shared,
        )

    def give(self, actor, person, role):
        return change_app_role(
            actor=actor,
            organization=self.org,
            person_id=person.pk,
            app=AppCode.DMS,
            role=role.code,
            position=a_dms_position(self.org),
        )

    def client_for(self, membership):
        client = APIClient()
        client.force_authenticate(user=membership.user)
        return client

    def url(self, rest):
        return f"/api/v1/orgs/{self.org.slug}/dms/settings/{rest}"


@pytest.fixture
def acme():
    return Acme()


def held(membership):
    return Membership.objects.get(pk=membership.pk).grants.get(app_id=AppCode.DMS).roles.get().role


class TestWhereARoleBelongs:
    def test_the_owners_goes_to_the_organisation_unshared_by_default(self, acme):
        role = acme.role("Field Sales")
        assert (role.territory_id, role.shared) == (acme.root.pk, False)

    def test_the_owner_may_build_one_for_a_territory(self, acme):
        role = acme.role("Service Lead", territory=acme.dealer_a)
        assert role.territory_id == acme.dealer_a.pk

    def test_anybody_elses_goes_to_the_territory_they_work_at(self, acme):
        assert acme.role("Service Lead", actor=acme.asha).territory_id == acme.dealer_a.pk
        assert acme.role("Desk", actor=acme.olga).territory_id == acme.root.pk

    def test_naming_another_territory_is_not_found(self, acme):
        with pytest.raises(NotFoundError):
            acme.role("Service Lead", actor=acme.asha, territory=acme.dealer_b)

    def test_somebody_placed_nowhere_builds_none(self, acme):
        with pytest.raises(RoleHasNoTerritoryError):
            acme.role("Service Lead", actor=acme.neel)

    def test_only_an_organisation_role_is_shared(self, acme):
        with pytest.raises(InvalidInputError):
            acme.role("Service Lead", actor=acme.asha, shared=True)
        with pytest.raises(InvalidInputError):
            acme.role("Service Lead", territory=acme.dealer_a, shared=True)
        assert acme.role("Field Sales", shared=True).shared is True

    def test_another_organisations_territory_is_not_found(self, acme):
        ActivationCode.objects.create(code="CODE-OTHER")
        other = sign_up(
            activation_code="CODE-OTHER",
            organization_name="Other Co",
            email="boss@other.test",
            password="correct horse battery staple",
        )
        theirs = Territory.objects.create(
            organization=other.organization, kind=TerritoryKind.REGION, name="Theirs"
        )
        with pytest.raises(NotFoundError):
            acme.role("Service Lead", territory=theirs)


class TestNames:
    def test_two_territories_may_each_have_one_never_one_twice(self, acme):
        acme.role("Service Lead", actor=acme.asha)
        acme.role("Service Lead", actor=acme.bala)
        with pytest.raises(RoleNameTakenError):
            acme.role("service lead", actor=acme.asha)

    def test_a_territory_never_takes_a_shared_roles_name(self, acme):
        acme.role("Field Sales", shared=True)
        with pytest.raises(RoleNameTakenError):
            acme.role("Field Sales", actor=acme.asha)

    def test_but_may_take_an_unshared_organisation_roles_name(self, acme):
        acme.role("Desk")
        assert acme.role("Desk", actor=acme.asha).territory_id == acme.dealer_a.pk

    def test_never_shared_under_a_name_a_territory_uses(self, acme):
        acme.role("Desk", actor=acme.asha)
        with pytest.raises(RoleNameTakenError):
            acme.role("Desk", shared=True)
        desk = acme.role("Desk")
        with pytest.raises(RoleNameTakenError):
            update_app_role(
                actor=acme.owner,
                organization=acme.org,
                app=AppCode.DMS,
                code=desk.code,
                name="Desk",
                description="",
                permissions=PERMS,
                shared=True,
            )


class TestWhoSeesWhich:
    def _names(self, acme, membership):
        rows = acme.client_for(membership).get(acme.url("roles/")).json()
        return {r["name"]: r for r in rows if not r["built_in"]}

    def _setup(self, acme):
        acme.role("Org Shared", shared=True)
        acme.role("Org Own")
        acme.role("North Role", actor=acme.nora)
        acme.role("A Role", actor=acme.asha)
        acme.role("B Role", actor=acme.bala)

    def test_the_owner_sees_every_one_with_its_territory(self, acme):
        self._setup(acme)
        rows = self._names(acme, acme.owner)
        assert set(rows) == {"Org Shared", "Org Own", "North Role", "A Role", "B Role"}
        assert rows["A Role"]["territory_name"] == "Dealer-A"
        assert rows["Org Own"]["territory_name"] == "Acme Water"
        assert all(r["editable"] for r in rows.values())

    def test_a_territory_sees_its_own_and_the_shared_never_a_neighbours(self, acme):
        self._setup(acme)
        rows = self._names(acme, acme.asha)
        assert set(rows) == {"Org Shared", "A Role"}
        assert rows["A Role"]["editable"] is True
        assert rows["Org Shared"]["editable"] is False

    def test_the_territory_above_never_sees_the_roles_below(self, acme):
        self._setup(acme)
        assert set(self._names(acme, acme.nora)) == {"Org Shared", "North Role"}

    def test_the_organisation_sees_only_its_own(self, acme):
        self._setup(acme)
        rows = self._names(acme, acme.olga)
        assert set(rows) == {"Org Shared", "Org Own"}
        assert all(r["editable"] for r in rows.values())

    def test_placed_nowhere_sees_only_the_shared(self, acme):
        self._setup(acme)
        assert set(self._names(acme, acme.neel)) == {"Org Shared"}

    def test_copy_permissions_from_offers_only_what_they_see(self, acme):
        self._setup(acme)
        body = acme.client_for(acme.asha).get(acme.url("role-builder/")).json()
        custom = {t["name"] for t in body["templates"]} - set(
            Role.objects.filter(organization_id__isnull=True).values_list("name", flat=True)
        )
        assert custom == {"Org Shared", "A Role"}


class TestEditAndDelete:
    def test_a_shared_role_is_read_only_from_a_territory(self, acme):
        shared = acme.role("Org Shared", shared=True)
        client = acme.client_for(acme.asha)
        body = {"name": "Renamed", "description": "", "permissions": PERMS}

        assert client.put(acme.url(f"roles/{shared.code}/"), body, format="json").status_code == 403
        assert client.delete(acme.url(f"roles/{shared.code}/")).status_code == 403

    def test_a_neighbours_role_does_not_exist_for_them(self, acme):
        theirs = acme.role("B Role", actor=acme.bala)
        client = acme.client_for(acme.asha)
        body = {"name": "Renamed", "description": "", "permissions": PERMS}

        assert client.put(acme.url(f"roles/{theirs.code}/"), body, format="json").status_code == 404
        assert client.delete(acme.url(f"roles/{theirs.code}/")).status_code == 404

    def test_their_own_and_the_owner_any(self, acme):
        mine = acme.role("A Role", actor=acme.asha)
        body = {"name": "A Role 2", "description": "", "permissions": PERMS}

        response = acme.client_for(acme.asha).put(
            acme.url(f"roles/{mine.code}/"), body, format="json"
        )
        assert response.status_code == 200, response.content
        response = acme.client_for(acme.owner).put(
            acme.url(f"roles/{mine.code}/"), {**body, "name": "A Role 3"}, format="json"
        )
        assert response.status_code == 200
        assert Role.objects.get(code=mine.code).name == "A Role 3"

    def test_the_territory_is_fixed_once_made(self, acme):
        mine = acme.role("A Role", actor=acme.asha)
        acme.client_for(acme.owner).put(
            acme.url(f"roles/{mine.code}/"),
            {"name": "A Role", "description": "", "permissions": PERMS,
             "territory": str(acme.dealer_b.pk)},
            format="json",
        )
        assert Role.objects.get(code=mine.code).territory_id == acme.dealer_a.pk

    def test_the_service_refuses_without_the_actor(self, acme):
        mine = acme.role("A Role", actor=acme.asha)
        with pytest.raises(ValueError):
            delete_app_role(organization=acme.org, app=AppCode.DMS, code=mine.code)

    def test_editing_a_shared_role_from_a_territory_is_refused_in_the_service(self, acme):
        shared = acme.role("Org Shared", shared=True)
        with pytest.raises(SharedRoleReadOnlyError):
            update_app_role(
                actor=acme.asha,
                organization=acme.org,
                app=AppCode.DMS,
                code=shared.code,
                name="X",
                description="",
                permissions=PERMS,
            )


class TestGiving:
    def test_a_territorys_role_to_somebody_working_there(self, acme):
        a_role = acme.role("A Role", actor=acme.asha)
        kumar = acme.person("kumar", acme.dealer_a)

        acme.give(acme.asha, kumar, a_role)

        assert held(kumar) == a_role

    def test_never_to_somebody_working_elsewhere(self, acme):
        a_role = acme.role("A Role", territory=acme.dealer_a)
        suresh = acme.person("suresh", acme.dealer_b)

        with pytest.raises(RoleNotForThisTerritoryError, match="Dealer-B"):
            acme.give(acme.owner, suresh, a_role)

    def test_the_organisations_unshared_role_only_at_the_organisation(self, acme):
        own = acme.role("Org Own")
        kumar = acme.person("kumar", acme.dealer_a)
        with pytest.raises(RoleNotForThisTerritoryError):
            acme.give(acme.owner, kumar, own)
        acme.give(acme.owner, acme.person("hari", acme.root), own)

    def test_a_shared_role_anywhere_placed_nowhere_too(self, acme):
        shared = acme.role("Org Shared", shared=True)
        acme.give(acme.asha, acme.person("kumar", acme.dealer_a), shared)
        acme.give(acme.owner, acme.person("pran", None), shared)

    def test_placed_nowhere_takes_only_a_built_in_or_a_shared_role(self, acme):
        """The owner kept this when asked again (2026-12-18)."""
        pran = acme.person("pran", None)
        with pytest.raises(RoleNotForThisTerritoryError, match="no territory"):
            acme.give(acme.owner, pran, acme.role("Org Own"))
        with pytest.raises(RoleNotForThisTerritoryError):
            acme.give(acme.owner, pran, acme.role("A Role", territory=acme.dealer_a))
        acme.give(acme.owner, pran, Role.objects.get(code="dms.admin"))

    def test_a_role_they_cannot_see_is_no_role_at_all(self, acme):
        b_role = acme.role("B Role", actor=acme.bala)
        kumar = acme.person("kumar", acme.dealer_a)
        with pytest.raises(Exception) as caught:
            acme.give(acme.asha, kumar, b_role)
        assert getattr(caught.value, "code", "") == "role_scope_mismatch"

    def test_assign_applications_checks_where_they_work(self, acme):
        a_role = acme.role("A Role", territory=acme.dealer_a)
        user = User.objects.create_user(email="new@acme.test", password="x")
        nobody = Membership.objects.create(user=user, organization=acme.org)
        with pytest.raises(RoleNotForThisTerritoryError):
            assign_apps(
                actor=acme.owner,
                organization=acme.org,
                person_id=nobody.pk,
                apps=[{"app": "dms", "role": a_role.code,
                       "position": a_dms_position(acme.org)}],
            )

    def test_add_user_checks_the_territory_they_are_invited_to(self, acme):
        a_role = acme.role("A Role", actor=acme.asha)
        body = {
            "first_name": "Ravi",
            "last_name": "K",
            "email": "ravi@acme.test",
            "role": a_role.code,
            "position": a_dms_position(acme.org),
        }
        client = acme.client_for(acme.owner)

        refused = client.post(
            acme.url("users/"), {**body, "territory": str(acme.dealer_b.pk)}, format="json"
        )
        given = client.post(
            acme.url("users/"), {**body, "territory": str(acme.dealer_a.pk)}, format="json"
        )

        assert refused.status_code == 409
        assert refused.json()["code"] == "role_not_for_this_territory"
        assert given.status_code == 201, given.content
        assert Invitation.objects.filter(email="ravi@acme.test").count() == 1

    def test_switching_sharing_off_keeps_who_holds_it(self, acme):
        shared = acme.role("Org Shared", shared=True)
        kumar = acme.person("kumar", acme.dealer_a)
        acme.give(acme.asha, kumar, shared)
        update_app_role(
            actor=acme.owner,
            organization=acme.org,
            app=AppCode.DMS,
            code=shared.code,
            name="Org Shared",
            description="",
            permissions=PERMS,
            shared=False,
        )

        # Their Edit still saves (a new position, the same role) ...
        acme.give(acme.asha, kumar, Role.objects.get(code=shared.code))
        assert held(kumar).code == shared.code
        # ... but nobody new below the organisation is given it.
        with pytest.raises(RoleNotForThisTerritoryError):
            acme.give(acme.owner, acme.person("hari", acme.dealer_a), shared)


class TestThePickers:
    def test_edit_offers_built_ins_the_shared_and_their_territorys(self, acme):
        acme.role("Org Shared", shared=True)
        acme.role("Org Own")
        acme.role("A Role", territory=acme.dealer_a)
        acme.role("B Role", territory=acme.dealer_b)
        kumar = acme.person("kumar", acme.dealer_a)

        names = {r.name for r in roles_for_app_person(acme.org, AppCode.DMS, kumar.pk, acme.owner)}

        assert {"DMS Admin", "Org Shared", "A Role"} <= names
        assert not names & {"Org Own", "B Role", "DMS Owner"}

    def test_add_user_narrows_to_a_territory_or_to_nowhere(self, acme):
        acme.role("Org Shared", shared=True)
        acme.role("Org Own")
        acme.role("A Role", territory=acme.dealer_a)
        client = acme.client_for(acme.owner)

        def custom(params):
            rows = client.get(acme.url("invite-roles/") + params).json()
            return {r["name"] for r in rows} & {"Org Shared", "Org Own", "A Role"}

        assert custom("") == {"Org Shared", "Org Own", "A Role"}
        assert custom(f"?territory={acme.dealer_a.pk}") == {"Org Shared", "A Role"}
        assert custom(f"?territory={acme.root.pk}") == {"Org Shared", "Org Own"}
        assert custom("?territory=none") == {"Org Shared"}

    def test_the_admin_panels_catalogue_shows_only_what_the_asker_sees(self, acme):
        acme.role("Org Own")
        acme.role("A Role", territory=acme.dealer_a)
        # Olga is an Organisation admin too (the Admin panel, at the organisation).
        grant_app_access(
            membership=acme.olga,
            app=AppCode.ADMIN,
            role=Role.objects.get(code="admin.org_admin"),
            territories=[acme.root],
        )
        roles_url = f"/api/v1/orgs/{acme.org.slug}/admin/roles/"

        by_owner = acme.client_for(acme.owner).get(roles_url).json()
        by_olga = acme.client_for(acme.olga).get(roles_url).json()

        assert {"Org Own", "A Role"} <= {r["name"] for r in by_owner}
        assert "Org Own" in {r["name"] for r in by_olga}
        assert "A Role" not in {r["name"] for r in by_olga}
        row = next(r for r in by_owner if r["name"] == "A Role")
        assert (row["territory_id"], row["shared"]) == (str(acme.dealer_a.pk), False)


class TestTheBackstop:
    def test_a_grant_is_never_written_with_another_territorys_role(self, acme):
        a_role = acme.role("A Role", territory=acme.dealer_a)
        suresh = acme.person("suresh", acme.dealer_b)
        with pytest.raises(RoleNotForThisTerritoryError):
            grant_app_access(
                membership=suresh, app=AppCode.DMS, role=a_role, territories=[acme.dealer_b]
            )

    def test_nobody_is_moved_away_holding_their_territorys_role(self, acme):
        a_role = acme.role("A Role", territory=acme.dealer_a)
        kumar = acme.person("kumar", acme.dealer_a)
        acme.give(acme.owner, kumar, a_role)
        with pytest.raises(RoleNotForThisTerritoryError):
            _place_person(Membership.objects.get(pk=kumar.pk), acme.dealer_b, None)


class TestDeletingATerritory:
    def _delete(self, acme, territory, target):
        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            delete_territory(actor=acme.owner, territory=territory, transfer_to_id=target.pk)
        finally:
            current_tenant_db.reset(token)

    def test_its_roles_go_with_its_people(self, acme):
        a_role = acme.role("A Role", territory=acme.dealer_a)
        kumar = acme.person("kumar", acme.dealer_a)
        acme.give(acme.owner, kumar, a_role)
        Membership.objects.filter(pk=acme.asha.pk).delete()

        self._delete(acme, acme.dealer_a, acme.dealer_b)

        assert Role.objects.get(pk=a_role.pk).territory_id == acme.dealer_b.pk
        assert held(kumar) == a_role

    def test_a_name_already_used_there_stops_it_before_anything_moves(self, acme):
        a_role = acme.role("Service Lead", territory=acme.dealer_a)
        acme.role("Service Lead", territory=acme.dealer_b)

        with pytest.raises(RoleNameClashAtTargetError, match="Service Lead"):
            self._delete(acme, acme.dealer_a, acme.dealer_b)

        assert Role.objects.get(pk=a_role.pk).territory_id == acme.dealer_a.pk
        assert Territory.objects.filter(pk=acme.dealer_a.pk).exists()


class TestTheSwitchOver:
    def test_existing_custom_dms_roles_go_to_the_organisation_shared(self, acme):
        old = Role.objects.create(
            code="dms.custom_old",
            name="Old one",
            app_id=AppCode.DMS,
            level="org",
            summary="",
            organization_id=acme.org.id,
        )
        admin_role = Role.objects.create(
            code="admin.custom_old",
            name="Old admin",
            app_id=AppCode.ADMIN,
            level="org",
            summary="",
            organization_id=acme.org.id,
        )
        migration = importlib.import_module(
            "core.organizations.migrations.0043_custom_dms_roles_at_the_root"
        )

        crm_role = Role.objects.create(
            code="crm.custom_old",
            name="Old CRM",
            app_id=AppCode.CRM,
            level="org",
            summary="",
            organization_id=acme.org.id,
        )

        migration.to_the_root(django_apps, None)
        migration.to_the_root(django_apps, None)  # idempotent

        old.refresh_from_db()
        admin_role.refresh_from_db()
        crm_role.refresh_from_db()
        assert (old.territory_id, old.shared) == (acme.root.pk, True)
        assert (crm_role.territory_id, crm_role.shared) == (acme.root.pk, True)
        assert (admin_role.territory_id, admin_role.shared) == (None, False)


class TestEveryAppFollowsTheRule:
    """The owner, 2026-12-18: every app's roles follow DMS's rule -- the Admin panel apart."""

    def test_every_app_but_the_admin_panel(self):
        assert set(TERRITORY_ROLE_APPS) == set(AppCode.values) - {AppCode.ADMIN}

    def test_a_crm_territory_role_is_held_only_there(self, acme):
        crm_at_a = Role.objects.create(
            code="crm.custom_a",
            name="A desk",
            app_id=AppCode.CRM,
            level="org",
            summary="",
            organization_id=acme.org.id,
            territory_id=acme.dealer_a.pk,
        )
        _assert_territory_role_here(crm_at_a, acme.dealer_a)
        with pytest.raises(RoleNotForThisTerritoryError):
            _assert_territory_role_here(crm_at_a, acme.dealer_b)

    def test_a_crm_role_s_home_is_a_territory_like_dms(self, acme):
        from core.organizations.services import _role_home

        assert _role_home(acme.asha, acme.org, AppCode.CRM, None) == acme.dealer_a.pk
        assert _role_home(acme.owner, acme.org, AppCode.CRM, None) == acme.root.pk
        with pytest.raises(InvalidInputError):
            _role_home(acme.owner, acme.org, AppCode.ADMIN, acme.dealer_a.pk)
