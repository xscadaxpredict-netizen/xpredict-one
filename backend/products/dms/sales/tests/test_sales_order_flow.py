"""
ENQUIRY -> QUOTATION -> SALES ORDER (the owner, 2026-11-28).

Statuses move only through actions, each checked against its allowed-moves
table; the enquiry's status is worked out from its documents, never set:

- Enquiry: Open -> Quoted -> Closed / Lost (Lost only when EVERY quote is rejected).
- Quotation: Draft -> Sent -> Confirmed / Rejected; Confirmed only by its order.
- Sales order: Draft -> Confirmed -> Void; one live order per enquiry.
- AMC orders cover a customer's site for a period that never overlaps another.
"""

from __future__ import annotations

import datetime
import uuid

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_customer
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.dms.sales import selectors, services
from products.dms.sales.models import Enquiry, EnquiryStatus, Quotation, QuotationStatus
from products.shared import numbering
from products.shared.exceptions import InvalidStatusMoveError
from products.shared.models import (
    AmcPlanType,
    ConfirmedSite,
    QuoteType,
    SalesDocument,
    SalesOrder,
    SalesOrderStatus,
    SalesStatusChange,
)
from products.shared.services import customers as customer_services
from products.shared.services import sales_orders as order_services
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

FY = numbering.financial_year_label(timezone.now().astimezone(numbering.FY_ZONE).date())
ACTOR = uuid.uuid4()
Y27 = (datetime.date(2027, 1, 1), datetime.date(2027, 12, 31))
MID_27 = (datetime.date(2027, 6, 1), datetime.date(2028, 5, 31))
Y28 = (datetime.date(2028, 1, 1), datetime.date(2028, 12, 31))
LINE = {"description": "Plant", "base_price": 1000, "margin": 0, "gst_rate": 18, "quantity": 1}


@pytest.fixture
def delhi():
    org = Organization.objects.create(
        name="Flow Co",
        slug="flow-co",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield Territory.objects.create(organization=org, name="Delhi Motors", code="DLM")
    finally:
        current_tenant_db.reset(token)


def new_enquiry(territory, customer=None) -> Enquiry:
    return services.create_enquiry(
        territory_id=territory.pk,
        created_by_user_id=ACTOR,
        customer_id=(customer or a_customer(territory.pk)).id,
    )


def an_amc_type(territory_id, name="Comprehensive", **fields):
    """An AMC type filed at this territory (Masters -> AMC Types), made if missing."""
    made, _ = AmcPlanType.all_territories.get_or_create(
        territory_id=territory_id, name=name, defaults=fields
    )
    return made


def save_quote(enquiry, quote_type=QuoteType.STANDARD, status="SENT", quote=None, **extra):
    services.save_quotation(
        enquiry_id=enquiry.id,
        actor_user_id=ACTOR,
        existing_quote_id=quote.id if quote else None,
        quote_data={
            "type": quote_type,
            "title": f"{quote_type} quote",
            "status": status,
            "terms": "Net 30",
            "from_details": {},
            "to_details": {},
            "items": [dict(LINE)],
            "selected_bank_id": None,
            "amc_type_id": (
                an_amc_type(enquiry.territory_id).id if quote_type == QuoteType.AMC else None
            ),
            "service_interval": "3 Months" if quote_type == QuoteType.AMC else "",
            **extra,
        },
    )
    if quote:
        quote.refresh_from_db()
        return quote
    return Quotation.objects.filter(enquiry=enquiry).latest("created_at")


def fresh(*records):
    for record in records:
        record.refresh_from_db()


def confirmed(territory, customer=None):
    """A won enquiry: sent standard quote, converted, confirmed."""
    enquiry = new_enquiry(territory, customer)
    quote = save_quote(enquiry)
    order = order_services.create_sales_order(
        enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
    )
    order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
    fresh(enquiry, quote, order)
    return enquiry, quote, order


def amc_order(territory, customer, start, end):
    enquiry = new_enquiry(territory, customer)
    quote = save_quote(enquiry, QuoteType.AMC)
    order = order_services.create_sales_order(
        enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
    )
    order_services.update_sales_order(
        order_id=order.id, actor_user_id=ACTOR, amc_start=start, amc_end=end
    )
    return enquiry, quote, order


class TestTheEnquiryFollowsItsDocuments:
    def test_a_new_enquiry_is_open(self, delhi):
        assert new_enquiry(delhi).status == EnquiryStatus.OPEN

    def test_a_quote_makes_it_quoted_even_as_a_draft(self, delhi):
        enquiry = new_enquiry(delhi)
        save_quote(enquiry, status="DRAFT")
        fresh(enquiry)
        assert enquiry.status == EnquiryStatus.QUOTED

    def test_lost_only_when_every_quote_is_rejected(self, delhi):
        enquiry = new_enquiry(delhi)
        first, second = save_quote(enquiry), save_quote(enquiry)

        services.reject_quotation(enquiry_id=enquiry.id, quote_id=first.id, actor_user_id=ACTOR)
        fresh(enquiry)
        assert enquiry.status == EnquiryStatus.QUOTED

        services.reject_quotation(enquiry_id=enquiry.id, quote_id=second.id, actor_user_id=ACTOR)
        fresh(enquiry)
        assert enquiry.status == EnquiryStatus.LOST

    def test_reopening_a_rejected_quote_brings_it_back_to_quoted(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        services.reject_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        services.reopen_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        fresh(enquiry, quote)
        assert (enquiry.status, quote.status) == (EnquiryStatus.QUOTED, QuotationStatus.SENT)

    def test_a_new_quote_brings_a_lost_enquiry_back(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        services.reject_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        save_quote(enquiry)
        fresh(enquiry)
        assert enquiry.status == EnquiryStatus.QUOTED

    def test_closed_when_its_order_is_confirmed(self, delhi):
        enquiry, quote, order = confirmed(delhi)
        assert enquiry.status == EnquiryStatus.CLOSED
        assert quote.status == QuotationStatus.CONFIRMED
        assert order.status == SalesOrderStatus.CONFIRMED
        assert enquiry.confirmed_quote == quote


class TestTheQuote:
    def test_save_as_draft_and_save_and_send(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, status="DRAFT")
        assert quote.status == QuotationStatus.DRAFT
        quote = save_quote(enquiry, status="SENT", quote=quote)
        assert quote.status == QuotationStatus.SENT

    def test_a_sent_quote_is_not_edited_it_is_revised(self, delhi):
        # 2026-11-30: the customer holds the sent quote; changing it is Revise.
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        with pytest.raises(ConflictError) as refused:
            save_quote(enquiry, status="DRAFT", quote=quote)
        assert refused.value.code == "quote_sent"
        fresh(quote)
        assert quote.status == QuotationStatus.SENT

    def test_the_client_cannot_save_a_quote_as_confirmed(self, delhi):
        with pytest.raises(InvalidInputError):
            save_quote(new_enquiry(delhi), status="CONFIRMED")

    @pytest.mark.parametrize("quote_type", [QuoteType.STANDARD, QuoteType.AMC])
    def test_the_reference_is_always_the_enquiry_number(self, delhi, quote_type):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, quote_type)
        assert quote.reference_no == enquiry.enquiry_no == f"ENQ/DLM/{FY}/0001"

    def test_a_standard_quote_keeps_no_amc_details(self, delhi):
        quote = save_quote(
            new_enquiry(delhi), amc_type_id=an_amc_type(delhi.pk).id, service_interval="Monthly"
        )
        assert (quote.amc_type, quote.amc_type_id, quote.service_interval) == ("", None, "")

    def test_a_draft_cannot_be_rejected(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, status="DRAFT")
        with pytest.raises(InvalidStatusMoveError):
            services.reject_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)

    def test_a_rejected_quote_is_not_edited(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        services.reject_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        with pytest.raises(ConflictError) as refused:
            save_quote(enquiry, quote=quote)
        assert refused.value.code == "quote_locked"

    def test_a_closed_enquiry_takes_no_new_quote(self, delhi):
        enquiry, _quote, _order = confirmed(delhi)
        with pytest.raises(ConflictError) as refused:
            save_quote(enquiry)
        assert refused.value.code == "enquiry_closed"

    def test_a_quote_with_a_draft_order_is_locked(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        # (Saving it is refused anyway: it is sent -- `quote_sent`.)
        for act in (
            lambda: services.reject_quotation(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
            ),
            lambda: services.revise_quotation(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR, reason="New price"
            ),
        ):
            with pytest.raises(ConflictError) as refused:
                act()
            assert refused.value.code == "quote_has_order"
        with pytest.raises(ConflictError) as refused:
            services.delete_quotation(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR, confirmed=True
            )
        assert refused.value.code == "delete_blocked"


class TestConvertToSalesOrder:
    def test_a_draft_order_copies_the_quote_and_moves_nothing(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)

        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        fresh(enquiry, quote)

        assert order.status == SalesOrderStatus.DRAFT
        assert order.order_no == f"OC/DLM/{FY}/0001"
        assert order.order_type == QuoteType.STANDARD
        assert order.customer_name == enquiry.customer.name
        assert order.terms == "Net 30"
        assert [i.description for i in order.items.all()] == ["Plant"]
        assert order.territory_id == enquiry.territory_id
        assert quote.status == QuotationStatus.SENT
        assert enquiry.status == EnquiryStatus.QUOTED

    def test_the_order_takes_the_customers_details_and_the_enquirys_contact(self, delhi):
        company = customer_services.create_customer(
            territory_id=delhi.pk,
            actor_user_id=ACTOR,
            name="Acme Foods",
            gst_treatment="REGISTERED_REGULAR",
            gstin="29AABCU9603R1ZJ",
            payment_terms="NET_30",
            billing_street1="12 Mill Road",
            billing_city="Bengaluru",
            billing_zip_code="560058",
            shipping_street1="Plot 7",
            shipping_city="Mysuru",
            shipping_zip_code="570001",
            contact_persons=[
                {"first_name": "Ravi"},
                {"first_name": "Meena", "mobile": "7", "email": "m@acme.in"},
            ],
        )
        meena = company.contacts.get(first_name="Meena")
        enquiry = services.create_enquiry(
            territory_id=delhi.pk,
            created_by_user_id=ACTOR,
            customer_id=company.id,
            contact_id=meena.id,
        )
        quote = save_quote(enquiry)

        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )

        assert (order.contact_person, order.phone, order.email) == ("Meena", "7", "m@acme.in")
        assert order.billing_address == "12 Mill Road\nBengaluru 560058"
        assert order.shipping_address == "Plot 7\nMysuru 570001"
        assert order.shipping_pincode == "570001"
        # The customer's GSTIN and payment terms, COPIED (2026-12-01).
        assert (order.gst, order.payment_terms) == ("29AABCU9603R1ZJ", "NET_30")

    def test_the_order_keeps_its_copy_of_the_payment_terms(self, delhi):
        enquiry = new_enquiry(delhi)
        enquiry.customer.payment_terms = "NET_15"
        enquiry.customer.save()
        quote = save_quote(enquiry)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )

        # Changed on this order only...
        order_services.update_sales_order(
            order_id=order.id, actor_user_id=ACTOR, payment_terms="NET_60"
        )
        # ...and the customer's change never reaches an order already made.
        enquiry.customer.payment_terms = "DUE_ON_RECEIPT"
        enquiry.customer.save()

        order.refresh_from_db()
        enquiry.customer.refresh_from_db()
        assert order.payment_terms == "NET_60"
        assert enquiry.customer.payment_terms == "DUE_ON_RECEIPT"

    def test_only_a_sent_quote_converts(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, status="DRAFT")
        with pytest.raises(ConflictError) as refused:
            order_services.create_sales_order(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
            )
        assert refused.value.code == "quote_not_sent"

    def test_one_live_order_per_enquiry(self, delhi):
        enquiry = new_enquiry(delhi)
        first, second = save_quote(enquiry), save_quote(enquiry)
        order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=first.id, actor_user_id=ACTOR
        )
        with pytest.raises(ConflictError) as refused:
            order_services.create_sales_order(
                enquiry_id=enquiry.id, quote_id=second.id, actor_user_id=ACTOR
            )
        assert refused.value.code == "enquiry_has_order"

    def test_a_draft_is_edited_and_deleted_without_moving_anything(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        order_services.update_sales_order(
            order_id=order.id,
            actor_user_id=ACTOR,
            shipping_address="Plot 7",
            items=[{**LINE, "quantity": 3}],
        )
        fresh(order)
        assert order.shipping_address == "Plot 7"
        assert [i.quantity for i in order.items.all()] == [3]

        order_services.delete_sales_order(order_id=order.id, actor_user_id=ACTOR)
        fresh(enquiry, quote)
        assert not SalesOrder.objects.filter(id=order.id).exists()
        assert (quote.status, enquiry.status) == (QuotationStatus.SENT, EnquiryStatus.QUOTED)


class TestConfirm:
    def test_confirming_makes_the_site_with_the_order_number(self, delhi):
        enquiry, _quote, order = confirmed(delhi)
        site = ConfirmedSite.objects.get(enquiry=enquiry)
        assert order.site_id == site.id
        assert site.oc_number == order.order_no
        assert site.is_active

    def test_confirming_twice_is_refused(self, delhi):
        _enquiry, _quote, order = confirmed(delhi)
        with pytest.raises(InvalidStatusMoveError):
            order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)

    def test_a_confirmed_order_is_edited_but_not_deleted(self, delhi):
        """No draft step (the owner, 2026-12-15): a confirmed order is still correctable."""
        _enquiry, _quote, order = confirmed(delhi)
        order_services.update_sales_order(order_id=order.id, actor_user_id=ACTOR, notes="x")
        order.refresh_from_db()
        assert order.notes == "x"
        assert order.status == SalesOrderStatus.CONFIRMED
        with pytest.raises(ConflictError) as refused:
            order_services.delete_sales_order(order_id=order.id, actor_user_id=ACTOR)
        assert refused.value.code == "order_not_draft"

    def test_converted_by_somebody_who_may_confirm_is_confirmed_at_once(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR, confirm=True
        )
        fresh(enquiry, quote, order)
        assert order.status == SalesOrderStatus.CONFIRMED
        assert quote.status == QuotationStatus.CONFIRMED

    def test_commission_is_not_payable_on_confirm(self, delhi):
        """
        Was "payable on confirm". Since 2026-11-30 (the owner, Q102) it becomes
        payable once the order is INVOICED -- `test_invoices.py`.
        """
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, commission_amount=500, agent_name="Ravi")
        assert quote.commission_status == "PENDING"
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
        fresh(quote)
        assert quote.commission_status == "PENDING"

    def test_the_database_refuses_a_confirmed_order_with_no_site(self, delhi):
        _enquiry, _quote, order = confirmed(delhi)
        with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
            SalesOrder.all_territories.filter(id=order.id).update(site=None)

    def test_every_move_is_recorded(self, delhi):
        enquiry, _quote, _order = confirmed(delhi)
        moves = {
            (c.document, c.from_status, c.to_status)
            for c in SalesStatusChange.objects.filter(enquiry=enquiry)
        }
        assert {
            (SalesDocument.ENQUIRY, "", EnquiryStatus.OPEN),
            (SalesDocument.QUOTATION, "", QuotationStatus.DRAFT),
            (SalesDocument.QUOTATION, QuotationStatus.DRAFT, QuotationStatus.SENT),
            (SalesDocument.ENQUIRY, EnquiryStatus.OPEN, EnquiryStatus.QUOTED),
            (SalesDocument.SALES_ORDER, "", SalesOrderStatus.DRAFT),
            (SalesDocument.SALES_ORDER, SalesOrderStatus.DRAFT, SalesOrderStatus.CONFIRMED),
            (SalesDocument.QUOTATION, QuotationStatus.SENT, QuotationStatus.CONFIRMED),
            (SalesDocument.ENQUIRY, EnquiryStatus.QUOTED, EnquiryStatus.CLOSED),
        } <= moves
        assert all(c.created_by_user_id == ACTOR for c in SalesStatusChange.objects.all())


class TestVoid:
    def test_void_sends_everything_back(self, delhi):
        enquiry, quote, order = confirmed(delhi)
        order_services.void_sales_order(
            order_id=order.id, actor_user_id=ACTOR, reason="Wrong price"
        )
        fresh(enquiry, quote, order)
        assert order.status == SalesOrderStatus.VOID
        assert order.void_reason == "Wrong price"
        assert quote.status == QuotationStatus.SENT
        assert enquiry.status == EnquiryStatus.QUOTED
        assert not ConfirmedSite.all_territories.get(enquiry=enquiry).is_active

    def test_a_void_order_stays_and_a_new_one_takes_the_next_number(self, delhi):
        enquiry, quote, order = confirmed(delhi)
        order_services.void_sales_order(order_id=order.id, actor_user_id=ACTOR)
        again = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        order_services.confirm_sales_order(order_id=again.id, actor_user_id=ACTOR)
        fresh(again)
        site = ConfirmedSite.objects.get(enquiry=enquiry)
        assert again.order_no == f"OC/DLM/{FY}/0002"
        assert site.is_active and site.oc_number == again.order_no
        assert SalesOrder.objects.filter(enquiry=enquiry).count() == 2

    def test_only_a_confirmed_order_is_voided(self, delhi):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        with pytest.raises(InvalidStatusMoveError):
            order_services.void_sales_order(order_id=order.id, actor_user_id=ACTOR)

    def test_a_machine_order_with_an_amc_on_its_site_is_not_voided(self, delhi):
        enquiry, _quote, order = confirmed(delhi)
        start = datetime.date(2027, 1, 1)
        _e, _q, amc = amc_order(delhi, enquiry.customer, start, datetime.date(2027, 12, 31))
        order_services.confirm_sales_order(
            order_id=amc.id, actor_user_id=ACTOR, site_id=order.site_id
        )
        with pytest.raises(ConflictError) as refused:
            order_services.void_sales_order(order_id=order.id, actor_user_id=ACTOR)
        assert refused.value.code == "order_has_records"


class TestAmcOrders:
    def test_an_amc_needs_its_period(self, delhi):
        enquiry, _q, _o = confirmed(delhi)
        amc_enquiry = new_enquiry(delhi, enquiry.customer)
        quote = save_quote(amc_enquiry, QuoteType.AMC)
        order = order_services.create_sales_order(
            enquiry_id=amc_enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        with pytest.raises(InvalidInputError):
            order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)

    def test_an_amc_covers_the_customers_site_and_a_renewal_follows_on(self, delhi):
        machine, _q, order = confirmed(delhi)
        first = amc_order(delhi, machine.customer, *Y27)
        order_services.confirm_sales_order(
            order_id=first[2].id, actor_user_id=ACTOR, site_id=order.site_id
        )

        clash = amc_order(delhi, machine.customer, *MID_27)
        with pytest.raises(ConflictError) as refused:
            order_services.confirm_sales_order(
                order_id=clash[2].id, actor_user_id=ACTOR, site_id=order.site_id
            )
        assert refused.value.code == "amc_overlap"

        renewal = amc_order(delhi, machine.customer, *Y28)
        order_services.confirm_sales_order(
            order_id=renewal[2].id, actor_user_id=ACTOR, site_id=order.site_id
        )
        assert list(selectors.confirmed_amc_quotes(site_id=order.site_id)) == [
            renewal[1],
            first[1],
        ]

    def test_a_renewal_is_among_the_sites_quotes(self, delhi):
        machine, machine_quote, order = confirmed(delhi)
        _e, renewal_quote, renewal = amc_order(delhi, machine.customer, *Y27)
        order_services.confirm_sales_order(
            order_id=renewal.id, actor_user_id=ACTOR, site_id=order.site_id
        )
        site = ConfirmedSite.objects.get(id=order.site_id)
        assert [q.id for q in site.site_quotes] == [machine_quote.id, renewal_quote.id]

    def test_an_amc_with_no_site_named_makes_its_own(self, delhi):
        enquiry, _quote, order = amc_order(
            delhi, None, datetime.date(2027, 1, 1), datetime.date(2027, 12, 31)
        )
        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
        fresh(order)
        assert order.site.enquiry_id == enquiry.id

    def test_an_amc_may_not_cover_another_customers_site(self, delhi):
        _e, _q, theirs = confirmed(delhi)
        _e2, _q2, order = amc_order(
            delhi, None, datetime.date(2027, 1, 1), datetime.date(2027, 12, 31)
        )
        with pytest.raises(InvalidInputError):
            order_services.confirm_sales_order(
                order_id=order.id, actor_user_id=ACTOR, site_id=theirs.site_id
            )

    def test_the_database_refuses_an_amc_ending_before_it_starts(self, delhi):
        _e, _q, order = amc_order(delhi, None, *Y27)
        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
        with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
            SalesOrder.all_territories.filter(id=order.id).update(amc_end=datetime.date(2026, 1, 1))
