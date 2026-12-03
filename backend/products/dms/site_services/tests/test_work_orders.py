"""
Work orders, step 1 (the owner, 2026-12-02): the job itself. Services only.

Pinned here: the WO/<code>/<FY>/<NNNN> number; made DIRECTLY for a customer
(or the first asset's) or by CONVERTING a request, which copies it, links them,
moves the request to In Progress and allows one live work order per request;
every asset is the customer's; a request's customer stays; services and parts
follow the quote's line rules (item or description, catalogue price, the item's
name the server's); the status moves with a reason to cancel and a history; THE
REQUEST FOLLOWS ITS WORK ORDER and cannot be moved by hand meanwhile; only a New
work order is deleted; a request or asset with a work order is not deleted.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest

from conftest import TEST_TENANT_ALIAS
from products.dms.sales.models import ItemType, ProductCatalog
from products.dms.site_services import services
from products.dms.site_services.models import (
    RequestStatus,
    ServiceRequest,
    WorkOrder,
    WorkOrderStatus,
)
from products.dms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    FY,
    IN_A_WEEK,
    ME,
    _request,
    tenant,
    world,
)
from shared.base_models import people_scope
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def _direct(world, **overrides) -> WorkOrder:  # noqa: F811
    data = {
        "territory_id": world["here"].id,
        "actor_user_id": ME,
        "summary": "Quarterly service",
        "customer_id": world["narang"].id,
    }
    data.update(overrides)
    return services.create_work_order(**data)


def _move(work_order, status, reason=""):
    return services.set_work_order_status(
        work_order_id=work_order.id, actor_user_id=ME, status=status, reason=reason
    )


def _convert(service_request) -> WorkOrder:
    return services.convert_request_to_work_order(
        request_id=service_request.id, actor_user_id=ME
    )


class TestDirect:
    def test_is_numbered_at_its_territory_and_starts_new(self, world):  # noqa: F811
        first = _direct(world)
        second = _direct(world)
        assert first.wo_no == f"WO/PNY/{FY}/0001"
        assert second.wo_no == f"WO/PNY/{FY}/0002"
        assert first.status == WorkOrderStatus.NEW
        assert first.request_id is None
        assert [h["to"] for h in first.history] == [WorkOrderStatus.NEW]

    def test_takes_the_first_assets_customer_and_address(self, world):  # noqa: F811
        work_order = _direct(world, customer_id=None, asset_ids=[world["peenya_ro"].id])
        assert work_order.customer_id == world["narang"].id
        assert work_order.contact_id == world["priya"].id
        assert (work_order.street1, work_order.city) == ("Unit 2", "Peenya")

    def test_with_no_asset_takes_the_customers_shipping_address(self, world):  # noqa: F811
        work_order = _direct(world)
        assert (work_order.street1, work_order.zip_code) == ("Plot 4", "560058")

    def test_needs_a_summary_and_the_customers_own_assets(self, world):  # noqa: F811
        with pytest.raises(InvalidInputError):
            _direct(world, summary="  ")
        with pytest.raises(InvalidInputError):
            _direct(world, asset_ids=[world["ravis_ro"].id])


class TestServicesAndParts:
    def test_follow_the_quote_line_rules(self, world):  # noqa: F811
        filter_cartridge = ProductCatalog.all_territories.create(
            name="Filter cartridge", item_type=ItemType.GOODS, base_price=Decimal("450")
        )
        work_order = _direct(
            world,
            items=[
                # The catalogue's price wins; the item's name is the server's.
                {"product_id": filter_cartridge.id, "base_price": 1, "quantity": 2, "gst_rate": 18},
                {"description": "Labour, 2 hours", "base_price": 800, "quantity": 1},
            ],
        )
        lines = list(work_order.items.all())
        assert [line.item_name for line in lines] == ["Filter cartridge", ""]
        assert lines[0].locked_base_price == Decimal("450")
        assert lines[0].total_amount == Decimal("1062.00")
        assert lines[1].description == "Labour, 2 hours"

    def test_a_line_with_neither_item_nor_description_is_refused(self, world):  # noqa: F811
        with pytest.raises(InvalidInputError):
            _direct(world, items=[{"description": " ", "quantity": 1}])

    def test_are_replaced_as_a_whole_on_edit(self, world):  # noqa: F811
        work_order = _direct(world, items=[{"description": "Visit", "quantity": 1}])
        services.update_work_order(
            work_order_id=work_order.id,
            actor_user_id=ME,
            items=[{"description": "Visit and chemicals", "quantity": 1}],
        )
        assert [line.description for line in work_order.items.all()] == ["Visit and chemicals"]


class TestServiceOrPart:
    """Each line says whether it is a service or a part (the owner, 2026-12-03)."""

    def _items(self):
        cartridge = ProductCatalog.all_territories.create(
            name="Filter cartridge", item_type=ItemType.GOODS, base_price=Decimal("450")
        )
        cleaning = ProductCatalog.all_territories.create(
            name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=Decimal("2000")
        )
        return cartridge, cleaning

    def test_an_item_decides_and_a_typed_line_says(self, world):  # noqa: F811
        cartridge, cleaning = self._items()
        work_order = _direct(
            world,
            items=[
                # The item decides, whatever the screen sent.
                {"product_id": cartridge.id, "line_type": "SERVICE", "quantity": 1},
                {"product_id": cleaning.id, "line_type": "PART", "quantity": 1},
                {"description": "Site visit", "quantity": 1},
                {"description": "Chemicals", "line_type": "PART", "quantity": 1},
            ],
        )
        assert [line.line_type for line in work_order.items.all()] == [
            "PART",
            "SERVICE",
            "SERVICE",  # a typed line is a Service unless told
            "PART",
        ]

    def test_the_item_changing_later_leaves_the_line_alone(self, world):  # noqa: F811
        cartridge, _ = self._items()
        work_order = _direct(world, items=[{"product_id": cartridge.id, "quantity": 1}])
        cartridge.item_type = ItemType.SERVICE
        cartridge.save()
        assert [line.line_type for line in work_order.items.all()] == ["PART"]


class TestConvert:
    def test_copies_the_request_links_it_and_moves_it(self, world):  # noqa: F811
        service_request = _request(
            world,
            asset_ids=[world["peenya_ro"].id],
            priority="HIGH",
            due_date=IN_A_WEEK,
        )
        work_order = _convert(service_request)

        service_request.refresh_from_db()
        assert work_order.request_id == service_request.id
        assert work_order.summary == service_request.summary
        assert work_order.priority == "HIGH"
        assert work_order.due_date == IN_A_WEEK
        assert work_order.customer_id == world["narang"].id
        assert work_order.territory_id == service_request.territory_id
        assert [link.asset_id for link in work_order.work_order_assets.all()] == [
            world["peenya_ro"].id
        ]
        assert service_request.status == RequestStatus.IN_PROGRESS

    def test_one_live_work_order_per_request(self, world):  # noqa: F811
        service_request = _request(world)
        first = _convert(service_request)
        with pytest.raises(ConflictError) as refused:
            _convert(service_request)
        assert refused.value.code == "request_has_work_order"

        # Cancelled, it no longer counts: the request is New again and converts again.
        _move(first, WorkOrderStatus.CANCELLED, reason="Customer postponed")
        service_request.refresh_from_db()
        assert service_request.status == RequestStatus.NEW
        assert _convert(service_request).wo_no != first.wo_no

    def test_a_finished_request_is_not_converted(self, world):  # noqa: F811
        service_request = _request(world)
        services.set_request_status(
            request_id=service_request.id, actor_user_id=ME, status="CANCELLED", reason="Spam"
        )
        with pytest.raises(ConflictError):
            _convert(service_request)

    def test_keeps_the_requests_customer(self, world):  # noqa: F811
        work_order = _convert(_request(world))
        with pytest.raises(ConflictError):
            services.update_work_order(
                work_order_id=work_order.id,
                actor_user_id=ME,
                customer_id=world["walk_in"].id,
            )


class TestTheRequestFollows:
    def test_through_completion_and_back(self, world):  # noqa: F811
        service_request = _request(world)
        work_order = _convert(service_request)

        _move(work_order, WorkOrderStatus.IN_PROGRESS)
        _move(work_order, WorkOrderStatus.COMPLETED)
        service_request.refresh_from_db()
        assert service_request.status == RequestStatus.COMPLETED

        _move(work_order, WorkOrderStatus.IN_PROGRESS)
        service_request.refresh_from_db()
        assert service_request.status == RequestStatus.IN_PROGRESS
        assert "Work order" in service_request.history[-1]["reason"]

    def test_a_request_with_a_live_work_order_is_not_moved_by_hand(self, world):  # noqa: F811
        service_request = _request(world)
        _convert(service_request)
        with pytest.raises(ConflictError) as refused:
            services.set_request_status(
                request_id=service_request.id, actor_user_id=ME, status="COMPLETED"
            )
        assert refused.value.code == "request_has_work_order"

    def test_a_cancelled_one_is_not_taken_back_while_another_is_live(self, world):  # noqa: F811
        service_request = _request(world)
        first = _convert(service_request)
        _move(first, WorkOrderStatus.CANCELLED, reason="Wrong asset")
        _convert(service_request)
        with pytest.raises(ConflictError):
            _move(first, WorkOrderStatus.NEW)


class TestStatus:
    def test_moves_only_as_allowed_and_cancelling_needs_a_reason(self, world):  # noqa: F811
        work_order = _direct(world)
        with pytest.raises(ConflictError):
            _move(work_order, WorkOrderStatus.COMPLETED)
        with pytest.raises(InvalidInputError):
            _move(work_order, WorkOrderStatus.CANCELLED)
        _move(work_order, WorkOrderStatus.CANCELLED, reason="Duplicate")
        work_order.refresh_from_db()
        assert work_order.cancel_reason == "Duplicate"
        assert [h["to"] for h in work_order.history] == ["NEW", "CANCELLED"]

    def test_a_finished_one_is_read_only(self, world):  # noqa: F811
        work_order = _direct(world)
        _move(work_order, WorkOrderStatus.IN_PROGRESS)
        _move(work_order, WorkOrderStatus.COMPLETED)
        with pytest.raises(ConflictError):
            services.update_work_order(work_order_id=work_order.id, actor_user_id=ME, summary="x")


class TestDeleting:
    def test_only_a_new_one_and_its_request_goes_back_to_new(self, world):  # noqa: F811
        service_request = _request(world)
        work_order = _convert(service_request)
        services.delete_work_order(work_order_id=work_order.id, actor_user_id=ME)
        service_request.refresh_from_db()
        assert service_request.status == RequestStatus.NEW
        assert not WorkOrder.all_territories.filter(pk=work_order.pk).exists()

        started = _direct(world)
        _move(started, WorkOrderStatus.IN_PROGRESS)
        with pytest.raises(ConflictError):
            services.delete_work_order(work_order_id=started.id, actor_user_id=ME)

    def test_a_request_or_asset_with_a_work_order_is_not_deleted(self, world):  # noqa: F811
        service_request = _request(world)
        work_order = _convert(service_request)
        _move(work_order, WorkOrderStatus.CANCELLED, reason="Postponed")
        with pytest.raises(ConflictError) as refused:
            services.delete_request(request_id=service_request.id)
        assert refused.value.code == "request_has_work_order"

        _direct(world, asset_ids=[world["ravis_ro"].id], customer_id=world["walk_in"].id)
        with pytest.raises(ConflictError) as refused:
            services.delete_asset(asset_id=world["ravis_ro"].id)
        assert refused.value.code == "asset_on_work_orders"


class TestWhoSeesIt:
    def test_a_colleagues_work_order_is_not_found(self, world):  # noqa: F811
        work_order = _direct(world)
        with people_scope(frozenset()):
            with pytest.raises(NotFoundError):
                _move(work_order, WorkOrderStatus.IN_PROGRESS)


class TestDates:
    """A work order follows a request's date rules (the owner, 2026-12-03)."""

    def test_preferred_after_due_or_a_past_date_is_refused(self, world):  # noqa: F811
        with pytest.raises(InvalidInputError):
            later = IN_A_WEEK + datetime.timedelta(days=1)
            _direct(world, due_date=IN_A_WEEK, preferred_date=later)
        with pytest.raises(InvalidInputError):
            _direct(world, due_date=datetime.date(2020, 1, 1))

    def test_converting_copies_the_requests_dates_as_they_are(self, world):  # noqa: F811
        service_request = _request(world, due_date=IN_A_WEEK)
        ServiceRequest.all_territories.filter(pk=service_request.pk).update(
            due_date=datetime.date(2020, 1, 1)
        )
        service_request.refresh_from_db()
        assert _convert(service_request).due_date == datetime.date(2020, 1, 1)
