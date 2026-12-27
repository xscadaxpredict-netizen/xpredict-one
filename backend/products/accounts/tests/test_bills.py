"""
ACCOUNTS -> BILLS (the owner, 2026-12-15): a vendor's bill, made from a SENT
purchase order (its vendor and lines; one live bill per order, another only
after voiding) or standalone (a vendor picked, lines typed). Two numbers -- the
vendor's, typed and required, and ours, BL/<code>/<FY4>/<NNNN>. No due date, no
draft. Open -> Partially paid -> Paid (Payments Made, later) and Void.

Also: Accounts' own Purchase Orders endpoints, which carry each order's live
bill, and the territory wall between two dealers.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_GSTIN, TEST_TENANT_ALIAS, also_give, subscribe
from core.accounts.models import User
from core.organizations.models import ActivationCode, Membership, Organization, TerritoryKind
from core.organizations.services import add_position, add_territory, grant_app_access, sign_up
from core.permissions.models import AppCode, Role
from products.accounts import services
from products.accounts.exceptions import (
    DuplicateVendorBillNumberError,
    PurchaseOrderAlreadyBilledError,
    PurchaseOrderNotBillableError,
)
from products.accounts.models import Bill, BillStatus
from products.shared.models import TaxMode
from products.shared.numbering import short_financial_year
from products.shared.services import purchase_orders as po_services
from products.shared.services import vendors as vendor_services
from shared.base_models import people_scope, territory_scope
from shared.exceptions import InvalidInputError

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

ACTOR = uuid.uuid4()
FY4 = short_financial_year(timezone.localdate())
LINE = {"item_name": "Dosing Pump", "hsn_code": "8413", "quantity": 2, "rate": "1000.00"}


@pytest.fixture
def org():
    ActivationCode.objects.create(code="CODE-BILLS")
    result = sign_up(
        activation_code="CODE-BILLS",
        organization_name="Apex Motors",
        email="owner@apex.test",
        password="correct horse battery staple",
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    subscribe(result.organization, "accounts", "inventory", "procurement", "ecommerce")
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        yield Organization.objects.get(pk=result.organization.pk)
    finally:
        current_tenant_db.reset(token)


def dealer(org, name, code):
    return add_territory(
        organization=org, kind=TerritoryKind.DEALER, name=name, code=code, gstin=TEST_GSTIN
    )


@pytest.fixture
def pune(org):
    return dealer(org, "Pune Motors", "PUN")


@pytest.fixture
def nashik(org):
    return dealer(org, "Nashik Motors", "NSK")


def a_vendor(place, *, state=""):
    with territory_scope(None), people_scope(None):
        return vendor_services.create_vendor(
            territory_id=place.pk,
            actor_user_id=ACTOR,
            data={"name": f"V {uuid.uuid4().hex[:6]}", "source_of_supply": state},
        )


def a_sent_order(place, vendor=None, *, by=ACTOR):
    vendor = vendor or a_vendor(place)
    with territory_scope(None), people_scope(None):
        return po_services.create_purchase_order(
            territory_id=place.pk,
            actor_user_id=by,
            data={"vendor_id": vendor.id, "items": [LINE]},
            send_now=True,
        )


def make_bill(place, **kwargs):
    with territory_scope(None), people_scope(None):
        return services.create_bill(territory_id=place.pk, actor_user_id=ACTOR, **kwargs)


@pytest.fixture
def everywhere():
    """Service-level tests read what they made: every dealership, on purpose."""
    with territory_scope(None), people_scope(None):
        yield


@pytest.mark.usefixtures("everywhere")
class TestFromAPurchaseOrder:
    def test_copies_the_order_and_numbers_it(self, pune):
        po = a_sent_order(pune)
        bill = make_bill(pune, purchase_order_id=po.pk, vendor_bill_no="INV-77")

        assert bill.bill_no == f"BL/PUN/{FY4}/0001"
        assert bill.vendor_bill_no == "INV-77"
        assert bill.status == BillStatus.OPEN
        assert bill.purchase_order_id == po.pk
        assert bill.vendor_id == po.vendor_id
        assert bill.vendor_name == po.vendor_name
        assert bill.total == po.total_amount
        assert bill.balance_due == bill.total
        assert bill.amount_paid == Decimal("0.00")
        assert [i.item_name for i in bill.items.all()] == ["Dosing Pump"]

    def test_the_orders_lines_win_over_any_sent(self, pune):
        po = a_sent_order(pune)
        bill = make_bill(
            pune,
            purchase_order_id=po.pk,
            vendor_bill_no="X1",
            items=[{"item_name": "Other", "quantity": 9, "rate": "1.00"}],
        )
        assert [i.item_name for i in bill.items.all()] == ["Dosing Pump"]

    def test_one_live_bill_per_order_until_voided(self, pune):
        po = a_sent_order(pune)
        first = make_bill(pune, purchase_order_id=po.pk, vendor_bill_no="A1")
        with pytest.raises(PurchaseOrderAlreadyBilledError):
            make_bill(pune, purchase_order_id=po.pk, vendor_bill_no="A2")

        with territory_scope(None), people_scope(None):
            services.void_bill(bill_id=first.pk, actor_user_id=ACTOR, reason="wrong")
        again = make_bill(pune, purchase_order_id=po.pk, vendor_bill_no="A2")
        assert again.bill_no == f"BL/PUN/{FY4}/0002"  # numbers are never reused

    def test_only_a_sent_order(self, pune):
        vendor = a_vendor(pune)
        with territory_scope(None), people_scope(None):
            draft = po_services.create_purchase_order(
                territory_id=pune.pk,
                actor_user_id=ACTOR,
                data={"vendor_id": vendor.id, "items": [LINE]},
            )
        with pytest.raises(PurchaseOrderNotBillableError):
            make_bill(pune, purchase_order_id=draft.pk, vendor_bill_no="D1")

    def test_prepare_offers_the_order_then_refuses_it_once_billed(self, pune):
        po = a_sent_order(pune)
        with territory_scope(None), people_scope(None):
            choices = services.prepare_bill(purchase_order_id=po.pk)
        assert choices["po_no"] == po.po_no
        assert choices["vendor_id"] == po.vendor_id
        assert choices["buyer_name"] == "Pune Motors"
        assert len(choices["items"]) == 1

        make_bill(pune, purchase_order_id=po.pk, vendor_bill_no="P1")
        with (
            territory_scope(None),
            people_scope(None),
            pytest.raises(PurchaseOrderAlreadyBilledError),
        ):
            services.prepare_bill(purchase_order_id=po.pk)


@pytest.mark.usefixtures("everywhere")
class TestStandalone:
    def test_needs_a_vendor_a_number_and_a_line(self, pune):
        vendor = a_vendor(pune)
        with pytest.raises(InvalidInputError):
            make_bill(pune, vendor_bill_no="S1", items=[LINE])
        with pytest.raises(InvalidInputError):
            make_bill(pune, vendor_id=vendor.pk, vendor_bill_no="  ", items=[LINE])
        with pytest.raises(InvalidInputError):
            make_bill(pune, vendor_id=vendor.pk, vendor_bill_no="S1", items=[])

    def test_gst_same_state_splits_other_state_is_igst(self, org):
        maha = add_territory(
            organization=org,
            kind=TerritoryKind.DEALER,
            name="Maha Motors",
            code="MAH",
            gstin=TEST_GSTIN,
            state="Maharashtra",
        )
        local = make_bill(
            maha,
            vendor_id=a_vendor(maha, state="Maharashtra").pk,
            vendor_bill_no="L1",
            items=[LINE],
        )
        assert local.tax_mode == TaxMode.INTRA
        assert (local.subtotal, local.cgst, local.sgst, local.igst) == (
            Decimal("2000.00"),
            Decimal("180.00"),
            Decimal("180.00"),
            Decimal("0.00"),
        )
        assert local.total == Decimal("2360.00")

        other = make_bill(
            maha, vendor_id=a_vendor(maha, state="Gujarat").pk, vendor_bill_no="G1", items=[LINE]
        )
        assert other.tax_mode == TaxMode.INTER
        assert (other.cgst, other.igst) == (Decimal("0.00"), Decimal("360.00"))

    def test_a_vendors_bill_number_is_entered_once(self, pune):
        vendor = a_vendor(pune)
        first = make_bill(pune, vendor_id=vendor.pk, vendor_bill_no="INV-1", items=[LINE])
        with pytest.raises(DuplicateVendorBillNumberError):
            make_bill(pune, vendor_id=vendor.pk, vendor_bill_no="inv-1", items=[LINE])
        # Another vendor may use the same number.
        make_bill(pune, vendor_id=a_vendor(pune).pk, vendor_bill_no="INV-1", items=[LINE])
        # A voided one frees it.
        with territory_scope(None), people_scope(None):
            services.void_bill(bill_id=first.pk, actor_user_id=ACTOR)
        make_bill(pune, vendor_id=vendor.pk, vendor_bill_no="INV-1", items=[LINE])

    def test_void_is_refused_once_paid(self, pune):
        bill = make_bill(pune, vendor_id=a_vendor(pune).pk, vendor_bill_no="V1", items=[LINE])
        Bill.all_territories.filter(pk=bill.pk).update(amount_paid=Decimal("10.00"))
        with territory_scope(None), people_scope(None), pytest.raises(Exception) as caught:
            services.void_bill(bill_id=bill.pk, actor_user_id=ACTOR)
        assert getattr(caught.value, "code", "") == "bill_not_voidable"


# ---- Through the API: Accounts' purchase orders and bills, two dealers -------


def person(org, place):
    """A DMS member placed at `place`, who holds Accounts too (its Admin)."""
    role = Role.objects.create(
        app_id=AppCode.DMS,
        code=f"dms.test_{uuid.uuid4().hex[:8]}",
        name="Test",
        level="unit",
        summary="Test",
    )
    user = User.objects.create_user(email=f"{uuid.uuid4().hex[:8]}@apex.test", password="x" * 20)
    membership = Membership.objects.create(user=user, organization=org)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=role,
        territories=[place],
        position=add_position(organization=org, name=f"P {uuid.uuid4().hex[:6]}"),
    )
    also_give(membership, "accounts")
    client = APIClient()
    client.force_authenticate(user=user)
    client.user_id = user.id
    return client


def url(org, tail):
    return f"/api/v1/orgs/{org.slug}/accounts/{tail}"


class TestApi:
    def test_order_shows_its_bill_and_the_form_is_prefilled(self, org, pune):
        client = person(org, pune)
        # Their own order: a purchase order is somebody's (who-sees-what 2b-2b).
        po = a_sent_order(pune, by=client.user_id)

        listed = client.get(url(org, "purchase-orders/"))
        assert listed.status_code == 200
        row = next(r for r in listed.json() if r["id"] == str(po.pk))
        assert row["bill"] is None

        choices = client.get(url(org, f"bills/choices/?purchase_order={po.pk}"))
        assert choices.status_code == 200
        assert choices.json()["po_no"] == po.po_no

        preview = client.post(
            url(org, "bills/preview/"),
            {"purchase_order_id": str(po.pk), "vendor_bill_no": "VB-9"},
            format="json",
        )
        assert preview.status_code == 200, preview.content
        assert preview.json()["bill_no"] == ""
        assert not Bill.all_territories.exists()  # View & Confirm saves nothing

        made = client.post(
            url(org, "bills/"),
            {"purchase_order_id": str(po.pk), "vendor_bill_no": "VB-9"},
            format="json",
        )
        assert made.status_code == 201, made.content
        body = made.json()
        assert body["bill_no"] == f"BL/PUN/{FY4}/0001"
        assert body["po_no"] == po.po_no

        detail = client.get(url(org, f"purchase-orders/{po.pk}/")).json()
        assert detail["bill"]["bill_no"] == body["bill_no"]

        again = client.post(
            url(org, "bills/"),
            {"purchase_order_id": str(po.pk), "vendor_bill_no": "VB-10"},
            format="json",
        )
        assert again.status_code == 409

        # A billed order is not cancelled from Accounts: void its bill first.
        cancel = client.post(url(org, f"purchase-orders/{po.pk}/cancel/"), {}, format="json")
        assert cancel.status_code == 409

        voided = client.post(url(org, f"bills/{body['id']}/void/"), {"reason": "x"}, format="json")
        assert voided.status_code == 200
        assert voided.json()["status"] == "VOID"

    def test_standalone_bill_is_filed_where_the_person_works(self, org, pune):
        client = person(org, pune)
        vendor = a_vendor(pune)
        shown = client.get(url(org, f"bills/choices/?vendor={vendor.pk}"))
        assert shown.status_code == 200
        assert shown.json()["vendor_name"] == vendor.name
        assert shown.json()["buyer_name"] == "Pune Motors"
        made = client.post(
            url(org, "bills/"),
            {"vendor_id": str(vendor.pk), "vendor_bill_no": "S-1", "items": [LINE]},
            format="json",
        )
        assert made.status_code == 201, made.content
        assert made.json()["territory_id"] == str(pune.pk)
        assert made.json()["buyer_name"] == "Pune Motors"

    def test_another_dealers_bill_is_a_404(self, org, pune, nashik):
        theirs = make_bill(
            nashik, vendor_id=a_vendor(nashik).pk, vendor_bill_no="N-1", items=[LINE]
        )
        client = person(org, pune)
        assert client.get(url(org, f"bills/{theirs.pk}/")).status_code == 404
        void = client.post(url(org, f"bills/{theirs.pk}/void/"), {}, format="json")
        assert void.status_code == 404
        assert all(b["id"] != str(theirs.pk) for b in client.get(url(org, "bills/")).json())
