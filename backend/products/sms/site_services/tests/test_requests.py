"""
Requests, step 1 (the owner, 2026-12-01): a customer's ask for service, raised
by staff for now (a portal later). Services only.

Pinned here: the REQ/<code>/<FY>/<NNNN> number; a summary is required; the
customer is a company, a contact or both -- or, when none is given, the first
asset's (pick one thing, the rest fills); every asset is that customer's and
active; the address comes from the first asset, else the company's shipping
one; a finished request is read only; the allowed status moves, with a reason
to cancel and a history of every move; only a New request is deleted; and an
asset or contact a request names cannot be deleted (named 409s).
"""

from __future__ import annotations

import datetime
import uuid

import pytest
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, add_dealer
from core.organizations.models import Organization, OrganizationStatus
from products.shared.dates import quote_today
from products.shared.models import Contact, Customer, ItemType, ProductCatalog
from products.shared.numbering import FY_ZONE, financial_year_label
from products.shared.services import customers as customer_services
from products.sms.site_services import services
from products.sms.site_services.models import (
    AssetStatus,
    RequestAsset,
    RequestStatus,
    ServiceRequest,
)
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ME = uuid.uuid4()
COLLEAGUE = uuid.uuid4()
FY = financial_year_label(timezone.now().astimezone(FY_ZONE).date())
# Dates relative to today: the dates may not be in the past (2026-12-03).
TODAY = quote_today()
IN_FIVE_DAYS = TODAY + datetime.timedelta(days=5)
IN_A_WEEK = TODAY + datetime.timedelta(days=7)


@pytest.fixture(autouse=True)
def tenant():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def world():
    org = Organization.objects.create(
        name="Requests Org",
        slug="requests-org",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    here = add_dealer(organization=org, name="Peenya Dealer", code="PNY")
    elsewhere = add_dealer(organization=org, name="Hosur Dealer", code="HSR")
    ro = ProductCatalog.all_territories.create(
        shared=True, name="RO Plant 1000 LPH", item_type=ItemType.GOODS
    )
    narang = Customer.all_territories.create(
        territory_id=here.id,
        created_by_user_id=ME,
        name="Narang Plastics",
        shipping_street1="Plot 4",
        shipping_city="Bengaluru",
        shipping_zip_code="560058",
    )
    priya = Contact.all_territories.create(
        territory_id=here.id, created_by_user_id=ME, first_name="Priya", customer=narang
    )
    # An INDIVIDUAL customer (2026-12-01: no contacts alone any more).
    walk_in = Customer.all_territories.create(
        territory_id=here.id, created_by_user_id=ME, name="Walk-in Ravi",
        customer_type="INDIVIDUAL",
    )
    ravi = Contact.all_territories.create(
        territory_id=here.id, created_by_user_id=ME, first_name="Ravi", customer=walk_in,
        is_primary=True,
    )
    peenya_ro = services.create_asset(
        territory_id=here.id,
        actor_user_id=ME,
        item_id=ro.id,
        customer_id=narang.id,
        contact_id=priya.id,
        name="Narang RO - Peenya",
        street1="Unit 2",
        city="Peenya",
    )
    ravis_ro = services.create_asset(
        territory_id=here.id,
        actor_user_id=ME,
        item_id=ro.id,
        customer_id=walk_in.id,
        contact_id=ravi.id,
        name="Ravi's RO",
        city="Hosur",
    )
    return {
        "here": here,
        "elsewhere": elsewhere,
        "narang": narang,
        "priya": priya,
        "walk_in": walk_in,
        "ravi": ravi,
        "peenya_ro": peenya_ro,
        "ravis_ro": ravis_ro,
    }


def _request(world, **overrides) -> ServiceRequest:
    data = {
        "territory_id": world["here"].id,
        "actor_user_id": ME,
        "summary": "RO not producing water",
        "customer_id": world["narang"].id,
    }
    data.update(overrides)
    return services.create_request(**data)


def _move(service_request, status, reason=""):
    return services.set_request_status(
        request_id=service_request.id, actor_user_id=ME, status=status, reason=reason
    )


class TestNewRequest:
    def test_is_numbered_at_its_territory_and_starts_new(self, world):
        first = _request(world)
        second = _request(world, summary="Low pressure")

        assert first.request_no == f"REQ/PNY/{FY}/0001"
        assert second.request_no == f"REQ/PNY/{FY}/0002"
        assert first.status == RequestStatus.NEW
        assert first.history[0]["to"] == RequestStatus.NEW
        assert first.history[0]["by"] == str(ME)

    def test_keeps_what_it_was_given(self, world):
        made = _request(
            world,
            description="Since Monday",
            request_type="INSTALLATION",
            priority="HIGH",
            raised_via="WHATSAPP",
            due_date=IN_A_WEEK,
            preferred_date=IN_FIVE_DAYS,
            preferred_time="MORNING",
        )
        made.refresh_from_db()
        assert (made.request_type, made.priority, made.raised_via) == (
            "INSTALLATION",
            "HIGH",
            "WHATSAPP",
        )
        assert (made.due_date, made.preferred_date, made.preferred_time) == (
            IN_A_WEEK,
            IN_FIVE_DAYS,
            "MORNING",
        )

    def test_a_summary_is_required(self, world):
        with pytest.raises(InvalidInputError):
            _request(world, summary="  ")

    def test_an_unknown_choice_is_refused(self, world):
        with pytest.raises(InvalidInputError):
            _request(world, raised_via="PIGEON")


class TestTheCustomer:
    def test_picking_an_asset_fills_the_customer_and_the_address(self, world):
        made = _request(world, customer_id=None, asset_ids=[world["peenya_ro"].id])

        assert made.customer == world["narang"]
        assert made.contact == world["priya"]
        assert (made.street1, made.city) == ("Unit 2", "Peenya")
        assert [link.asset for link in made.request_assets.all()] == [world["peenya_ro"]]

    def test_with_no_asset_the_address_is_the_companys_shipping_one(self, world):
        made = _request(world)
        assert (made.street1, made.city, made.zip_code) == ("Plot 4", "Bengaluru", "560058")

    def test_an_address_given_is_kept(self, world):
        made = _request(world, asset_ids=[world["peenya_ro"].id], city="Whitefield")
        assert (made.street1, made.city) == ("", "Whitefield")

    def test_may_be_an_individuals_with_their_asset(self, world):
        made = _request(
            world, customer_id=world["walk_in"].id, asset_ids=[world["ravis_ro"].id]
        )
        assert made.customer == world["walk_in"]
        assert made.party_name == "Walk-in Ravi"

    def test_a_contact_person_picked_alone_brings_its_customer(self, world):
        made = _request(world, customer_id=None, contact_id=world["ravi"].id)
        assert made.customer == world["walk_in"]

    def test_needs_a_customer_or_an_asset(self, world):
        with pytest.raises(InvalidInputError):
            _request(world, customer_id=None)

    def test_another_customers_asset_is_refused(self, world):
        with pytest.raises(InvalidInputError):
            _request(world, asset_ids=[world["ravis_ro"].id])

    def test_the_contact_must_be_one_of_the_customers_people(self, world):
        with pytest.raises(InvalidInputError):
            _request(world, contact_id=world["ravi"].id)

    def test_an_inactive_asset_is_refused(self, world):
        services.update_asset(
            asset_id=world["peenya_ro"].id, actor_user_id=ME, status=AssetStatus.INACTIVE
        )
        with pytest.raises(InvalidInputError):
            _request(world, asset_ids=[world["peenya_ro"].id])


class TestEditRequest:
    def test_changes_only_what_is_given(self, world):
        made = _request(world, priority="LOW", description="Keep")
        services.update_request(request_id=made.id, actor_user_id=COLLEAGUE, priority="CRITICAL")
        made.refresh_from_db()

        assert (made.priority, made.description) == ("CRITICAL", "Keep")
        assert made.updated_by_user_id == COLLEAGUE

    def test_the_asset_list_is_replaced_and_rechecked(self, world):
        made = _request(world, asset_ids=[world["peenya_ro"].id])
        services.update_request(request_id=made.id, actor_user_id=ME, asset_ids=[])
        assert made.request_assets.count() == 0

        with pytest.raises(InvalidInputError):
            services.update_request(
                request_id=made.id, actor_user_id=ME, asset_ids=[world["ravis_ro"].id]
            )

    def test_a_finished_request_is_read_only(self, world):
        made = _request(world)
        _move(made, RequestStatus.CANCELLED, "Customer fixed it")

        with pytest.raises(ConflictError) as refused:
            services.update_request(request_id=made.id, actor_user_id=ME, summary="x")
        assert refused.value.code == "request_closed"


class TestTheStatus:
    def test_completed_by_hand_straight_from_new_and_reopened_to_new(self, world):
        # Solved without a visit (on the phone): no work order, no start.
        made = _request(world)
        done = _move(made, RequestStatus.COMPLETED)
        assert done.completed_at is not None

        reopened = _move(made, RequestStatus.NEW)
        assert reopened.completed_at is None
        assert [entry["to"] for entry in reopened.history] == ["NEW", "COMPLETED", "NEW"]

    def test_nobody_starts_one_by_hand(self, world):
        # The owner, 2026-12-04: converting it to a work order does that.
        made = _request(world)
        with pytest.raises(ConflictError) as refused:
            _move(made, RequestStatus.IN_PROGRESS)
        assert refused.value.code == "starts_with_work_order"
        _move(made, RequestStatus.COMPLETED)
        with pytest.raises(ConflictError) as refused:
            _move(made, RequestStatus.IN_PROGRESS)
        assert refused.value.code == "starts_with_work_order"

    def test_a_completed_one_cannot_be_cancelled(self, world):
        made = _request(world)
        _move(made, RequestStatus.COMPLETED)
        with pytest.raises(ConflictError) as refused:
            _move(made, RequestStatus.CANCELLED, "Changed mind")
        assert refused.value.code == "invalid_status_move"

    def test_cancelling_needs_a_reason_and_keeps_it(self, world):
        made = _request(world)
        with pytest.raises(InvalidInputError):
            _move(made, RequestStatus.CANCELLED, "  ")

        cancelled = _move(made, RequestStatus.CANCELLED, "Raised twice")
        assert cancelled.cancel_reason == "Raised twice"
        assert cancelled.history[-1]["reason"] == "Raised twice"

        again = _move(made, RequestStatus.NEW)
        assert (again.cancel_reason, again.cancelled_at) == ("", None)


class TestDelete:
    def test_a_new_request_is_deleted_with_its_asset_links(self, world):
        made = _request(world, asset_ids=[world["peenya_ro"].id])
        services.delete_request(request_id=made.id)

        assert not ServiceRequest.all_territories.filter(id=made.id).exists()
        assert not RequestAsset.all_territories.filter(request_id=made.id).exists()

    def test_once_finished_it_is_not_deleted(self, world):
        made = _request(world)
        _move(made, RequestStatus.COMPLETED)
        with pytest.raises(ConflictError) as refused:
            services.delete_request(request_id=made.id)
        assert refused.value.code == "request_not_new"


class TestWhatARequestProtects:
    def test_an_asset_it_names_cannot_be_deleted(self, world):
        _request(world, asset_ids=[world["peenya_ro"].id])
        with pytest.raises(ConflictError) as refused:
            services.delete_asset(asset_id=world["peenya_ro"].id)
        assert refused.value.code == "asset_on_requests"

    def test_its_contact_person_cannot_be_removed_from_the_customer(self, world):
        lone = Customer.all_territories.create(
            territory_id=world["here"].id, created_by_user_id=ME, name="Lone Co"
        )
        person = Contact.all_territories.create(
            territory_id=world["here"].id, created_by_user_id=ME, first_name="Lone",
            customer=lone, is_primary=True,
        )
        _request(world, customer_id=lone.id, contact_id=person.id)
        with pytest.raises(ConflictError) as refused:
            customer_services.update_customer(
                customer_id=lone.id, actor_user_id=ME, contact_persons=[]
            )
        assert refused.value.code == "contact_has_requests"


class TestWhoSeesIt:
    def test_another_territorys_request_is_not_found(self, world):
        made = _request(world)
        with territory_scope(frozenset({world["elsewhere"].id})), people_scope(frozenset({ME})):
            with pytest.raises(NotFoundError):
                services.update_request(request_id=made.id, actor_user_id=ME, summary="x")

    def test_a_colleagues_request_is_not_found(self, world):
        made = _request(world, actor_user_id=COLLEAGUE)
        with territory_scope(frozenset({world["here"].id})), people_scope(frozenset({ME})):
            with pytest.raises(NotFoundError):
                services.delete_request(request_id=made.id)


class TestDates:
    """The due and preferred dates (the owner, 2026-12-03)."""

    def test_the_preferred_date_is_on_or_before_the_due_date(self, world):
        with pytest.raises(InvalidInputError):
            _request(world, due_date=IN_FIVE_DAYS, preferred_date=IN_A_WEEK)
        same_day = _request(world, due_date=IN_A_WEEK, preferred_date=IN_A_WEEK)
        assert same_day.preferred_date == same_day.due_date

    def test_a_new_one_cannot_be_dated_in_the_past(self, world):
        yesterday = TODAY - datetime.timedelta(days=1)
        with pytest.raises(InvalidInputError):
            _request(world, due_date=yesterday)
        with pytest.raises(InvalidInputError):
            _request(world, preferred_date=yesterday)

    def test_an_edit_keeps_a_date_that_has_passed_but_cannot_set_one(self, world):
        made = _request(world, due_date=IN_A_WEEK)
        ServiceRequest.all_territories.filter(pk=made.pk).update(
            due_date=TODAY - datetime.timedelta(days=3)
        )
        services.update_request(request_id=made.id, actor_user_id=ME, summary="Still leaking")
        with pytest.raises(InvalidInputError):
            services.update_request(
                request_id=made.id,
                actor_user_id=ME,
                due_date=TODAY - datetime.timedelta(days=1),
            )
