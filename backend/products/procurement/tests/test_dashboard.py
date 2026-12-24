# ruff: noqa: F811 -- the fixtures are imported from the Accounts bill tests
"""
PROCUREMENT DASHBOARD (the owner, 2026-12-24): what is on order and late, who we bought
from, and what to reorder. The online store's orders are customers', so never counted.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from products.accounts.tests.test_bills import (  # noqa: F401 -- fixtures
    ACTOR,
    a_vendor,
    everywhere,
    org,
    pune,
)
from products.ecommerce.services import place_store_order
from products.inventory.tests.test_receives import order, receive
from products.inventory.tests.test_sales_stock import sell, tracked
from products.procurement import selectors
from products.shared.dates import quote_today
from products.shared.models import PurchaseOrder
from products.shared.services import purchase_orders as po_services

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("everywhere"),
]


def dashboard(**period):
    return selectors.dashboard(today=quote_today(), **period)


def expected(po, days):
    PurchaseOrder.all_territories.filter(id=po.id).update(
        expected_delivery_date=quote_today() + datetime.timedelta(days=days)
    )


def test_goods_still_to_come_the_latest_first(pune):
    pump = tracked("Pump", opening=9)
    on_time, late, done = (order(pune, (pump, 5)) for _ in range(3))
    expected(on_time, 4)
    expected(late, -3)
    receive(late, 2)
    receive(done, 5)

    data = dashboard()

    assert (data["waiting"], data["waiting_units"], data["late"]) == (2, 8, 1)
    assert [(r["po_no"], r["days_late"], r["units"]) for r in data["waiting_orders"]] == [
        (late.po_no, 3, 3),
        (on_time.po_no, 0, 5),
    ]


def test_ordered_value_counts_sent_orders_of_the_period_not_drafts_or_store_orders(pune):
    pump = tracked("Pump", opening=9)
    old, new = order(pune, (pump, 1)), order(pune, (pump, 2))
    PurchaseOrder.all_territories.filter(id=old.id).update(
        po_date=new.po_date - datetime.timedelta(days=40)
    )
    po_services.create_purchase_order(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        data={
            "vendor_id": a_vendor(pune).id,
            "items": [{"item_name": "Pipe", "quantity": 1, "rate": "10.00"}],
        },
        send_now=False,
    )
    place_store_order(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        items=[{"product_id": str(pump.id), "quantity": 1}],
    )

    data = dashboard(date_from=new.po_date - datetime.timedelta(days=7))

    assert (data["ordered"], data["ordered_value"], data["drafts"]) == (1, new.total_amount, 1)
    assert [(v["name"], v["orders"]) for v in data["top_vendors"]] == [(new.vendor.name, 1)]
    assert dashboard()["ordered"] == 2


def test_what_to_reorder_is_what_inventory_says_is_low(pune):
    pump = tracked("Pump", opening=1)
    tracked("Aerator", opening=5)
    sell(pune, pump, 1)

    data = dashboard()

    assert data["to_reorder"] == 1
    assert [(r["name"], r["status"]) for r in data["items_to_reorder"]] == [("Pump", "OUT")]


def test_the_endpoint(org, pune):
    po = order(pune, (tracked("Pump"), 2))
    client = APIClient()
    client.force_authenticate(user=User.objects.get(email="owner@apex.test"))
    url = f"/api/v1/orgs/{org.slug}/procurement/dashboard/"

    body = client.get(url).json()
    assert Decimal(body["ordered_value"]) == po.total_amount
    assert body["vendors"] == 1

    client.force_authenticate(
        user=User.objects.create_user(email="stranger@else.test", password="x" * 20)
    )
    assert client.get(url).status_code == 404


def test_vendors_with_the_same_value_keep_one_order(pune):
    """A tie goes by name, so the list does not change by itself (2026-12-24)."""
    names = {order(pune, (None, 1)).vendor.name for _ in range(4)}

    rows = dashboard()["top_vendors"]

    assert [row["name"] for row in rows] == sorted(names)
