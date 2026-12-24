# ruff: noqa: F811 -- the fixtures are imported from the Accounts bill tests
"""
E-COMMERCE DASHBOARD (the owner, 2026-12-24): the online store's orders only -- a purchase
order placed on a vendor is not a sale -- and the products a buyer cannot be served with.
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
    a_sent_order,
    everywhere,
    org,
    person,
    pune,
)
from products.dms.purchase import services as purchase_services
from products.dms.purchase.models import PurchaseOrder
from products.ecommerce import selectors, services
from products.inventory.tests.test_sales_stock import sell, tracked

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("everywhere"),
]


def buy(place, item, quantity):
    return services.place_store_order(
        territory_id=place.pk,
        actor_user_id=ACTOR,
        items=[{"product_id": str(item.id), "quantity": quantity}],
    )


def test_counts_online_orders_only_and_a_cancelled_one_apart(pune):
    pump = tracked("Pump", opening=9)
    first = buy(pune, pump, 2)
    cancelled = buy(pune, pump, 5)
    purchase_services.cancel_purchase_order(
        po_id=cancelled.id, actor_user_id=ACTOR, reason="Changed mind"
    )
    a_sent_order(pune)  # bought from a vendor: not an online order

    data = selectors.dashboard()

    assert (data["orders"], data["cancelled"], data["units"]) == (1, 1, 2)
    assert data["value"] == data["average"] == first.total_amount
    assert [(b["item_name"], b["quantity"]) for b in data["best_sellers"]] == [("Pump", 2)]
    assert {o["status"] for o in data["recent_orders"]} == {"SENT", "CANCELLED"}


def test_the_period_narrows_the_orders(pune):
    pump = tracked("Pump", opening=9)
    old, new = buy(pune, pump, 1), buy(pune, pump, 3)
    PurchaseOrder.all_territories.filter(id=old.id).update(
        po_date=new.po_date - datetime.timedelta(days=40)
    )

    data = selectors.dashboard(date_from=new.po_date - datetime.timedelta(days=7))

    assert (data["orders"], data["units"]) == (1, 3)
    assert selectors.dashboard()["orders"] == 2


def test_products_to_fix_puts_out_of_stock_first(pune):
    sold_out = tracked("Zinc filter", opening=1)
    sell(pune, sold_out, 1)
    tracked("Aerator", opening=3)

    data = selectors.dashboard()

    assert (data["products"], data["out_of_stock"], data["to_fix"]) == (2, 1, 2)
    assert [(p["name"], p["problems"]) for p in data["products_to_fix"]] == [
        ("Zinc filter", ["Out of stock", "No photo"]),
        ("Aerator", ["No photo"]),
    ]


def test_a_store_with_nothing_in_it_shows_zeros(org):
    data = selectors.dashboard()
    assert (data["orders"], data["value"], data["average"], data["units"]) == (0, 0, 0, 0)


class TestEndpoints:
    def client(self, email="owner@apex.test"):
        client = APIClient()
        client.force_authenticate(user=User.objects.get(email=email))
        return client

    def test_dashboard_and_a_bad_date(self, org, pune):
        order = buy(pune, tracked("Pump"), 1)
        url = f"/api/v1/orgs/{org.slug}/ecommerce/dashboard/"

        assert Decimal(self.client().get(url).json()["value"]) == order.total_amount
        assert self.client().get(f"{url}?from=yesterday").status_code == 422

        User.objects.create_user(email="stranger@else.test", password="x" * 20)
        assert self.client("stranger@else.test").get(url).status_code == 404

    def test_the_catalogue_shows_the_stock_left_not_the_opening_stock(self, org, pune):
        pump = tracked("Pump", opening=4)
        sell(pune, pump, 3)

        [row] = self.client().get(f"/api/v1/orgs/{org.slug}/ecommerce/catalog/").json()

        assert row["stock_on_hand"] == 1
