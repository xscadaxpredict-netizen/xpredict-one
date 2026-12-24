"""
C72 piece 4 for Sales -- WHOSE RECORDS YOU SEE (the owner, 2026-11-27/28; C77).

A record is seen when it passes BOTH walls:

- the TERRITORY wall (C76, unchanged): filed inside your places;
- the PEOPLE test (this file): it is yours, or somebody's below your position
  on DMS's reporting chart -- or a peer's, when your position shares records
  with peers. The owner sees everything.

Whose a record is: an enquiry is its creator's AND its assignee's; a customer
is its creator's; a quote and an order are their enquiry's (a rep keeps
seeing the quote their manager wrote on the rep's enquiry).

The chart every test here builds, one organisation, one dealership:

    Owner (the owner, by rule)
    └── Sales Manager            -- Meera
        ├── Sales Lead           -- Lata
        │   └── Sales Executive  -- Ravi, Sunil
        └── Service Manager      -- Kiran (a peer branch of the chart)
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_GSTIN, TEST_TENANT_ALIAS, a_customer, code_for
from core.accounts.models import User
from core.organizations.models import (
    ActivationCode,
    GrantStatus,
    Membership,
    MembershipAppAccess,
    Organization,
    Position,
    TerritoryKind,
)
from core.organizations.selectors import GRANTS_PREFETCH, resolve_visible_people
from core.organizations.services import add_position, add_territory, grant_app_access, sign_up
from core.permissions.models import AppCode, Role
from products.accounts.receivables import selectors as receivable_selectors
from products.accounts.receivables import services as receivable_services
from products.dms.sales.models import Enquiry, Quotation
from products.shared.models import Customer
from shared.base_models import (
    NOT_SET,
    PeopleScopeMissingError,
    people_scope,
    territory_scope,
    visible_people,
)
from shared.exceptions import NotFoundError

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

PASSWORD = "correct horse battery staple"


def found(code="CODE-PEOPLE", name="Apex Motors", email="owner@apex.test", *, tenant=True):
    ActivationCode.objects.create(code=code)
    result = sign_up(activation_code=code, organization_name=name, email=email, password=PASSWORD)
    if tenant:
        # The suite's one declared tenant database, so DMS endpoints can run.
        Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    return result


def dealer(organization, name):
    return add_territory(
        organization=organization,
        kind=TerritoryKind.DEALER,
        name=name,
        gstin=TEST_GSTIN,
        code=code_for(name),
    )


def chart(organization, *, executives_share=False):
    manager = add_position(organization=organization, name="Sales Manager")
    lead = add_position(organization=organization, name="Sales Lead", reports_to_id=manager.pk)
    executive = add_position(
        organization=organization,
        name="Sales Executive",
        reports_to_id=lead.pk,
        share_with_peers=executives_share,
    )
    service = add_position(
        organization=organization, name="Service Manager", reports_to_id=manager.pk
    )
    return SimpleNamespace(manager=manager, lead=lead, executive=executive, service=service)


def person(organization, email, place, position, role="dms.manager") -> Membership:
    user = User.objects.create_user(email=email, password=PASSWORD)
    membership = Membership.objects.create(user=user, organization=organization)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(code=role),
        territories=[place],
        position=position,
    )
    return fresh(membership)


def fresh(membership) -> Membership:
    return Membership.objects.prefetch_related(*GRANTS_PREFETCH).get(pk=membership.pk)


@pytest.fixture
def tenant_db():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        yield
    finally:
        current_tenant_db.reset(token)


def world(*, executives_share=False, code="CODE-PEOPLE", domain="apex.test", tenant=True):
    result = found(code=code, name=f"Apex {domain}", email=f"owner@{domain}", tenant=tenant)
    org = result.organization
    delhi = dealer(org, "Delhi Motors")
    c = chart(org, executives_share=executives_share)
    return SimpleNamespace(
        org=org,
        owner=fresh(Membership.objects.get(organization=org, is_owner=True)),
        delhi=delhi,
        chart=c,
        meera=person(org, f"meera@{domain}", delhi, c.manager),
        lata=person(org, f"lata@{domain}", delhi, c.lead),
        ravi=person(org, f"ravi@{domain}", delhi, c.executive, "dms.sales_representative"),
        sunil=person(org, f"sunil@{domain}", delhi, c.executive, "dms.sales_representative"),
        kiran=person(org, f"kiran@{domain}", delhi, c.service),
    )


def enquiry_by(w, membership, *, place=None, assigned_to=None) -> Enquiry:
    place = place or w.delhi
    with territory_scope(None), people_scope(None):
        return Enquiry.objects.create(
            enquiry_no=f"ENQ/TEST/{uuid.uuid4().hex[:12]}",
            territory_id=place.pk,
            customer=a_customer(place.pk),
            created_by_user_id=membership.user_id,
            assigned_to_user_id=assigned_to.user_id if assigned_to else None,
        )


def quote_on(enquiry, by, *, commission=Decimal("0")) -> Quotation:
    with territory_scope(None), people_scope(None):
        return Quotation.objects.create(
            enquiry=enquiry,
            title="RO plant",
            quote_no=f"QT/TEST/{uuid.uuid4().hex[:12]}",
            created_by_user_id=by.user_id,
            commission_amount=commission,
        )


def client_for(membership) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=membership.user)
    return client


def enquiry_ids(w, membership) -> set[str]:
    response = client_for(membership).get(f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/")
    assert response.status_code == 200, response.content
    return {row["id"] for row in response.json()}


# ---------------------------------------------------------------------------
# Whose records: `resolve_visible_people()`.
# ---------------------------------------------------------------------------


class TestWhoseRecords:
    def test_the_owner_sees_everybodys(self, tenant_db):
        w = world()
        assert resolve_visible_people(w.owner, AppCode.DMS) is None

    def test_an_app_with_no_chart_is_not_filtered_by_people(self, tenant_db):
        w = world()
        assert resolve_visible_people(w.ravi, AppCode.CRM) is None

    def test_an_executive_sees_only_their_own(self, tenant_db):
        w = world()
        assert resolve_visible_people(w.ravi, AppCode.DMS) == {w.ravi.user_id}

    def test_a_manager_sees_the_whole_subtree_below_them(self, tenant_db):
        w = world()
        assert resolve_visible_people(w.meera, AppCode.DMS) == {
            w.meera.user_id,
            w.lata.user_id,
            w.ravi.user_id,
            w.sunil.user_id,
            w.kiran.user_id,
        }

    def test_a_lead_sees_their_branch_and_not_a_sibling_branch(self, tenant_db):
        w = world()
        assert resolve_visible_people(w.lata, AppCode.DMS) == {
            w.lata.user_id,
            w.ravi.user_id,
            w.sunil.user_id,
        }

    def test_peers_see_each_other_only_when_the_position_shares(self, tenant_db):
        w = world(executives_share=True)
        assert resolve_visible_people(w.ravi, AppCode.DMS) == {w.ravi.user_id, w.sunil.user_id}
        # Sharing never reaches UP the chart.
        assert w.lata.user_id not in resolve_visible_people(w.ravi, AppCode.DMS)

    def test_a_disabled_grant_sees_nothing(self, tenant_db):
        w = world()
        MembershipAppAccess.objects.filter(membership=w.lata, app_id=AppCode.DMS).update(
            status=GrantStatus.DISABLED
        )
        assert resolve_visible_people(fresh(w.lata), AppCode.DMS) == frozenset()

    def test_a_deactivated_reps_records_stay_their_managers(self, tenant_db):
        # Who is on the chart is who holds a grant there, switched on or not.
        w = world()
        MembershipAppAccess.objects.filter(membership=w.ravi, app_id=AppCode.DMS).update(
            status=GrantStatus.DISABLED
        )
        assert w.ravi.user_id in resolve_visible_people(w.lata, AppCode.DMS)

    def test_moving_a_position_changes_who_sees_on_the_next_call(self, tenant_db):
        w = world()
        Position.objects.move(w.chart.executive, w.chart.service, "last-child")
        assert w.ravi.user_id not in resolve_visible_people(w.lata, AppCode.DMS)
        assert w.ravi.user_id in resolve_visible_people(w.kiran, AppCode.DMS)

    def test_another_organisations_chart_never_counts(self, tenant_db):
        w = world()
        # Its chart only: one tenant database is declared for the suite.
        other = world(code="CODE-OTHER", domain="other.test", tenant=False)
        assert not {
            other.ravi.user_id,
            other.sunil.user_id,
            other.lata.user_id,
            other.kiran.user_id,
        } & resolve_visible_people(w.meera, AppCode.DMS)


# ---------------------------------------------------------------------------
# Enquiries, quotes and orders, through the API.
# ---------------------------------------------------------------------------


class TestEnquiries:
    def test_an_executive_sees_their_own_and_not_a_peers(self, tenant_db):
        w = world()
        ravis, sunils = enquiry_by(w, w.ravi), enquiry_by(w, w.sunil)

        seen = enquiry_ids(w, w.ravi)

        assert str(ravis.pk) in seen
        assert str(sunils.pk) not in seen

    def test_a_peers_enquiry_is_not_found_never_forbidden(self, tenant_db):
        w = world()
        sunils = enquiry_by(w, w.sunil)

        url = f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/{sunils.pk}/"
        read = client_for(w.ravi).get(url)
        changed = client_for(w.ravi).patch(url, {"remarks": "Mine now"}, format="json")

        assert (read.status_code, changed.status_code) == (404, 404)

    def test_peers_who_share_see_each_others(self, tenant_db):
        w = world(executives_share=True)
        sunils = enquiry_by(w, w.sunil)

        assert str(sunils.pk) in enquiry_ids(w, w.ravi)

    def test_everybody_above_sees_them_and_a_sibling_branch_does_not(self, tenant_db):
        w = world()
        ravis = str(enquiry_by(w, w.ravi).pk)

        assert ravis in enquiry_ids(w, w.lata)
        assert ravis in enquiry_ids(w, w.meera)
        assert ravis not in enquiry_ids(w, w.kiran)

    def test_nobody_below_sees_a_managers_enquiry(self, tenant_db):
        w = world()
        meeras = str(enquiry_by(w, w.meera).pk)

        assert meeras not in enquiry_ids(w, w.lata)
        assert meeras not in enquiry_ids(w, w.ravi)

    def test_the_owner_sees_every_enquiry(self, tenant_db):
        w = world()
        made = {str(enquiry_by(w, m).pk) for m in (w.meera, w.ravi, w.kiran)}

        assert made <= enquiry_ids(w, w.owner)

    def test_the_assignee_and_those_above_them_see_it(self, tenant_db):
        # Kiran's enquiry, assigned to Ravi: Ravi and Lata (above Ravi) see it,
        # Sunil does not (C77: "above any of them").
        w = world()
        enquiry = str(enquiry_by(w, w.kiran, assigned_to=w.ravi).pk)

        assert enquiry in enquiry_ids(w, w.ravi)
        assert enquiry in enquiry_ids(w, w.lata)
        assert enquiry not in enquiry_ids(w, w.sunil)

    def test_the_territory_wall_still_holds_for_somebody_below(self, tenant_db):
        # Ravi's enquiry at another dealership, where Lata is not placed: below
        # her on the chart, outside her territory -- both walls, AND.
        w = world()
        jaipur = dealer(w.org, "Jaipur Auto")
        grant_app_access(
            membership=w.ravi,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.sales_representative"),
            territories=[jaipur],
        )
        at_jaipur = str(enquiry_by(w, w.ravi, place=jaipur).pk)

        assert at_jaipur in enquiry_ids(w, w.ravi)
        assert at_jaipur not in enquiry_ids(w, w.lata)

    def test_a_quote_follows_its_enquiry_not_its_writer(self, tenant_db):
        # Meera writes the quote on Ravi's enquiry: Ravi sees it, Sunil does not.
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.meera)

        def quotes_seen(membership):
            response = client_for(membership).get(
                f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/"
            )
            return {q["id"] for row in response.json() for q in row["quotes"]}

        assert str(quote.pk) in quotes_seen(w.ravi)
        assert str(quote.pk) not in quotes_seen(w.sunil)


class TestCommissions:
    """The Commissions screen and its payout read quotes directly, not through the list."""

    def test_the_list_shows_only_quotes_on_visible_enquiries(self, tenant_db):
        w = world()
        ravis = quote_on(enquiry_by(w, w.ravi), w.ravi, commission=Decimal("500"))
        sunils = quote_on(enquiry_by(w, w.sunil), w.sunil, commission=Decimal("500"))

        with territory_scope(None), people_scope(frozenset({w.ravi.user_id})):
            listed = {row["reference_id"] for row in receivable_selectors.list_agent_commissions()}

        assert str(ravis.pk) in listed
        assert str(sunils.pk) not in listed

    def test_a_payout_on_a_hidden_quote_is_not_found(self, tenant_db):
        w = world()
        sunils = quote_on(enquiry_by(w, w.sunil), w.sunil, commission=Decimal("500"))

        with territory_scope(None), people_scope(frozenset({w.ravi.user_id})):
            with pytest.raises(NotFoundError):
                receivable_services.record_commission_payment(
                    quote_id=sunils.pk, payment_ref="UTR-1", actor_user_id=w.ravi.user_id
                )


# ---------------------------------------------------------------------------
# Customers.
# ---------------------------------------------------------------------------


class TestCustomers:
    def base(self, w):
        return f"/api/v1/orgs/{w.org.slug}/dms/sales"

    def add(self, w, membership, name):
        response = client_for(membership).post(
            f"{self.base(w)}/customers/directory/", {"name": name}, format="json"
        )
        assert response.status_code == 201, response.content
        return response.json()

    def directory(self, w, membership):
        response = client_for(membership).get(f"{self.base(w)}/customers/directory/")
        assert response.status_code == 200, response.content
        return {row["name"]: row for row in response.json()}

    def test_a_customer_is_its_creators_and_those_above(self, tenant_db):
        w = world()
        self.add(w, w.ravi, "Acme Foods")
        self.add(w, w.sunil, "Blue Hotels")

        assert set(self.directory(w, w.ravi)) == {"Acme Foods"}
        assert set(self.directory(w, w.lata)) == {"Acme Foods", "Blue Hotels"}
        assert set(self.directory(w, w.kiran)) == set()

    def test_the_picker_offers_only_visible_customers(self, tenant_db):
        w = world()
        self.add(w, w.ravi, "Acme Foods")
        self.add(w, w.sunil, "Blue Hotels")

        picked = client_for(w.ravi).get(f"{self.base(w)}/customers/").json()

        assert [c["name"] for c in picked] == ["Acme Foods"]

    def test_a_hidden_customer_is_not_found(self, tenant_db):
        w = world()
        sunils = self.add(w, w.sunil, "Blue Hotels")

        response = client_for(w.ravi).get(f"{self.base(w)}/customers/{sunils['id']}/")

        assert response.status_code == 404

    def test_the_counts_leave_out_enquiries_the_person_cannot_see(self, tenant_db):
        # Meera raises an enquiry for Ravi's customer: Ravi still sees his
        # customer, but not her enquiry -- so it is not counted for him.
        w = world()
        acme = self.add(w, w.ravi, "Acme Foods")
        made = client_for(w.meera).post(
            f"{self.base(w)}/enquiries/", {"customer_id": acme["id"]}, format="json"
        )
        assert made.status_code == 201, made.content

        assert self.directory(w, w.ravi)["Acme Foods"]["enquiry_count"] == 0
        assert self.directory(w, w.meera)["Acme Foods"]["enquiry_count"] == 1

    def test_a_colleagues_name_is_still_taken_in_the_territory(self, tenant_db):
        # One customer per name per territory (the owner, 2026-11-28), hidden
        # or not: refused, naming nothing but the name Sunil typed.
        w = world()
        self.add(w, w.ravi, "Acme Foods")

        response = client_for(w.sunil).post(
            f"{self.base(w)}/customers/directory/", {"name": "acme foods"}, format="json"
        )

        assert response.status_code == 409
        assert response.json()["code"] == "customer_name_taken"

    def test_and_typing_it_on_an_enquiry_is_refused_too(self, tenant_db):
        w = world()
        self.add(w, w.ravi, "Acme Foods")

        response = client_for(w.sunil).post(
            f"{self.base(w)}/enquiries/", {"customer_name": "Acme Foods"}, format="json"
        )

        assert response.status_code == 409
        assert response.json()["code"] == "customer_name_taken"
        with territory_scope(None), people_scope(None):
            assert Customer.objects.filter(name__iexact="Acme Foods").count() == 1


# ---------------------------------------------------------------------------
# Fails closed, and never leaks between requests.
# ---------------------------------------------------------------------------


class TestTheScope:
    def test_nobody_deciding_refuses(self, tenant_db):
        with territory_scope(None):
            with pytest.raises(PeopleScopeMissingError):
                list(Enquiry.objects.all())
            with pytest.raises(PeopleScopeMissingError):
                list(Customer.objects.all())

    def test_all_territories_skips_both_walls(self, tenant_db):
        w = world()
        enquiry_by(w, w.ravi)
        assert Enquiry.all_territories.count() == 1

    def test_an_empty_set_is_nobodys(self, tenant_db):
        w = world()
        enquiry_by(w, w.ravi)
        with territory_scope(None), people_scope(frozenset()):
            assert not Enquiry.objects.exists()

    def test_a_request_leaves_nothing_behind(self, tenant_db):
        w = world()
        enquiry_ids(w, w.ravi)
        assert visible_people.get() is NOT_SET

    def test_a_scope_is_put_back_after_an_error(self, tenant_db):
        with pytest.raises(RuntimeError), people_scope(None):
            raise RuntimeError
        assert visible_people.get() is NOT_SET
