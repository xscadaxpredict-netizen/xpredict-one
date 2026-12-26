"""
EVERY MAIN RECORD HAS AN OWNER (the owner, 2026-12-09) -- A FIELD ONLY for now:

- a record's owner is whoever made it unless the form names somebody else;
- it is changed by EDITING the record (no separate action or permission);
- each module offers its forms the choices (`owner-choices/`), to anybody who
  may make or change one of its records;
- the record says `owner {id, name}`;
- THE OWNER SEES THE RECORD (step 1 of "who sees what", 2026-12-09): one of
  its people beside the creator, inside the territory wall -- so an owner must
  be somebody who can see the record's territory (422 otherwise), and the
  choices are those people.

Pinned through Services' work orders and appointments (the same helpers serve
every one of the 13 record types) and Sales' customers through their service.
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework import status

from conftest import TEST_TENANT_ALIAS
from products.shared.models import Customer
from products.shared.services import customers as customer_services
from products.sms.site_services.tests.test_appointments_api import (  # noqa: F401 -- fixtures
    _make,
    world,
)
from products.sms.site_services.tests.test_requests_api import _as, _tenant_rows

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def _choices(world, user):  # noqa: F811
    base = world["sa"].replace("/appointments", "")
    return _as(user).get(f"{base}/owner-choices/")


class TestTheOwner:
    def test_offered_from_the_organisations_sms_people_to_who_may_write(self, world):  # noqa: F811
        answer = _choices(world, world["coord_a"])
        assert answer.status_code == 200
        names = {row["name"] for row in answer.json()}
        # No territory named: who can see where the asker's new record is filed
        # (Meena's dealership) -- not Kiru, at the branch below it.
        assert {"Meena", "Ravi"} <= names
        assert "Kiru" not in names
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

    def test_only_one_of_the_organisations_sms_people(self, world):  # noqa: F811
        url = f"{world['wo']}/{world['work_order'].id}/"
        refused = _as(world["coord_a"]).patch(
            url, {"owner_user_id": str(uuid.uuid4())}, format="json"
        )
        assert refused.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert [e["field"] for e in refused.json()["errors"]] == ["owner_user_id"]
        assert _as(world["coord_a"]).get(url).json()["owner"]["id"] == str(world["coord_a"].id)

    def test_the_owner_sees_it_and_must_see_its_territory(self, world):  # noqa: F811
        """
        STEP 1 OF "WHO SEES WHAT" (the owner, 2026-12-09): the owner is one of
        the record's people, beside its creator -- INSIDE the territory wall,
        so the owner must be somebody who can see the record's territory.
        """
        from core.organizations.models import Organization, Position, Territory
        from core.permissions.models import Role
        from products.sms.site_services.tests.test_requests_api import _person

        org = Organization.objects.get(slug="requests-api-org")
        sanjay = _person(
            org,
            Territory.objects.get_parent(world["branch_a"]),
            "sanjay@example.com",
            Role.objects.get(name="Technician", app_id="sms", organization_id__isnull=False),
            Position.objects.get(organization_id=org.id, name="Engineer"),
            "Sanjay",
        )
        visit = _make(world).json()
        url = f"{world['sa']}/{visit['id']}/"
        # A peer at the same dealership: not his.
        assert _as(sanjay).get(url).status_code == status.HTTP_404_NOT_FOUND

        handed = _as(world["coord_a"]).patch(url, {"owner_user_id": str(sanjay.id)}, format="json")
        assert handed.status_code == 200, handed.json()
        assert _as(sanjay).get(url).status_code == 200  # the owner sees it
        assert _as(world["coord_a"]).get(url).status_code == 200  # so does its creator

        # Somebody at another dealership cannot own it: they could not see it.
        outside = _as(world["coord_a"]).patch(
            url, {"owner_user_id": str(world["coord_b"].id)}, format="json"
        )
        assert outside.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_choices_are_who_can_see_the_territory(self, world):  # noqa: F811
        from core.organizations.models import Territory

        base = world["sa"].replace("/appointments", "")
        dealer_a = Territory.objects.get_parent(world["branch_a"])
        rows = _as(world["coord_a"]).get(f"{base}/owner-choices/?territory_id={dealer_a.id}")
        names = {row["name"] for row in rows.json()}
        assert {"Meena", "Ravi"} <= names
        # Not the branch below it, not another dealership.
        assert "Kiru" not in names
        assert str(world["coord_b"].id) not in {row["id"] for row in rows.json()}

    def test_a_sales_record_too(self, world):  # noqa: F811
        coord, tech = world["coord_a"], world["tech_a"]

        def made():
            customer = customer_services.create_customer(
                territory_id=world["branch_a"].id,
                actor_user_id=coord.id,
                name="Owner Test Co",
            )
            customer_services.update_customer(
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
