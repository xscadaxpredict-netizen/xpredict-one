# ruff: noqa: F811 -- the fixtures are imported from the Accounts bill tests
"""
PROCUREMENT'S OWN ITEM PAGES (the owner, 2026-12-24: every app stays in its own app): what
to reorder, and a new item added while writing a purchase order.
"""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, also_give
from core.accounts.models import User
from core.organizations.models import Membership
from products.accounts.tests.test_bills import everywhere, org, person, pune  # noqa: F401
from products.inventory.tests.test_receives import order
from products.inventory.tests.test_sales_stock import sell, tracked
from products.shared.models import ProductCatalog

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("everywhere"),
]


@pytest.fixture
def owner(org):
    client = APIClient()
    client.force_authenticate(user=User.objects.get(email="owner@apex.test"))
    return client


def test_the_reorder_page_lists_every_low_item_the_emptiest_first(org, pune, owner):
    low, out = tracked("Pump", opening=2), tracked("Aerator", opening=1)
    ProductCatalog.objects.filter(id=low.id).update(reorder_point=5)
    tracked("Blower", opening=50)
    sell(pune, out, 1)
    order(pune, (low, 4))

    rows = owner.get(f"/api/v1/orgs/{org.slug}/procurement/reorder-items/").json()

    assert [(r["name"], r["status"], r["on_hand"], r["incoming"]) for r in rows] == [
        ("Aerator", "OUT", 0, 0),
        ("Pump", "LOW", 2, 4),
    ]
    dashboard = owner.get(f"/api/v1/orgs/{org.slug}/procurement/dashboard/").json()
    assert dashboard["to_reorder"] == len(rows)


def test_a_new_item_is_added_from_the_order_form_and_can_be_picked(org, owner):
    base = f"/api/v1/orgs/{org.slug}/procurement"

    made = owner.post(
        f"{base}/items/",
        {"name": "Ball valve", "item_type": "GOODS", "unit": "nos", "base_price": "120"},
        format="json",
    )

    assert made.status_code == 201, made.json()
    assert [p["name"] for p in owner.get(f"{base}/products/").json()] == ["Ball valve"]


def test_a_new_item_of_a_dealers_person_is_their_territorys(org, pune):
    client = person(org, pune)
    also_give(Membership.objects.get(user_id=client.user_id), "procurement")

    made = client.post(
        f"/api/v1/orgs/{org.slug}/procurement/items/",
        {"name": "Gasket", "item_type": "GOODS", "unit": "nos", "base_price": "20"},
        format="json",
    )

    assert made.status_code == 201, made.json()
    assert ProductCatalog.objects.get(name="Gasket").territory_id == pune.pk


def test_a_stranger_sees_neither(org):
    client = APIClient()
    client.force_authenticate(
        user=User.objects.create_user(email="stranger@else.test", password="x" * 20)
    )
    base = f"/api/v1/orgs/{org.slug}/procurement"
    assert client.get(f"{base}/reorder-items/").status_code == 404
    assert client.post(f"{base}/items/", {"name": "X"}, format="json").status_code == 404
