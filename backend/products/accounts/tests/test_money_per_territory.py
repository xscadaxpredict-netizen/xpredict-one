# ruff: noqa: F811 -- the fixtures are imported from test_bills
"""
ACCOUNTS UNDER THE TERRITORY RULES (R3 items, R4 bank accounts; merged 2026-12-24).

A payment to a vendor and a refund go out of an account of the record's own
territory, or of the place the person paying works at (the owner: the
organisation) -- never another dealership's. A line added to a bill names an
item its territory may use; one copied from the purchase order stays.
"""

from __future__ import annotations

import pytest

from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Territory
from products.accounts import selectors, services
from products.accounts.models import BillStatus, PaymentMadeStatus
from products.dms.sales.exceptions import ItemNotForThisTerritoryError
from products.dms.sales.models import BankAccount, ProductCatalog
from shared.base_models import ItemPlace, item_scope, people_scope, territory_scope
from shared.exceptions import InvalidInputError

from .test_bills import (  # noqa: F401 -- fixtures
    ACTOR,
    a_vendor,
    make_bill,
    nashik,
    org,
    pune,
)

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

LINE = {"item_name": "Pump", "quantity": 1, "rate": "1000.00", "gst_rate": "18"}  # 1180


@pytest.fixture
def banks(org, pune, nashik):
    """One active account each: the organisation, Pune, Nashik."""
    with territory_scope(None), people_scope(None), item_scope(None):
        return {
            name: BankAccount.objects.create(
                bank_name=name, account_no=name, ifsc_code="HDFC0001", territory_id=place
            )
            for name, place in (("org", None), ("pune", pune.pk), ("nashik", nashik.pk))
        }


@pytest.fixture
def as_owner(org, pune, nashik):
    root = Territory.objects.root_for(org)
    place = ItemPlace(territory_id=None, root_id=root.pk, sees_everything=True)
    with territory_scope(None), people_scope(None), item_scope(place):
        yield


def pay(bill, bank):
    return services.record_payment_made(
        actor_user_id=ACTOR,
        amount="1180.00",
        allocations=[{"bill_id": bill.pk, "amount": "1180.00"}],
        paid_through="BANK",
        bank_account_id=bank.pk,
    )


def an_item(place, name="Blower"):
    with item_scope(None):
        return ProductCatalog.objects.create(
            name=name, territory_id=place.pk if place else None, base_price="1000.00"
        )


@pytest.mark.usefixtures("as_owner")
class TestWhichAccountPays:
    @pytest.mark.parametrize("whose", ["org", "pune"])
    def test_the_bills_own_or_the_payers(self, pune, banks, whose):
        vendor = a_vendor(pune)
        bill = make_bill(pune, vendor_id=vendor.pk, vendor_bill_no="V-1", items=[LINE])

        payment = pay(bill, banks[whose])

        assert payment.status == PaymentMadeStatus.RECORDED
        assert payment.bank_account_id == banks[whose].pk
        bill.refresh_from_db()
        assert bill.status == BillStatus.PAID

    def test_never_another_dealerships(self, pune, banks):
        vendor = a_vendor(pune)
        bill = make_bill(pune, vendor_id=vendor.pk, vendor_bill_no="V-1", items=[LINE])

        with pytest.raises(InvalidInputError):
            pay(bill, banks["nashik"])

        bill.refresh_from_db()
        assert bill.status == BillStatus.OPEN

    def test_the_form_offers_the_same_ones(self, pune, banks):
        offered = {b.bank_name for b in selectors.list_paying_banks(pune.pk)}
        assert offered == {"org", "pune"}
        assert {b.bank_name for b in selectors.list_paying_banks()} == {"org"}


class TestWhoPaysFromWhere:
    def test_a_dealers_person_is_offered_their_own_accounts(self, org, pune, banks):
        root = Territory.objects.root_for(org)
        with (
            territory_scope({pune.pk}),
            item_scope(ItemPlace(territory_id=pune.pk, root_id=root.pk)),
        ):
            assert {b.bank_name for b in selectors.list_paying_banks()} == {"pune"}


@pytest.mark.usefixtures("as_owner")
class TestItemsOnABill:
    def test_another_territorys_item_is_refused(self, pune, nashik):
        item = an_item(nashik)
        with pytest.raises(ItemNotForThisTerritoryError):
            make_bill(
                pune,
                vendor_id=a_vendor(pune).pk,
                vendor_bill_no="V-1",
                items=[{**LINE, "product_id": item.pk}],
            )

    def test_its_own_item_is_kept_on_the_line(self, pune):
        item = an_item(pune)
        bill = make_bill(
            pune,
            vendor_id=a_vendor(pune).pk,
            vendor_bill_no="V-1",
            items=[{**LINE, "product_id": item.pk}],
        )
        assert bill.items.get().product_id == item.pk
