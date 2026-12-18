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
import uuid
from decimal import Decimal

import pytest

from conftest import TEST_TENANT_ALIAS
from products.dms.sales.exceptions import ItemNotForThisTerritoryError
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
from shared.base_models import ItemPlace, item_scope, people_scope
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


def _catalogue():
    cartridge = ProductCatalog.all_territories.create(
        shared=True,
        name="Filter cartridge", item_type=ItemType.GOODS, base_price=Decimal("450")
    )
    cleaning = ProductCatalog.all_territories.create(
        shared=True,
        name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=Decimal("2000")
    )
    return cartridge, cleaning


class TestServicesAndParts:
    def test_follow_the_quote_line_rules(self, world):  # noqa: F811
        cartridge, cleaning = _catalogue()
        work_order = _direct(
            world,
            items=[
                # The catalogue's price wins; the item's name is the server's.
                {"product_id": cartridge.id, "base_price": 1, "quantity": 2, "gst_rate": 18},
                {"product_id": cleaning.id, "description": "Two hours", "quantity": 1},
            ],
        )
        lines = list(work_order.items.all())
        assert [line.item_name for line in lines] == ["Filter cartridge", "Membrane cleaning"]
        assert lines[0].locked_base_price == Decimal("450")
        assert lines[0].total_amount == Decimal("1062.00")
        assert lines[1].description == "Two hours"  # an optional note beside the item

    def test_every_line_is_an_item(self, world):  # noqa: F811
        # The owner, 2026-12-03: one not in the list is added as a new item first.
        with pytest.raises(InvalidInputError, match="Line 1: pick an item"):
            _direct(world, items=[{"description": "Labour, 2 hours", "quantity": 1}])
        with pytest.raises(InvalidInputError):
            _direct(world, items=[{"description": " ", "quantity": 1}])

    def test_are_replaced_as_a_whole_on_edit(self, world):  # noqa: F811
        cartridge, cleaning = _catalogue()
        work_order = _direct(world, items=[{"product_id": cartridge.id, "quantity": 1}])
        services.update_work_order(
            work_order_id=work_order.id,
            actor_user_id=ME,
            items=[{"product_id": cleaning.id, "quantity": 1}],
        )
        assert [line.item_name for line in work_order.items.all()] == ["Membrane cleaning"]


class TestServiceOrPart:
    """Each line is a service or a part, as its item is (the owner, 2026-12-03)."""

    def _items(self):
        return _catalogue()

    def test_the_item_decides_whatever_the_screen_sent(self, world):  # noqa: F811
        cartridge, cleaning = self._items()
        work_order = _direct(
            world,
            items=[
                {"product_id": cartridge.id, "line_type": "SERVICE", "quantity": 1},
                {"product_id": cleaning.id, "line_type": "PART", "quantity": 1},
            ],
        )
        assert [line.line_type for line in work_order.items.all()] == ["PART", "SERVICE"]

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


class TestConvertThroughTheForm:
    """
    The owner, 2026-12-04: Convert opens New Work Order filled in from the
    request; what the form sends overrides the copy; the customer is locked.
    """

    def _convert(self, service_request, **fields):
        return services.convert_request_to_work_order(
            request_id=service_request.id, actor_user_id=ME, **fields
        )

    def test_what_the_form_sends_wins_and_lines_are_added(self, world):  # noqa: F811
        service_request = _request(
            world, asset_ids=[world["peenya_ro"].id], contact_id=world["priya"].id
        )
        cleaning = ProductCatalog.all_territories.create(
            shared=True,
            name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=Decimal("2000")
        )
        work_order = self._convert(
            service_request,
            customer_id=world["narang"].id,  # the request's own: fine
            contact_id=None,
            asset_ids=[],
            summary="Clean the membrane",
            priority="CRITICAL",
            city="Yeshwanthpur",
            due_date=IN_A_WEEK,
            items=[{"product_id": cleaning.id, "quantity": 2}],
        )

        assert (work_order.summary, work_order.priority) == ("Clean the membrane", "CRITICAL")
        assert work_order.contact_id is None
        assert work_order.city == "Yeshwanthpur"
        assert not work_order.work_order_assets.exists()
        assert [(i.item_name, i.quantity, i.line_type) for i in work_order.items.all()] == [
            ("Membrane cleaning", 2, "SERVICE")
        ]
        service_request.refresh_from_db()
        assert service_request.status == RequestStatus.IN_PROGRESS
        assert work_order.request_id == service_request.id

    def test_the_customer_is_locked_and_nothing_is_made(self, world):  # noqa: F811
        service_request = _request(world)
        with pytest.raises(ConflictError) as refused:
            self._convert(service_request, customer_id=world["walk_in"].id)
        assert refused.value.code == "customer_locked"
        assert not WorkOrder.all_territories.filter(request=service_request).exists()
        service_request.refresh_from_db()
        assert service_request.status == RequestStatus.NEW

    def test_assets_and_contact_stay_the_customers(self, world):  # noqa: F811
        service_request = _request(world)
        with pytest.raises(InvalidInputError):
            self._convert(service_request, asset_ids=[world["ravis_ro"].id])
        with pytest.raises(InvalidInputError):
            self._convert(service_request, contact_id=world["ravi"].id)
        assert not WorkOrder.all_territories.filter(request=service_request).exists()

    def test_a_date_changed_here_is_checked(self, world):  # noqa: F811
        service_request = _request(world, due_date=IN_A_WEEK)
        with pytest.raises(InvalidInputError, match="past"):
            self._convert(
                service_request, due_date=datetime.date.today() - datetime.timedelta(days=3)
            )
        # The request's own date, sent back unchanged, is fine.
        assert self._convert(service_request, due_date=IN_A_WEEK).due_date == IN_A_WEEK


class TestTheRequestFollows:
    def test_through_completion_and_back(self, world):  # noqa: F811
        service_request = _request(world)
        work_order = _convert(service_request)

        # No services on it, so it is completed by hand straight from New.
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
            _move(work_order, WorkOrderStatus.NEW)
        with pytest.raises(InvalidInputError):
            _move(work_order, WorkOrderStatus.CANCELLED)
        _move(work_order, WorkOrderStatus.CANCELLED, reason="Duplicate")
        work_order.refresh_from_db()
        assert work_order.cancel_reason == "Duplicate"
        assert [h["to"] for h in work_order.history] == ["NEW", "CANCELLED"]

    def test_nobody_starts_one_by_hand(self, world):  # noqa: F811
        # The owner, 2026-12-03: its first appointment starting does that.
        work_order = _direct(world)
        with pytest.raises(ConflictError) as refused:
            _move(work_order, WorkOrderStatus.IN_PROGRESS)
        assert refused.value.code == "starts_with_appointment"

    def test_new_to_completed_by_hand_only_without_services(self, world):  # noqa: F811
        # Parts only: no visit can be made for it, so it is finished by hand.
        parts_only = _direct(world)
        assert _move(parts_only, WorkOrderStatus.COMPLETED).status == WorkOrderStatus.COMPLETED
        cleaning = ProductCatalog.all_territories.create(
            shared=True,
            name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=Decimal("2000")
        )
        with_service = _direct(world, items=[{"product_id": cleaning.id, "quantity": 1}])
        with pytest.raises(ConflictError, match="Membrane cleaning"):
            _move(with_service, WorkOrderStatus.COMPLETED)

    def test_a_finished_one_is_read_only(self, world):  # noqa: F811
        work_order = _direct(world)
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

        finished = _direct(world)
        _move(finished, WorkOrderStatus.COMPLETED)
        with pytest.raises(ConflictError):
            services.delete_work_order(work_order_id=finished.id, actor_user_id=ME)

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


class TestItemsFitTheWorkOrder:
    """R3 (the owner, 2026-12-18): a work order line takes only an item of its territory."""

    def test_another_territorys_item_is_refused_even_for_the_owner(self, world):  # noqa: F811
        theirs = ProductCatalog.all_territories.create(
            territory_id=uuid.uuid4(), name="Elsewhere kit", item_type=ItemType.GOODS, base_price=1
        )
        root = uuid.uuid4()
        with item_scope(ItemPlace(root, root, sees_everything=True)):
            with pytest.raises(ItemNotForThisTerritoryError):
                _direct(world, items=[{"product_id": theirs.id, "quantity": 1}])

    def test_its_own_territorys_item_is_taken(self, world):  # noqa: F811
        ours = ProductCatalog.all_territories.create(
            territory_id=world["here"].id, name="Here kit", item_type=ItemType.GOODS, base_price=1
        )
        root = uuid.uuid4()
        with item_scope(ItemPlace(root, root, sees_everything=True)):
            work_order = _direct(world, items=[{"product_id": ours.id, "quantity": 1}])
        assert work_order.items.get().product_id == ours.id
