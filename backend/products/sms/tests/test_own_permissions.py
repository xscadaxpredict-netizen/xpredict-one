# ruff: noqa: F811 -- the fixtures are imported from the Services tests
"""
SMS'S CUSTOMERS, ITEMS AND DASHBOARD ASK SMS'S PERMISSIONS (`permissions/0056`,
the owner 2026-12-24). The customers and items are the records DMS shows too;
what somebody may do with them in SMS is their SMS role's to say, and DMS's
says nothing about it.
"""

from __future__ import annotations

import pytest

from conftest import TEST_TENANT_ALIAS, also_in_dms
from core.permissions.models import Permission, Role, RolePermission
from products.sms.site_services.tests.test_requests_api import (  # noqa: F401 -- `world`: a fixture
    _as,
    _raise,
    _tenant_rows,
    world,
)

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def give(app: str, *codes: str) -> None:
    """
    The service desk also holds these in `app`: on their SMS role, or on a DMS
    one given to them beside it.
    """
    if app == "dms":
        also_in_dms("Service desk", *codes)
        return
    role = Role.objects.get(name="Service desk", app_id=app)
    for code in codes:
        RolePermission.objects.get_or_create(
            role=role, permission=Permission.objects.get(code=code)
        )


def at(world, tail: str) -> str:
    return f"{world['base'].removesuffix('requests')}{tail}"


class TestCustomers:
    def calls(self, world):
        desk = _as(world["desk_a"])
        one = at(world, f"customers/{world['narang'].id}/")
        return {
            "sms.customer.view": lambda: desk.get(at(world, "customers/directory/")),
            "sms.customer.create": lambda: desk.post(
                at(world, "customers/directory/"), {"name": "Blue Hotels"}, format="json"
            ),
            "sms.customer.update": lambda: desk.patch(
                one, {"name": "Narang Polymers"}, format="json"
            ),
        }

    def test_each_needs_its_own(self, world):
        for code, call in self.calls(world).items():
            assert call().status_code == 403, code
            give("sms", "sms.customer.view", code)
            assert call().status_code < 300, code

    def test_the_dms_ones_do_not_open_them(self, world):
        give("dms", "dms.customer.view", "dms.customer.create", "dms.customer.update")
        for code, call in self.calls(world).items():
            assert call().status_code == 403, code

    def test_looking_is_needed_to_change(self, world):
        give("sms", "sms.customer.create", "sms.customer.update")
        for call in self.calls(world).values():
            assert call().status_code == 403

    def test_the_pickers_too(self, world):
        desk = _as(world["desk_a"])
        for tail in ("customers/", "contacts/picker/"):
            assert desk.get(at(world, tail)).status_code == 403
        give("sms", "sms.customer.view")
        assert [c["name"] for c in desk.get(at(world, "customers/")).json()] == ["Narang Plastics"]
        assert desk.get(at(world, "contacts/picker/")).status_code == 200


class TestItems:
    def test_each_needs_its_own_whatever_dms_says(self, world):
        give(
            "dms", "dms.item.view", "dms.item.create", "dms.item.update", "dms.item.deactivate"
        )
        give("sms", "sms.item.create")  # so that one of theirs exists to edit
        desk = _as(world["desk_a"])
        new = {
            "name": "Dosing pump",
            "item_type": "GOODS",
            "unit": "nos",
            "is_sellable": "true",
            "base_price": "900",
        }
        assert desk.post(at(world, "items/"), new).status_code == 403  # not seen: not made
        give("sms", "sms.item.view")
        made = desk.post(at(world, "items/"), new)
        assert made.status_code == 201, made.content
        one = at(world, f"items/{made.json()['id']}/")

        assert desk.get(one).status_code == 200
        assert desk.patch(one, {"name": "Pump"}, format="json").status_code == 403
        assert desk.post(f"{one}status/", {"active": False}, format="json").status_code == 403
        give("sms", "sms.item.update", "sms.item.deactivate")
        assert desk.patch(one, {"name": "Pump"}, format="json").status_code == 200
        assert desk.post(f"{one}status/", {"active": False}, format="json").status_code == 200


class TestTheOwnerField:
    def test_is_for_whoever_may_write_something_customers_included(self, world):
        viewer = _as(world["viewer_a"])
        url = at(world, "owner-choices/")
        assert viewer.get(url).status_code == 403
        role = Role.objects.get(name="Request viewer", app_id="sms")
        RolePermission.objects.create(
            role=role, permission=Permission.objects.get(code="sms.customer.update")
        )
        assert viewer.get(url).status_code == 200


class TestTheDashboard:
    def test_needs_its_own(self, world):
        assert _as(world["desk_a"]).get(at(world, "dashboard/")).status_code == 403

    def test_shows_only_the_parts_whose_lists_they_may_open(self, world):
        """The service desk sees requests and nothing else: not even a 0 about the rest."""
        assert _raise(world, priority="CRITICAL").status_code == 201
        give("sms", "sms.dashboard.view")

        body = _as(world["desk_a"]).get(at(world, "dashboard/")).json()

        assert body["requests"] == {"open": 1, "new": 1, "overdue": 0}
        assert [row["kind"] for row in body["needs_action"]] == ["request"]
        assert {key for key, value in body.items() if value is None} == {
            "work_orders",
            "visits",
            "reports_to_sign",
            "amc",
            "maintenance",
            "assets",
            "upcoming_visits",
            "amc_ending",
            "missed_visits",
        }

    def test_an_urgent_request_is_not_listed_to_somebody_who_sees_only_work_orders(self, world):
        assert _raise(world, priority="CRITICAL").status_code == 201
        RolePermission.objects.filter(
            role__name="Service desk", role__app_id="sms", permission__code="sms.request.view"
        ).delete()
        give("sms", "sms.dashboard.view", "sms.work_order.view")

        body = _as(world["desk_a"]).get(at(world, "dashboard/")).json()

        assert body["requests"] is None
        assert body["needs_action"] == []

    @pytest.mark.parametrize(
        ("section", "parts"),
        [
            ("work_order", {"work_orders", "needs_action"}),
            ("service_appointment", {"visits", "upcoming_visits"}),
            ("service_report", {"reports_to_sign"}),
            ("amc_plan", {"amc", "amc_ending"}),
            ("maintenance_schedule", {"maintenance", "missed_visits"}),
            ("asset", {"assets"}),
        ],
    )
    def test_each_part_comes_with_its_section(self, world, section, parts):
        give("sms", "sms.dashboard.view", f"sms.{section}.view")
        body = _as(world["desk_a"]).get(at(world, "dashboard/")).json()
        shown = {key for key, value in body.items() if value is not None}
        assert shown == {"requests", "needs_action"} | parts


def test_nothing_was_made_while_refused(world):
    """The refusals above come before any work: no customer appears."""
    from products.dms.sales.models import Customer

    _as(world["desk_a"]).post(at(world, "customers/directory/"), {"name": "X"}, format="json")
    assert _tenant_rows(lambda: list(Customer.objects.values_list("name", flat=True))) == [
        "Narang Plastics"
    ]
