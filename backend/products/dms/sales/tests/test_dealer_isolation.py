from __future__ import annotations

import uuid

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_customer
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import (
    Membership,
    MembershipStatus,
    Organization,
    OrganizationStatus,
    Position,
    Territory,
)
from core.organizations.services import add_position, grant_app_access
from core.permissions.models import AppCode, Role
from products.dms.sales import selectors
from products.dms.sales.models import Enquiry
from shared.base_models import allowed_territories, people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def create_test_org(slug="test-dealers-org") -> Organization:
    org = Organization.objects.create(
        name="Test Dealers Org",
        slug=slug,
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    AppSubscription.objects.create(
        organization=org,
        app_id=AppCode.DMS,
        status=SubscriptionStatus.ACTIVE,
    )
    return org


def _position(org, name):
    """
    Sales Manager, with Sales Executive under it (C72 piece 4): made on first
    use. Everybody here is a Sales Executive unless told; a manager sees the
    executives' records, an executive only their own (peers do not share).
    """
    chart = Position.objects.of(org, AppCode.DMS)
    if not chart.filter(name="Sales Manager").exists():
        manager = add_position(organization=org, name="Sales Manager")
        add_position(organization=org, name="Sales Executive", reports_to_id=manager.pk)
    return chart.get(name=name)


def create_dealer_user(
    org, unit, email, role_code="dms.sales_representative", position="Sales Executive"
):
    user = User.objects.create_user(email=email, password="password123")
    membership = Membership.objects.create(
        user=user, organization=org, status=MembershipStatus.ACTIVE
    )
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(app_id=AppCode.DMS, code=role_code),
        territories=[unit],
        position=_position(org, position),
    )
    return user, membership


class TestDealerAndColleagueIsolation:
    def test_enquiry_selectors_dealer_scoping(self):
        """allowed_territories filters enquiries by dealership."""
        dealer_a = uuid.uuid4()
        dealer_b = uuid.uuid4()
        user_a1 = uuid.uuid4()
        user_b1 = uuid.uuid4()

        # Switch context to tenant db
        token_db = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            # Built at both dealerships, so said on purpose: every dealership.
            with territory_scope(None), people_scope(None):
                enq_a = Enquiry.objects.create(
                    territory_id=dealer_a,
                    enquiry_no="ENQ/T1/26-27/0001",
                    customer=a_customer(dealer_a),
                    created_by_user_id=user_a1,
                )
                enq_b = Enquiry.objects.create(
                    territory_id=dealer_b,
                    enquiry_no="ENQ/T2/26-27/0001",
                    customer=a_customer(dealer_b),
                    created_by_user_id=user_b1,
                )

            # 1. When allowed_territories is scoped to Dealer A
            token_units = allowed_territories.set(frozenset({dealer_a}))
            try:
                with people_scope(None):  # The territory wall alone, here.
                    enquiries_a = list(selectors.list_enquiries())
                enquiry_ids_a = [e.id for e in enquiries_a]
                assert enq_a.id in enquiry_ids_a
                assert enq_b.id not in enquiry_ids_a
            finally:
                allowed_territories.reset(token_units)

            # 2. When allowed_territories is scoped to Dealer B
            token_units_b = allowed_territories.set(frozenset({dealer_b}))
            try:
                with people_scope(None):
                    enquiries_b = list(selectors.list_enquiries())
                enquiry_ids_b = [e.id for e in enquiries_b]
                assert enq_b.id in enquiry_ids_b
                assert enq_a.id not in enquiry_ids_b
            finally:
                allowed_territories.reset(token_units_b)

        finally:
            current_tenant_db.reset(token_db)

    def test_colleague_privacy_within_same_dealer(self):
        """
        THE PEOPLE TEST (C72 piece 4): a rep sees the enquiries they created;
        whoever sees both reps' people -- their manager -- sees both.
        """
        dealer_a = uuid.uuid4()
        user_rep1 = uuid.uuid4()
        user_rep2 = uuid.uuid4()

        token_db = current_tenant_db.set(TEST_TENANT_ALIAS)
        token_units = allowed_territories.set(frozenset({dealer_a}))
        try:
            with people_scope(None):  # Built for both reps, on purpose.
                enq1 = Enquiry.objects.create(
                    territory_id=dealer_a,
                    enquiry_no="ENQ/T3/26-27/0001",
                    customer=a_customer(dealer_a),
                    created_by_user_id=user_rep1,
                )
                enq2 = Enquiry.objects.create(
                    territory_id=dealer_a,
                    enquiry_no="ENQ/T4/26-27/0002",
                    customer=a_customer(dealer_a),
                    created_by_user_id=user_rep2,
                )

            with people_scope(frozenset({user_rep1})):
                rep1_ids = [e.id for e in selectors.list_enquiries()]
                assert enq1.id in rep1_ids
                assert enq2.id not in rep1_ids
                # Rep 2's lead is "not found" for rep 1 (the view 404s).
                assert selectors.get_enquiry(enquiry_id=enq2.id) is None
                assert selectors.get_enquiry(enquiry_id=enq1.id) is not None

            with people_scope(frozenset({user_rep2})):
                rep2_ids = [e.id for e in selectors.list_enquiries()]
                assert enq2.id in rep2_ids
                assert enq1.id not in rep2_ids

            # Their manager: themselves and both reps below them.
            with people_scope(frozenset({uuid.uuid4(), user_rep1, user_rep2})):
                mgr_ids = [e.id for e in selectors.list_enquiries()]
                assert enq1.id in mgr_ids
                assert enq2.id in mgr_ids

        finally:
            allowed_territories.reset(token_units)
            current_tenant_db.reset(token_db)

    def test_api_dealer_and_colleague_isolation(self):
        """API endpoints enforce dealer isolation, colleague privacy, and permissions."""
        client = APIClient()
        org = create_test_org("dms-isolation-org")
        unit_a = Territory.objects.create(organization=org, name="Unit A", code="UNITA")
        unit_b = Territory.objects.create(organization=org, name="Unit B", code="UNITB")

        user_rep1, _ = create_dealer_user(
            org,
            unit_a,
            "rep1@unit-a.test",
            "dms.sales_representative",
        )
        user_rep2, _ = create_dealer_user(
            org,
            unit_a,
            "rep2@unit-a.test",
            "dms.sales_representative",
        )
        user_mgr, _ = create_dealer_user(
            org, unit_a, "mgr@unit-a.test", "dms.manager", position="Sales Manager"
        )
        user_rep_b, _ = create_dealer_user(
            org,
            unit_b,
            "rep@unit-b.test",
            "dms.sales_representative",
        )
        user_tech, _ = create_dealer_user(org, unit_a, "tech@unit-a.test", "dms.technician")

        url = f"/api/v1/orgs/{org.slug}/dms/sales/enquiries/"

        # 1. Rep 1 creates an enquiry at Unit A
        client.force_authenticate(user=user_rep1)
        resp1 = client.post(
            url,
            {
                "customer_name": "Customer One",
                "phone": "9999999991",
                "priority": "HIGH",
            },
            format="json",
        )
        assert resp1.status_code == status.HTTP_201_CREATED, resp1.data
        enq1_id = resp1.data["id"]

        # 2. Rep 2 creates an enquiry at Unit A
        client.force_authenticate(user=user_rep2)
        resp2 = client.post(
            url,
            {
                "customer_name": "Customer Two",
                "phone": "9999999992",
                "priority": "LOW",
            },
            format="json",
        )
        assert resp2.status_code == status.HTTP_201_CREATED, resp2.data
        enq2_id = resp2.data["id"]

        # 3. DEALER ISOLATION: Rep B (Unit B) lists enquiries -> sees NOTHING
        client.force_authenticate(user=user_rep_b)
        resp_b = client.get(url)
        assert resp_b.status_code == status.HTTP_200_OK
        ids_b = [e["id"] for e in resp_b.data]
        assert enq1_id not in ids_b
        assert enq2_id not in ids_b

        # Rep B tries to fetch Rep A's enquiry by ID -> 404
        resp_b_detail = client.get(f"{url}{enq1_id}/")
        assert resp_b_detail.status_code == status.HTTP_404_NOT_FOUND

        # 4. COLLEAGUE PRIVACY: Rep 1 lists enquiries -> sees ONLY their own enquiry
        client.force_authenticate(user=user_rep1)
        resp_rep1_list = client.get(url)
        assert resp_rep1_list.status_code == status.HTTP_200_OK
        ids_rep1 = [e["id"] for e in resp_rep1_list.data]
        assert enq1_id in ids_rep1
        assert enq2_id not in ids_rep1

        # Rep 1 tries to GET Rep 2's enquiry -> 404
        resp_rep1_get_other = client.get(f"{url}{enq2_id}/")
        assert resp_rep1_get_other.status_code == status.HTTP_404_NOT_FOUND

        # Rep 1 tries to PATCH Rep 2's enquiry -> 404
        resp_rep1_patch_other = client.patch(
            f"{url}{enq2_id}/",
            {"priority": "URGENT"},
            format="json",
        )
        assert resp_rep1_patch_other.status_code == status.HTTP_404_NOT_FOUND

        # 5. MANAGER VISIBILITY: Manager at Unit A sees BOTH enquiries
        client.force_authenticate(user=user_mgr)
        resp_mgr_list = client.get(url)
        assert resp_mgr_list.status_code == status.HTTP_200_OK
        ids_mgr = [e["id"] for e in resp_mgr_list.data]
        assert enq1_id in ids_mgr
        assert enq2_id in ids_mgr

        # 6. PERMISSION ENFORCEMENT: Technician has no dms.enquiry.create -> 403 Forbidden
        client.force_authenticate(user=user_tech)
        resp_tech_post = client.post(
            url,
            {
                "customer_name": "Intruder Enquiry",
                "phone": "0000000000",
            },
            format="json",
        )
        assert resp_tech_post.status_code == status.HTTP_403_FORBIDDEN


    def test_a_manager_at_another_dealer_cannot_see_this_one(self):
        """
        THE ONLY TEST HERE THAT FAILS WHEN DEALER SCOPING IS REMOVED, and it
        exists because a revert showed the other three do not.

        The two selector tests above set `allowed_territories` by hand and never
        reach a view, so they exercise `TerritoryScopedManager` rather than the
        wiring in `TenantAPIView.initial()` that was the actual bug. And
        `test_api_dealer_and_colleague_isolation` does go through the API, but
        its reader is a REP at the other dealership -- colleague privacy hides
        other people's enquiries from a rep whether or not dealer scoping runs,
        so the assertion holds for the wrong reason.

        A MANAGER is the reader colleague privacy does not filter for. Dealer
        scoping is then the only thing left that can hide another dealership's
        work, which makes this the one assertion that moves when it is removed.
        """
        org = create_test_org("dms-manager-cross-dealer-org")
        unit_a = Territory.objects.create(organization=org, name="Unit A", code="UNITA")
        unit_b = Territory.objects.create(organization=org, name="Unit B", code="UNITB")

        rep_a, _ = create_dealer_user(org, unit_a, "rep@unit-a-cross.test")
        # ABOVE rep_a ON THE CHART (C72 piece 4), so the people test lets
        # the enquiry through and only the territory wall can hide it.
        manager_b, _ = create_dealer_user(
            org,
            unit_b,
            "manager@unit-b-cross.test",
            role_code="dms.manager",
            position="Sales Manager",
        )

        url = f"/api/v1/orgs/{org.slug}/dms/sales/enquiries/"
        client = APIClient()

        client.force_authenticate(user=rep_a)
        created = client.post(
            url,
            {"customer_name": "Unit A Customer", "phone": "9999999999"},
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        enquiry_id = str(created.data["id"])

        # The manager at Unit B sees their own dealership and no other.
        client.force_authenticate(user=manager_b)
        listed = client.get(url)
        assert listed.status_code == status.HTTP_200_OK, listed.data
        assert enquiry_id not in [str(e["id"]) for e in listed.data], (
            "Dealer isolation is not active: a manager at Unit B can see Unit A's enquiry."
        )

        # And not by guessing the id either -- cross-dealer access is 404, never
        # 403, so a record you may not see is indistinguishable from one that
        # does not exist.
        detail = client.get(f"{url}{enquiry_id}/")
        assert detail.status_code == status.HTTP_404_NOT_FOUND
