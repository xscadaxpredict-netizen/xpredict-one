"""
DMS settings -> Users & Roles -> Roles (2026-11-28, "like the Admin panel"):
`dms/settings/roles/` (list; POST New Role), `roles/<code>/` (PUT Edit Role,
DELETE Delete Role) and `role-builder/` (the grid), on DMS's section tree.

The same services and rules as the Admin panel's role builder, with
`app=AppCode.DMS`: only DMS's own permissions ON THE TREE (the held modules'
old codes cannot be given), View under every action, never beyond the
builder's own access, a name no other DMS role (or the Owner) has, built-ins
untouchable, delete refused while held, another organisation's role 404.
"""

from __future__ import annotations

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, a_dms_position
from core.accounts.models import User
from core.organizations.models import (
    ActivationCode,
    Invitation,
    Membership,
    Territory,
    TerritoryKind,
)
from core.organizations.selectors import invitable_roles
from core.organizations.services import grant_app_access, sign_up
from core.permissions.models import AppCode, Permission, Role, RolePermission
from core.permissions.selectors import role_catalogue

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

@pytest.fixture
def client() -> APIClient:
    return APIClient()


def found(name="Acme Water", email="owner@acme.test", code="CODE-ACME"):
    ActivationCode.objects.create(code=code)
    return sign_up(
        activation_code=code,
        organization_name=name,
        email=email,
        password="correct horse battery staple",
    )


def url(result, rest=""):
    return f"/api/v1/orgs/{result.organization.slug}/dms/settings/{rest}"


def as_owner(client, result):
    client.force_authenticate(user=result.user)
    return client


def person(result, role, email="asha@acme.test"):
    user = User.objects.create_user(email=email, password="x")
    membership = Membership.objects.create(user=user, organization=result.organization)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=role,
        territories=[
            Territory.objects.create(
                organization=result.organization, kind=TerritoryKind.DEALER, name=f"At {email}"
            )
        ],
    )
    return user


def role_holding(*codes, code="dms.test_role_admin"):
    """A made-up built-in DMS role holding exactly `codes`, for a non-owner."""
    role = Role.objects.create(
        code=code, name=code, app_id=AppCode.DMS, level="unit", summary="."
    )
    for permission in codes:
        RolePermission.objects.create(role=role, permission=Permission.objects.get(code=permission))
    return role


NEW = {
    "name": "Field Sales",
    "description": "Enquiries and quotes",
    "permissions": ["dms.enquiry.view", "dms.enquiry.create", "dms.quotation.view"],
}


def create(client, result, body=None):
    return as_owner(client, result).post(url(result, "roles/"), body or NEW, format="json")


class TestTheList:
    def test_the_built_ins_then_the_organisations_own(self, client):
        """DMS Owner is a real built-in role (2026-12-17), not the "Owner by
        rule" row it replaces. (The test database also keeps the eight old
        roles as test-only rows -- `conftest.legacy_dms_roles`.)"""
        result = found()
        create(client, result)

        rows = as_owner(client, result).get(url(result, "roles/")).json()
        names = [r["name"] for r in rows]

        assert "Owner" not in names
        assert {"DMS Owner", "DMS Admin"} <= set(names[:-1])
        assert names[-1] == "Field Sales"
        assert [r["built_in"] for r in rows] == [True] * (len(rows) - 1) + [False]
        assert next(r for r in rows if r["name"] == "DMS Owner")["users"] == 1
        assert rows[-1]["modified_by"]

    def test_users_counts_this_organisations_people_only(self, client):
        result = found()
        other = found(name="Other Co", email="owner@other.test", code="CODE-OTHER")
        person(result, Role.objects.get(code="dms.manager"))
        person(other, Role.objects.get(code="dms.manager"), email="b@other.test")

        rows = {r["name"]: r for r in as_owner(client, result).get(url(result, "roles/")).json()}

        assert rows["Manager"]["users"] == 1

    def test_needs_dms_role_view(self, client):
        result = found()
        client.force_authenticate(user=person(result, Role.objects.get(code="dms.manager")))

        assert client.get(url(result, "roles/")).status_code == 403


class TestTheBuilder:
    def test_draws_dmss_tree_and_none_of_the_held_modules(self, client):
        result = found()

        builder = as_owner(client, result).get(url(result, "role-builder/")).json()

        assert [m["code"] for m in builder["modules"]] == [
            "home",
            "items",
            "sales",
            # Purchase (`permissions/0044`, 2026-12-11): a role may carry `dms.purchase_order.*`.
            "purchase",
            # Services -> Assets (`permissions/0032`, 2026-12-01): a role may carry `dms.asset.*`.
            "services",
            "users_and_roles",
            # Security & Controls went to the Admin panel (`permissions/0048`).
            "masters",
        ]
        codes = {
            action["permission"]
            for module in builder["modules"]
            for row in module["rows"]
            for action in row["actions"]
        }
        assert "dms.enquiry.view" in codes
        assert not {c for c in codes if c.startswith(("dms.jobcard", "dms.ticket", "dms.manual"))}

    def test_copy_from_offers_the_built_ins_and_the_organisations_own_only(self, client):
        result = found()
        create(client, result)
        other = found(name="Other Co", email="owner@other.test", code="CODE-OTHER")
        create(client, other, {**NEW, "name": "Theirs"})

        templates = as_owner(client, result).get(url(result, "role-builder/")).json()["templates"]

        names = [t["name"] for t in templates]
        assert "DMS Admin" in names
        assert names[-1] == "Field Sales"
        assert "Theirs" not in names
        manager = next(t for t in templates if t["name"] == "Manager")
        # Only what is on DMS's tree: Manager's car-dealer codes are not offered,
        # nor the System administrator's Admin panel ones.
        assert not [c for c in manager["permissions"] if c.startswith("dms.jobcard")]
        for template in templates:
            assert all(c.startswith("dms.") for c in template["permissions"]), template["name"]


class TestNewRole:
    def test_makes_the_organisations_own_role(self, client):
        result = found()

        response = create(client, result)

        assert response.status_code == 201, response.content
        role = Role.objects.get(code=response.json()["code"])
        assert role.code.startswith("dms.custom_")
        assert role.organization_id == result.organization.id
        assert set(role.permissions.values_list("code", flat=True)) == set(NEW["permissions"])

    def test_cannot_give_a_held_modules_permission(self, client):
        result = found()

        response = create(client, result, {**NEW, "permissions": ["dms.jobcard.view"]})

        assert response.status_code == 422
        # Refused as not DMS's to give -- not merely as lacking a View.
        assert response.json()["errors"][0]["code"] == "invalid"

    def test_cannot_give_another_apps_permission(self, client):
        result = found()

        response = create(client, result, {**NEW, "permissions": ["admin.user.view"]})

        assert response.status_code == 422

    def test_every_action_needs_its_pages_view(self, client):
        result = found()

        response = create(client, result, {**NEW, "permissions": ["dms.enquiry.create"]})

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "needs_view"

    @pytest.mark.parametrize("name", ["Manager", "owner", "field sales"])
    def test_a_name_already_used_is_refused(self, client, name):
        result = found()
        create(client, result)

        response = create(client, result, {**NEW, "name": name})

        assert response.status_code == 409
        assert response.json()["code"] == "role_name_taken"

    def test_needs_dms_role_create(self, client):
        result = found()
        # Holding everything NEW gives, so only the missing `create` can refuse.
        holder = role_holding("dms.role.view", *NEW["permissions"])
        client.force_authenticate(user=person(result, holder))

        assert client.post(url(result, "roles/"), NEW, format="json").status_code == 403

    def test_never_beyond_the_builders_own_access(self, client):
        result = found()
        builder = role_holding("dms.role.view", "dms.role.create", "dms.enquiry.view")
        client.force_authenticate(user=person(result, builder))

        response = client.post(url(result, "roles/"), NEW, format="json")

        assert response.status_code == 403
        assert response.json()["code"] == "role_beyond_own_access"


class TestEditAndDelete:
    def test_edit_replaces_the_permissions(self, client):
        result = found()
        code = create(client, result).json()["code"]

        response = as_owner(client, result).put(
            url(result, f"roles/{code}/"),
            {**NEW, "name": "Field Sales Lead", "permissions": ["dms.customer.view"]},
            format="json",
        )

        assert response.status_code == 200, response.content
        role = Role.objects.get(code=code)
        assert role.name == "Field Sales Lead"
        assert list(role.permissions.values_list("code", flat=True)) == ["dms.customer.view"]

    @pytest.mark.parametrize("code", ["dms.manager", "owner"])
    def test_a_built_in_is_never_changed(self, client, code):
        result = found()

        edited = as_owner(client, result).put(url(result, f"roles/{code}/"), NEW, format="json")
        deleted = as_owner(client, result).delete(url(result, f"roles/{code}/"))

        assert (edited.status_code, deleted.status_code) == (409, 409)

    def test_another_organisations_role_is_not_found(self, client):
        result = found()
        other = found(name="Other Co", email="owner@other.test", code="CODE-OTHER")
        theirs = create(client, other).json()["code"]

        response = as_owner(client, result).delete(url(result, f"roles/{theirs}/"))

        assert response.status_code == 404

    def test_delete_is_refused_while_somebody_holds_it(self, client):
        result = found()
        code = create(client, result).json()["code"]
        person(result, Role.objects.get(code=code))

        response = as_owner(client, result).delete(url(result, f"roles/{code}/"))

        assert response.status_code == 409
        assert response.json()["code"] == "role_in_use"

    def test_and_while_a_pending_invitation_gives_it(self, client):
        result = found()
        code = create(client, result).json()["code"]
        invitation = Invitation.objects.create(
            organization=result.organization,
            email="pending@acme.test",
            token="token-pending",
            expires_at=timezone.now() + timezone.timedelta(days=7),
        )
        invitation.app_grants.create(app_id=AppCode.DMS, role=Role.objects.get(code=code))

        response = as_owner(client, result).delete(url(result, f"roles/{code}/"))

        assert response.status_code == 409
        # Named, not the database's generic refusal (PROTECT on the invitation).
        assert response.json()["code"] == "role_in_use"

    def test_delete_when_nobody_holds_it(self, client):
        result = found()
        code = create(client, result).json()["code"]

        response = as_owner(client, result).delete(url(result, f"roles/{code}/"))

        assert response.status_code == 204
        assert not Role.objects.filter(code=code).exists()


class TestGivingIt:
    def test_dms_add_user_offers_the_organisations_own_roles(self, client):
        result = found()
        other = found(name="Other Co", email="owner@other.test", code="CODE-OTHER")
        create(client, result)
        create(client, other, {**NEW, "name": "Theirs"})

        owner = Membership.objects.get(organization=result.organization, is_owner=True)
        names = [r.name for r in invitable_roles(result.organization, AppCode.DMS, owner)]

        assert "Field Sales" in names
        assert "Theirs" not in names

    def test_dms_add_user_gives_one(self, client):
        result = found()
        code = create(client, result).json()["code"]

        response = as_owner(client, result).post(
            url(result, "users/"),
            {
                "first_name": "Ravi",
                "last_name": "K",
                "email": "ravi@acme.test",
                "role": code,
                "position": a_dms_position(result.organization),
                # R2: the organisation's unshared role -- for somebody working there.
                "territory": str(Territory.objects.root_for(result.organization).pk),
            },
            format="json",
        )

        assert response.status_code == 201, response.content
        assert response.json()["role"]["code"] == code

    def test_the_admin_panels_pickers_offer_it_and_not_anothers(self, client):
        # Assign applications / Assign users / the app tile's Edit read the
        # role catalogue; `rolesFor()` offers every DMS role in it.
        result = found()
        other = found(name="Other Co", email="owner@other.test", code="CODE-OTHER")
        mine = create(client, result).json()["code"]
        theirs = create(client, other, {**NEW, "name": "Theirs"}).json()["code"]

        codes = {role.code for role in role_catalogue(result.organization.id)}

        assert mine in codes
        assert theirs not in codes
