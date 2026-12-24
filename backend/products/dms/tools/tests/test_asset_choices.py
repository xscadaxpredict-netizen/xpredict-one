# ruff: noqa: F811 -- the fixtures are imported from the Accounts bill tests
"""
THE CALCULATORS' ASSET PICKER IS DMS'S OWN (the owner, 2026-12-24): a DMS page asks DMS, so
it works for somebody who has no SMS -- and shows only the machines they may see.
"""

from __future__ import annotations

import pytest

from conftest import TEST_TENANT_ALIAS
from products.accounts.tests.test_bills import nashik, org, person, pune  # noqa: F401
from products.dms.sales.models import Customer
from products.inventory.tests.test_sales_stock import tracked
from products.sms.site_services import services
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def machine(place, client, name):
    with territory_scope(None), people_scope(None):
        customer = Customer.all_territories.create(
            territory_id=place.pk,
            created_by_user_id=client.user_id,
            name=f"{name} Mills",
            shipping_city="Pune",
        )
        return services.create_asset(
            territory_id=place.pk,
            actor_user_id=client.user_id,
            item_id=tracked(f"{name} RO").id,
            customer_id=customer.id,
            name=name,
        )


def test_each_dealer_picks_from_their_own_machines(org, pune, nashik):
    here, there = person(org, pune), person(org, nashik)
    mine = machine(pune, here, "Peenya plant")
    machine(nashik, there, "Satpur plant")

    rows = here.get(f"/api/v1/orgs/{org.slug}/dms/tools/asset-choices/").json()

    assert [(r["id"], r["name"], r["party_name"], r["item"]["name"]) for r in rows] == [
        (str(mine.id), "Peenya plant", "Peenya plant Mills", "Peenya plant RO")
    ]
    assert rows[0]["address"]["city"] == "Pune"
