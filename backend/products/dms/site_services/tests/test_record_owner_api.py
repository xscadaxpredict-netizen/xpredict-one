"""
EVERY MAIN RECORD HAS AN OWNER (the owner, 2026-12-09) -- A FIELD ONLY for now:

- a record's owner is whoever made it unless the form names somebody else;
- it is changed by EDITING the record (no separate action or permission);
- the one check: the owner is one of the organisation's DMS people (422
  otherwise, against `owner_user_id`);
- each module offers its forms the choices (`owner-choices/`), to anybody who
  may make or change one of its records;
- the record says `owner {id, name}`;
- it decides NOTHING about who sees a record (the owner is to set those rules).

Pinned through Services' work orders and appointments (the same helpers serve
every one of the 13 record types) and Sales' customers through their service.
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework import status

from conftest import TEST_TENANT_ALIAS
from products.dms.sales import services as sales_services
from products.dms.sales.models import Customer
from products.dms.site_services.tests.test_appointments_api import (  # noqa: F401 -- fixtures
    _make,
    world,
)
from products.dms.site_services.tests.test_requests_api import _as, _tenant_rows

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def _choices(world, user):  # noqa: F811
    base = world["sa"].replace("/appointments", "")
    return _as(user).get(f"{base}/owner-choices/")


class TestTheOwner:
    def test_offered_from_the_organisations_dms_people_to_who_may_write(self, world):  # noqa: F811
        answer = _choices(world, world["coord_a"])
        assert answer.status_code == 200
        names = {row["name"] for row in answer.json()}
        assert {"Meena", "Ravi", "Kiru"} <= names
        assert {"id", "name"} == set(answer.json()[0])
        # Only views: nothing to own.
        assert _choices(world, world["viewer_a"]).status_code == status.HTTP_403_FORBIDDEN

    def test_the_creator_unless_named_and_changed_by_editing(self, world):  # noqa: F811
        coord, tech = world["coord_a"], world["tech_a"]
        url = f"{world['wo']}/{world['work_order'].id}/"
        record = _as(coord).get(url).json()
        assert record["owner"] == {"id": str(coord.id), "name": "Meena"}

        changed = _as(coord).patch(url, {"owner_user_id": str(tech.id)}, format="json")
        assert changed.status_code == 200, changed.json()
        assert changed.json()["owner"] == {"id": str(tech.id), "name": "Ravi"}
        # An empty owner leaves it as it is.
        kept = _as(coord).patch(url, {"owner_user_id": None, "summary": "Q4"}, format="json")
        assert kept.json()["owner"]["id"] == str(tech.id)

        made = _make(world, owner_user_id=str(tech.id)).json()
        assert made["owner"]["id"] == str(tech.id)
        assert _make(world, lines=("filter",)).json()["owner"]["id"] == str(coord.id)

    def test_only_one_of_the_organisations_dms_people(self, world):  # noqa: F811
        url = f"{world['wo']}/{world['work_order'].id}/"
        refused = _as(world["coord_a"]).patch(
            url, {"owner_user_id": str(uuid.uuid4())}, format="json"
        )
        assert refused.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert [e["field"] for e in refused.json()["errors"]] == ["owner_user_id"]
        assert _as(world["coord_a"]).get(url).json()["owner"]["id"] == str(world["coord_a"].id)

    def test_decides_nothing_about_who_sees_it(self, world):  # noqa: F811
        # Handed to another dealership's person, the work order is still seen
        # by its creator and not by the new owner (no owner rule yet).
        url = f"{world['wo']}/{world['work_order'].id}/"
        other = world["coord_b"]
        _as(world["coord_a"]).patch(url, {"owner_user_id": str(other.id)}, format="json")
        assert _as(world["coord_a"]).get(url).status_code == 200
        assert _as(other).get(url).status_code == status.HTTP_404_NOT_FOUND

    def test_a_sales_record_too(self, world):  # noqa: F811
        coord, tech = world["coord_a"], world["tech_a"]

        def made():
            customer = sales_services.create_customer(
                territory_id=world["branch_a"].id,
                actor_user_id=coord.id,
                name="Owner Test Co",
            )
            sales_services.update_customer(
                customer_id=customer.id, actor_user_id=coord.id, owner_user_id=tech.id
            )
            return customer.id

        from shared.base_models import people_scope, territory_scope

        def run():
            with territory_scope(None), people_scope(None):
                customer_id = made()
                return Customer.all_territories.get(id=customer_id)

        customer = _tenant_rows(run)
        assert customer.owner_user_id == tech.id
        assert customer.created_by_user_id == coord.id
