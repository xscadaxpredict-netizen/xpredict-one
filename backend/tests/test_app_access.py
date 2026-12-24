"""
AN APP'S ADDRESSES ARE FOR THE PEOPLE WHO HOLD IT (the owner, 2026-12-24).

Until then SMS, Accounts, Inventory, Procurement and E-commerce -- whose own
permissions are not built -- answered ANY member of the organisation: somebody
who could only look at customers in DMS made and changed them through SMS, and
somebody holding no app at all made a bank account through Accounts. Now
`OrgScopedAPIView` reads which app an address belongs to and refuses whoever
has not been given it, before the view runs.
"""

from __future__ import annotations

import uuid

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import (
    TEST_TENANT_ALIAS,
    a_dms_position,
    add_dealer,
    also_give,
    an_app,
    joined,
    subscribe,
)
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.api.base import OrgScopedAPIView, app_of
from core.organizations.models import (
    ActivationCode,
    GrantStatus,
    Membership,
    Organization,
    Position,
    Territory,
)
from core.organizations.selectors import apps_open_to
from core.organizations.services import assign_to_territory, grant_app_access, sign_up
from core.permissions.models import AppCode, Permission, Role, RolePermission
from products.dms.sales.models import BankAccount, Customer
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

#: The apps with real pages that had no roles until `permissions/0055`.
WORKING_APPS = ["sms", "accounts", "inventory", "procurement", "ecommerce"]
#: One plain GET in every app beside DMS.
DASHBOARDS = {
    app: f"{app}/dashboard/" for app in [*WORKING_APPS, "hr", "administration", "mis", "rnd"]
}


def _routes(patterns, before=""):
    for pattern in patterns:
        route = before + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            yield from _routes(pattern.url_patterns, route)
        elif isinstance(pattern, URLPattern) and "org_slug>/" in route:
            yield route, getattr(pattern.callback, "view_class", None)


ORG_ROUTES = list(_routes(get_resolver().url_patterns))


class TestEveryAddressHasItsApp:
    def test_the_walk_finds_the_routes(self):
        assert len(ORG_ROUTES) > 250

    def test_no_product_is_mounted_under_a_word_that_is_not_its_app(self):
        """Such a product would be open to every member: `app_of()` answers None."""
        unguarded = {
            route.split("org_slug>/", 1)[1].split("/", 1)[0]
            for route, _ in ORG_ROUTES
            if app_of(route) is None
        }
        assert unguarded == {"admin", "provisioning"}

    def test_every_app_address_goes_through_the_check(self):
        """
        `OrgScopedAPIView` holds it. The exceptions are a customer's sign link,
        opened by somebody who is not a member of anything: its token is the key.
        """
        outside = {
            route.split("org_slug>/", 1)[1]
            for route, view in ORG_ROUTES
            if app_of(route) and not (view and issubclass(view, OrgScopedAPIView))
        }
        link = "sms/public/appointment-report/<uuid:token>/"
        assert outside == {
            link,
            f"{link}sign/",
            f"{link}files/technician-signature/",
            f"{link}files/photo/<uuid:photo_id>/",
        }


@pytest.fixture
def tenant():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def org():
    ActivationCode.objects.create(code="CODE-DOORS")
    result = sign_up(
        activation_code="CODE-DOORS",
        organization_name="Apex Water",
        email="owner@apex.test",
        password="correct horse battery staple",
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    organization = Organization.objects.get(pk=result.organization.pk)
    subscribe(organization, *[app for app in AppCode.values if app not in ("admin", "crm")])
    organization.dealer = add_dealer(organization=organization, name="Delhi Motors")
    return organization


def a_viewer(org) -> Membership:
    """Holds DMS and may only LOOK at customers there."""
    role = Role.objects.create(
        app_id=AppCode.DMS, code=f"dms.t_{uuid.uuid4().hex[:8]}", name="Viewer", level="unit"
    )
    RolePermission.objects.create(
        role=role, permission=Permission.objects.get(code="dms.customer.view")
    )
    membership = joined(org, f"{uuid.uuid4().hex[:8]}@apex.test")
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=role,
        territories=[org.dealer],
        position=Position.objects.get(pk=a_dms_position(org)),
    )
    return Membership.objects.get(pk=membership.pk)


def signed_in(person) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=getattr(person, "user", person))
    return client


def at(org, tail):
    return f"/api/v1/orgs/{org.slug}/{tail}"


def refused(response, app) -> None:
    assert response.status_code == 403, response.content
    body = response.json()
    assert body["code"] == "app_not_held"
    assert body["detail"] == f"You have not been given {AppCode(app).label}."


class TestSomebodyWithoutTheApp:
    @pytest.mark.parametrize("app", sorted(DASHBOARDS))
    def test_is_refused_whatever_else_they_hold(self, org, app):
        refused(signed_in(a_viewer(org)).get(at(org, DASHBOARDS[app])), app)

    def test_cannot_make_or_change_a_customer_through_sms(self, org, tenant):
        viewer = a_viewer(org)
        mine = Customer.objects.create(
            territory_id=org.dealer.pk, name="Narang", created_by_user_id=viewer.user_id
        )
        client = signed_in(viewer)

        made = client.post(at(org, "sms/customers/directory/"), {"name": "New"}, format="json")
        changed = client.patch(
            at(org, f"sms/customers/{mine.pk}/"), {"name": "Changed"}, format="json"
        )

        refused(made, "sms")
        refused(changed, "sms")
        assert [c.name for c in Customer.objects.all()] == ["Narang"]

    def test_cannot_make_a_bank_account_through_accounts(self, org, tenant):
        bank = {"bank_name": "HDFC", "account_no": "123456789", "ifsc_code": "HDFC0001234"}
        refused(
            signed_in(a_viewer(org)).post(at(org, "accounts/banks/"), bank, format="json"),
            "accounts",
        )
        assert not BankAccount.all_territories.exists()

    def test_with_no_app_at_all_every_app_refuses(self, org):
        client = signed_in(joined(org, "new@apex.test"))
        # DMS Tools asks no permission of its own, so only this check stands there.
        refused(client.get(at(org, "dms/tools/ec-calculations/")), "dms")
        for app, tail in DASHBOARDS.items():
            refused(client.get(at(org, tail)), app)

    def test_a_stranger_still_gets_not_found(self, org):
        """404 first: being refused an app would say the organisation exists."""
        stranger = User.objects.create_user(email="stranger@else.test", password="x" * 20)
        assert signed_in(stranger).get(at(org, "sms/dashboard/")).status_code == 404


class TestSomebodyHoldingTheApp:
    @pytest.mark.parametrize("app", WORKING_APPS)
    def test_is_let_in(self, org, app):
        viewer = a_viewer(org)
        also_give(viewer, app)
        assert signed_in(viewer).get(at(org, DASHBOARDS[app])).status_code == 200

    def test_one_app_does_not_open_another(self, org):
        viewer = a_viewer(org)
        also_give(viewer, "accounts")
        refused(signed_in(viewer).get(at(org, "inventory/dashboard/")), "inventory")

    def test_not_once_it_is_switched_off_for_them(self, org):
        viewer = a_viewer(org)
        grant = also_give(viewer, "sms")
        type(grant).objects.filter(pk=grant.pk).update(status=GrantStatus.DISABLED)
        refused(signed_in(viewer).get(at(org, "sms/dashboard/")), "sms")

    def test_not_once_the_organisation_stops_buying_it(self, org):
        viewer = a_viewer(org)
        also_give(viewer, "sms")
        AppSubscription.objects.filter(organization=org, app_id="sms").update(
            status=SubscriptionStatus.CANCELLED
        )
        refused(signed_in(viewer).get(at(org, "sms/dashboard/")), "sms")


class TestTheOwner:
    def test_is_let_into_every_app_the_organisation_has(self, org):
        client = signed_in(User.objects.get(email="owner@apex.test"))
        for tail in DASHBOARDS.values():
            assert client.get(at(org, tail)).status_code == 200, tail

    def test_not_into_one_it_has_not_bought(self, org):
        AppSubscription.objects.filter(organization=org, app_id="hr").delete()
        owner = User.objects.get(email="owner@apex.test")
        refused(signed_in(owner).get(at(org, DASHBOARDS["hr"])), "hr")


def test_the_launcher_and_the_addresses_agree(org):
    """One rule: what `/me` calls accessible is what the addresses open."""
    viewer = a_viewer(org)
    also_give(viewer, "sms")
    fresh = Membership.objects.get(pk=viewer.pk)

    body = signed_in(viewer).get("/api/v1/me/").json()

    shown = {app["key"] for app in body["memberships"][0]["apps"] if app["accessible"]}
    assert shown == set(apps_open_to(fresh)) == {"dms", "sms"}


def test_the_admin_panel_is_not_asked_for_as_an_app(org):
    """It is never given as one: each of its addresses names its permission."""
    admin = joined(org, "admin@apex.test")
    grant_app_access(
        membership=admin,
        app=AppCode.ADMIN,
        role=Role.objects.get(code="admin.org_admin"),
        territories=[Territory.objects.root_for(org)],
    )
    client = signed_in(admin)
    assert client.get(at(org, "admin/users/")).status_code == 200
    refused(client.get(at(org, "administration/dashboard/")), "administration")


def test_a_sign_link_needs_no_app(org):
    """A customer opens it signed in to nothing; a bad link is simply not found."""
    link = at(org, f"sms/public/appointment-report/{uuid.uuid4()}/")
    assert APIClient().get(link).status_code == 404


class TestTheAdminRoles:
    """`permissions/0055` (SMS Owner: `0056`): without a role none could be given (Q146)."""

    def test_each_working_app_has_one(self):
        rows = Role.objects.filter(app_id__in=WORKING_APPS).values_list("app_id", "code", "name")
        assert sorted(rows) == [
            ("accounts", "accounts.admin", "Accounts Admin"),
            ("ecommerce", "ecommerce.admin", "E-commerce Admin"),
            ("inventory", "inventory.admin", "Inventory Admin"),
            ("procurement", "procurement.admin", "Procurement Admin"),
            ("sms", "sms.admin", "SMS Admin"),
            ("sms", "sms.owner", "SMS Owner"),
        ]

    @pytest.mark.parametrize("app", WORKING_APPS)
    def test_can_be_given_from_a_territory(self, org, app):
        """As the owner does: Territory Management, the dealer's People tab."""
        also_give(a_viewer(org), app)  # switches the app on at the dealer
        person = joined(org, "tech@apex.test")

        assign_to_territory(
            actor=Membership.objects.get(organization=org, is_owner=True),
            organization=org,
            territory=org.dealer,
            person_ids=[person.pk],
            apps=[an_app(org, app=app, role=f"{app}.admin")],
        )

        assert signed_in(person).get(at(org, DASHBOARDS[app])).status_code == 200


def test_an_address_is_read_the_same_whichever_way_the_slug_is_declared():
    for slug in ("<slug:org_slug>", "<str:org_slug>"):
        assert app_of(f"api/v1/orgs/{slug}/sms/assets/") == "sms"
        assert app_of(f"api/v1/orgs/{slug}/admin/users/") is None
        assert app_of(f"api/v1/orgs/{slug}/provisioning/") is None
    assert app_of("api/v1/me/") is None
