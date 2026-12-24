# ruff: noqa: F811 -- the fixtures are imported from the Accounts returns tests
"""
SALES MOVE STOCK (the owner, 2026-12-22): an invoice takes a tracked item's stock out,
and cannot sell more than is on hand; voiding it puts the stock back; a received sales
return puts the returned quantity back in. Untracked items (services, AMCs) move nothing.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from conftest import TEST_TENANT_ALIAS
from products.accounts import services as accounts_services
from products.accounts.tests.test_returns_credits import (  # noqa: F401 -- fixtures
    ACTOR,
    a_return,
    company,
    org,
    pune,
    receive,
)
from products.inventory import services
from products.inventory.exceptions import NotEnoughStockError
from products.inventory.models import MovementKind, StockBalance, StockMovement

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def tracked(name="ETP", opening=4, cost="1000.00"):
    return services.create_item(
        territory_id=None,
        actor_user_id=uuid.uuid4(),
        name=name,
        item_type="GOODS",
        unit="nos",
        is_sellable=True,
        base_price=Decimal("1500.00"),
        is_purchasable=True,
        cost_price=Decimal(cost),
        track_inventory=True,
        opening_stock=opening,
    )


def on_hand(item) -> int:
    return StockBalance.objects.get(item=item).on_hand


def sell(place, item, qty):
    return accounts_services.create_invoice(
        actor_user_id=ACTOR,
        territory_id=place.pk,
        company_id=company(place).id,
        lines=[
            {
                "product_id": item.id,
                "description": item.name,
                "base_price": 1500,
                "margin": 0,
                "gst_rate": 18,
                "quantity": qty,
            }
        ],
    )


def test_an_invoice_takes_the_stock_out(pune):
    item = tracked(opening=4)
    invoice = sell(pune, item, 3)

    assert on_hand(item) == 1
    row = StockMovement.objects.get(source_type="invoice", source_id=invoice.id)
    assert row.kind == MovementKind.SALE
    assert row.quantity == -3
    assert row.source_number == invoice.invoice_no


def test_selling_more_than_in_stock_is_refused_and_nothing_is_saved(pune):
    item = tracked(opening=4)

    with pytest.raises(NotEnoughStockError, match="4 in stock, 5 on the invoice"):
        sell(pune, item, 5)
    assert on_hand(item) == 4
    assert not StockMovement.objects.filter(source_type="invoice").exists()


def test_voiding_the_invoice_puts_the_stock_back(pune):
    item = tracked(opening=4)
    invoice = sell(pune, item, 4)
    assert on_hand(item) == 0

    accounts_services.void_invoice(invoice_id=invoice.id, actor_user_id=ACTOR, reason="Typo")
    assert on_hand(item) == 4


def test_a_received_sales_return_puts_the_goods_back(pune):
    item = tracked(opening=4)
    invoice = sell(pune, item, 3)
    sr = a_return(invoice, {item.name: 2})
    assert on_hand(item) == 1  # a draft return moves nothing

    receive(sr)
    assert on_hand(item) == 3
    row = StockMovement.objects.get(source_type="sales_return", source_id=sr.id)
    assert row.kind == MovementKind.SALES_RETURN
    assert row.quantity == 2
