"""
INVOICES (the owner, 2026-11-30): a tax invoice, with NO DRAFT.

- The review page shows the whole invoice -- `prepare_invoice()` -- and NOTHING
  IS SAVED; what is still missing is reported, not refused.
- Create saves it numbered IN/<3-character code>/<FY>/<NNNN> -- exactly 16
  characters, GST Rule 46 -- and, from a confirmed order, moves the order to
  Invoiced and makes the agent's commission payable. One invoice per order.
  A missing GSTIN typed on the page is kept where it belongs (the territory's,
  never borrowed from above; the company's). The place of supply decides
  CGST + SGST or IGST.
- A STANDALONE invoice names a company and/or contact and its own lines; no
  order, no enquiry, the same number series.
- Void keeps the number (never reused) and sends an order back to Confirmed.
"""

from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.accounts.exceptions import InvoiceCodeNotThreeError
from products.accounts.models import Invoice, InvoiceStatus
from products.accounts.receivables import services as receivable_services
from products.dms.sales import services
from products.dms.sales.models import EnquiryStatus, Quotation
from products.shared import numbering
from products.shared.exceptions import InvalidStatusMoveError
from products.shared.models import (
    Contact,
    Customer,
    QuoteType,
    SalesDocument,
    SalesOrderStatus,
    SalesStatusChange,
    TaxMode,
)
from products.shared.services import sales_orders as order_services
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ACTOR = uuid.uuid4()
MAHARASHTRA_GSTIN = "27AAPFU0939F1ZV"  # state code 27
FY4 = numbering.short_financial_year(timezone.localdate())
LINE = {"description": "Plant", "base_price": 1000, "margin": 0, "gst_rate": 18, "quantity": 1}


@pytest.fixture
def org():
    organization = Organization.objects.create(
        name="Invoice Co",
        slug="invoice-co",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield organization
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def delhi(org):
    """A dealer in Maharashtra (its GSTIN says 27), code DLM."""
    return Territory.objects.create(
        organization=org,
        name="Delhi Motors",
        code="DLM",
        gstin=MAHARASHTRA_GSTIN,
        state="Maharashtra",
    )


def company(territory, state="Maharashtra", gstin="") -> Customer:
    return Customer.all_territories.create(
        territory_id=territory.pk,
        name=f"Company {uuid.uuid4().hex[:8]}",
        gstin=gstin,
        shipping_state=state,
    )


def confirmed_order(territory, *, customer=None, line=None, commission=0):
    """A won deal: sent quote, converted, confirmed. Returns (enquiry, quote, order)."""
    enquiry = services.create_enquiry(
        territory_id=territory.pk,
        created_by_user_id=ACTOR,
        customer_id=(customer or company(territory)).id,
    )
    services.save_quotation(
        enquiry_id=enquiry.id,
        actor_user_id=ACTOR,
        existing_quote_id=None,
        quote_data={
            "type": QuoteType.STANDARD,
            "title": "Plant",
            "status": "SENT",
            "terms": "Net 30",
            "from_details": {},
            "to_details": {},
            "items": [line or dict(LINE)],
            "selected_bank_id": None,
            "amc_type": "",
            "service_interval": "",
            **({"commission_amount": commission, "agent_name": "Ravi"} if commission else {}),
        },
    )
    quote = Quotation.objects.filter(enquiry=enquiry).latest("created_at")
    order = order_services.create_sales_order(
        enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
    )
    order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
    for record in (enquiry, quote, order):
        record.refresh_from_db()
    return enquiry, quote, order


def invoice_for(order, **choices) -> Invoice:
    return receivable_services.create_invoice(actor_user_id=ACTOR, order_id=order.id, **choices)


def standalone(territory, **choices) -> Invoice:
    """New Invoice, filed at `territory` (the view passes the person's place)."""
    choices.setdefault(
        "lines",
        [{"description": "Service visit", "quantity": 1, "base_price": "500", "gst_rate": 18}],
    )
    return receivable_services.create_invoice(
        actor_user_id=ACTOR, territory_id=territory.pk, **choices
    )


class TestTheReview:
    def test_shows_the_whole_invoice_and_saves_nothing(self, delhi):
        _e, _q, order = confirmed_order(
            delhi,
            line={"description": "Pump", "base_price": 1000, "margin": 10, "gst_rate": 18,
                  "quantity": 2, "hsn": "8413"},
        )

        invoice, lines = receivable_services.prepare_invoice(order_id=order.id)

        assert Invoice.all_territories.count() == 0
        assert invoice.pk is None or not Invoice.all_territories.filter(pk=invoice.pk).exists()
        [line] = lines
        assert (line.description, line.hsn_code, line.quantity) == ("Pump", "8413", 2)
        assert line.rate == Decimal("1100.00")  # the margin is in the rate
        assert invoice.subtotal == Decimal("2200.00")
        assert invoice.total == Decimal("2596")
        assert receivable_services.missing_for_invoice(invoice) == []
        order.refresh_from_db()
        assert order.status == SalesOrderStatus.CONFIRMED

    def test_reports_what_is_missing_instead_of_refusing(self, org):
        pune = Territory.objects.create(organization=org, name="Pune", code="PUNE")
        _e, _q, order = confirmed_order(pune, customer=company(pune, state=""))

        invoice, _lines = receivable_services.prepare_invoice(order_id=order.id)

        assert receivable_services.missing_for_invoice(invoice) == [
            "territory_code", "seller_gstin", "place_of_supply"
        ]

    def test_the_place_of_supply_comes_from_the_company(self, delhi):
        _e, _q, order = confirmed_order(delhi, customer=company(delhi, state="Karnataka"))

        invoice, _lines = receivable_services.prepare_invoice(order_id=order.id)

        assert (invoice.place_of_supply, invoice.place_of_supply_code) == ("Karnataka", "29")
        assert invoice.tax_mode == TaxMode.INTER

    def test_the_invoice_details_are_chosen_on_the_page(self, delhi):
        _e, _q, order = confirmed_order(delhi)

        invoice, _lines = receivable_services.prepare_invoice(
            order_id=order.id,
            invoice_date=datetime.date(2026, 12, 1),
            place_of_supply="Karnataka",
            notes="Thank you",
        )

        assert invoice.invoice_date == datetime.date(2026, 12, 1)
        assert invoice.tax_mode == TaxMode.INTER
        assert invoice.notes == "Thank you"

    def test_an_unknown_state_is_refused(self, delhi):
        _e, _q, order = confirmed_order(delhi)

        with pytest.raises(InvalidInputError):
            receivable_services.prepare_invoice(order_id=order.id, place_of_supply="Atlantis")


class TestTheTax:
    def test_same_state_is_cgst_and_sgst_half_each(self, delhi):
        _e, _q, order = confirmed_order(delhi)

        invoice = invoice_for(order)

        assert invoice.tax_mode == TaxMode.INTRA
        assert (invoice.cgst, invoice.sgst, invoice.igst) == (
            Decimal("90.00"), Decimal("90.00"), Decimal("0")
        )
        assert invoice.total == Decimal("1180")

    def test_another_state_is_igst(self, delhi):
        _e, _q, order = confirmed_order(delhi, customer=company(delhi, state="Karnataka"))

        invoice = invoice_for(order)

        assert invoice.tax_mode == TaxMode.INTER
        assert (invoice.cgst, invoice.sgst, invoice.igst) == (
            Decimal("0"), Decimal("0"), Decimal("180.00")
        )

    def test_the_total_is_rounded_to_the_rupee_and_the_difference_shown(self, delhi):
        _e, _q, order = confirmed_order(
            delhi,
            line={"description": "Kit", "base_price": "999.99", "margin": 0, "gst_rate": 18,
                  "quantity": 3},
        )

        invoice, _lines = receivable_services.prepare_invoice(order_id=order.id)

        # 2999.97 taxable; 18% is 539.99.., half each rounds to 270.00 -> 3539.97 -> 3540
        assert invoice.subtotal == Decimal("2999.97")
        assert invoice.total == Decimal("3540")
        assert invoice.round_off == Decimal("0.03")
        assert invoice.total == (
            invoice.subtotal + invoice.cgst + invoice.sgst + invoice.igst + invoice.round_off
        )


class TestCreateFromAnOrder:
    def test_saves_it_numbered_and_moves_the_order_to_invoiced(self, delhi):
        enquiry, _q, order = confirmed_order(delhi)

        invoice = invoice_for(order)

        invoice.refresh_from_db()
        assert invoice.status == InvoiceStatus.SENT
        assert invoice.invoice_no == f"IN/DLM/{FY4}/0001"
        assert len(invoice.invoice_no) == 16  # GST Rule 46's limit, exactly
        assert invoice.items.count() == 1
        order.refresh_from_db()
        enquiry.refresh_from_db()
        assert order.status == SalesOrderStatus.INVOICED
        assert enquiry.status == EnquiryStatus.CLOSED  # an invoiced order is still won
        assert SalesStatusChange.objects.filter(
            document=SalesDocument.INVOICE, document_id=invoice.id, to_status="SENT"
        ).exists()

    def test_one_invoice_per_order(self, delhi):
        _e, _q, order = confirmed_order(delhi)
        invoice_for(order)

        with pytest.raises(ConflictError) as twice:
            invoice_for(order)
        assert twice.value.code == "order_has_invoice"

    def test_an_unconfirmed_order_is_refused(self, delhi):
        enquiry = services.create_enquiry(
            territory_id=delhi.pk, created_by_user_id=ACTOR, customer_id=company(delhi).id
        )
        services.save_quotation(
            enquiry_id=enquiry.id,
            actor_user_id=ACTOR,
            existing_quote_id=None,
            quote_data={
                "type": QuoteType.STANDARD, "title": "x", "status": "SENT", "terms": "",
                "from_details": {}, "to_details": {}, "selected_bank_id": None,
                "items": [dict(LINE)], "amc_type": "", "service_interval": "",
            },
        )
        quote = Quotation.objects.filter(enquiry=enquiry).latest("created_at")
        draft_order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )

        with pytest.raises(ConflictError) as refused:
            invoice_for(draft_order)
        assert refused.value.code == "order_not_confirmed"

    def test_the_count_runs_on(self, delhi):
        _e, _q, first = confirmed_order(delhi)
        _e, _q, second = confirmed_order(delhi)

        assert invoice_for(first).invoice_no.endswith("/0001")
        assert invoice_for(second).invoice_no.endswith("/0002")

    def test_the_financial_year_is_the_invoice_dates(self, delhi):
        _e, _q, order = confirmed_order(delhi)

        invoice = invoice_for(order, invoice_date=datetime.date(2026, 3, 31))

        assert invoice.invoice_no == "IN/DLM/2526/0001"

    @pytest.mark.parametrize("code", ["HO", "DLM-01"])
    def test_a_code_that_is_not_three_is_refused_and_nothing_saved(self, delhi, code):
        """Codes saved before 2026-11-30 may be any length: HO (every root's), DLM-01."""
        Territory.objects.filter(pk=delhi.pk).update(code=code)
        _e, _q, order = confirmed_order(delhi)

        with pytest.raises(InvoiceCodeNotThreeError):
            invoice_for(order)

        assert Invoice.all_territories.count() == 0
        order.refresh_from_db()
        assert order.status == SalesOrderStatus.CONFIRMED


class TestWhatIsMissingIsAskedFor:
    def test_a_territory_with_no_gstin_is_refused_then_keeps_the_answer(self, org):
        pune = Territory.objects.create(organization=org, name="Pune", code="PUN")
        _e, _q, order = confirmed_order(pune)

        with pytest.raises(InvalidInputError) as asked:
            invoice_for(order)
        assert asked.value.field_errors[0].code == "seller_gstin_required"
        pune.refresh_from_db()
        assert pune.gstin == ""  # nothing saved by a refusal
        assert Invoice.all_territories.count() == 0

        invoice = invoice_for(order, seller_gstin=MAHARASHTRA_GSTIN.lower())

        pune.refresh_from_db()
        assert pune.gstin == MAHARASHTRA_GSTIN  # saved on the territory, for next time
        assert pune.pan == "AAPFU0939F"
        assert (invoice.seller_gstin, invoice.seller_state_code) == (MAHARASHTRA_GSTIN, "27")

    def test_the_territory_above_is_never_borrowed(self, org, delhi):
        branch = Territory.objects.add_child(
            delhi, {"organization": org, "name": "Branch", "code": "BRN"}
        )
        _e, _q, order = confirmed_order(branch)

        with pytest.raises(InvalidInputError) as asked:
            invoice_for(order)
        assert asked.value.field_errors[0].code == "seller_gstin_required"

    def test_the_buyers_gstin_is_saved_on_the_company_that_had_none(self, delhi):
        buyer = company(delhi)
        _e, _q, order = confirmed_order(delhi, customer=buyer)

        invoice = invoice_for(order, buyer_gstin=MAHARASHTRA_GSTIN)

        buyer.refresh_from_db()
        assert buyer.gstin == MAHARASHTRA_GSTIN
        assert invoice.buyer_gstin == MAHARASHTRA_GSTIN

    def test_a_bad_gstin_is_refused(self, delhi):
        _e, _q, order = confirmed_order(delhi)

        with pytest.raises(InvalidInputError):
            invoice_for(order, buyer_gstin="27AAPFU0939F1ZX")

    def test_no_place_of_supply_is_refused_until_picked(self, delhi):
        _e, _q, order = confirmed_order(delhi, customer=company(delhi, state=""))

        with pytest.raises(InvalidInputError) as asked:
            invoice_for(order)
        assert asked.value.field_errors[0].code == "place_of_supply_required"

        invoice = invoice_for(order, place_of_supply="Karnataka")
        assert (invoice.place_of_supply_code, invoice.tax_mode) == ("29", TaxMode.INTER)


class TestStandalone:
    def test_a_company_and_its_own_lines_with_no_order(self, delhi):
        buyer = company(delhi)

        invoice = standalone(
            delhi,
            company_id=buyer.id,
            lines=[
                {"description": "Filter", "hsn": "8421", "unit": "nos", "quantity": 2,
                 "base_price": "250.50", "gst_rate": 18},
            ],
        )

        invoice.refresh_from_db()
        assert (invoice.sales_order_id, invoice.enquiry_id) == (None, None)
        assert invoice.territory_id == delhi.pk  # filed where the person files
        assert invoice.buyer_name == buyer.name
        assert invoice.invoice_no == f"IN/DLM/{FY4}/0001"
        assert invoice.subtotal == Decimal("501.00")
        assert invoice.total == Decimal("591")

    def test_the_place_of_supply_comes_from_its_company(self, delhi):
        invoice = standalone(delhi, company_id=company(delhi, state="Karnataka").id)

        assert (invoice.place_of_supply, invoice.place_of_supply_code) == ("Karnataka", "29")
        assert invoice.igst > 0  # Delhi Motors is in Maharashtra: another state

    def test_lines_take_base_and_margin_like_a_quote(self, delhi):
        invoice = standalone(
            delhi,
            company_id=company(delhi).id,
            lines=[{"description": "Pump", "quantity": 1, "base_price": "1000", "margin": "10",
                    "gst_rate": 18}],
        )

        [line] = invoice.items.all()
        assert (line.base_price, line.margin, line.rate) == (
            Decimal("1000.00"), Decimal("10.00"), Decimal("1100.00")
        )
        assert invoice.total == Decimal("1298")

    def test_the_customer_details_are_typed_on_the_form(self, delhi):
        invoice = standalone(
            delhi,
            company_id=company(delhi).id,
            to_details={"buyer_name": "Acme Foods Pvt Ltd", "billing_address": "Plot 9, Pune"},
        )

        assert (invoice.buyer_name, invoice.billing_address) == (
            "Acme Foods Pvt Ltd", "Plot 9, Pune"
        )

    def test_shares_the_number_series_with_order_invoices(self, delhi):
        _e, _q, order = confirmed_order(delhi)
        invoice_for(order)

        assert standalone(delhi, company_id=company(delhi).id).invoice_no.endswith("/0002")

    def test_a_contact_alone(self, delhi):
        owner = company(delhi)
        person = Contact.all_territories.create(
            territory_id=delhi.pk,
            customer=owner,
            first_name="Meena",
            mobile="900",
            email="m@x.test",
        )

        invoice = standalone(delhi, contact_id=person.id, place_of_supply="Maharashtra")

        assert (invoice.buyer_name, invoice.contact_person, invoice.customer_id) == (
            "Meena", "Meena", None
        )

    def test_a_contact_of_another_company_is_refused(self, delhi):
        theirs = company(delhi)
        person = Contact.all_territories.create(
            territory_id=delhi.pk, first_name="X", customer=theirs
        )

        with pytest.raises(InvalidInputError):
            standalone(delhi, company_id=company(delhi).id, contact_id=person.id)

    def test_a_customer_typed_onto_the_invoice_alone_is_refused(self, delhi):
        # The enquiry's way (2026-12-01): a new company or contact is added
        # through New Company / New Contact first, then picked.
        with pytest.raises(InvalidInputError) as refused:
            standalone(
                delhi,
                place_of_supply="Delhi",
                to_details={"buyer_name": "Walk-in Traders", "billing_address": "Karol Bagh"},
            )
        assert refused.value.field_errors[0].field == "customer"
        assert Invoice.all_territories.count() == 0

    def test_with_no_contact_picked_the_companys_first_contact_is_printed(self, delhi):
        buyer = company(delhi)
        Contact.all_territories.create(
            territory_id=delhi.pk,
            first_name="Ravi",
            mobile="98",
            email="r@x.test",
            customer=buyer,
        )

        invoice = standalone(delhi, company_id=buyer.id)

        assert (invoice.contact_id, invoice.contact_person, invoice.phone) == (None, "Ravi", "98")

    def test_a_company_and_its_contact(self, delhi):
        buyer = company(delhi)
        person = Contact.all_territories.create(
            territory_id=delhi.pk,
            first_name="Ravi",
            mobile="98",
            email="r@x.test",
            customer=buyer,
        )

        invoice = standalone(delhi, company_id=buyer.id, contact_id=person.id)

        assert (invoice.customer_id, invoice.contact_id, invoice.contact_person) == (
            buyer.id, person.id, "Ravi"
        )

    def test_the_form_shows_our_details_before_a_customer_is_chosen(self, delhi):
        invoice, lines = receivable_services.prepare_invoice(territory_id=delhi.pk)

        assert invoice.seller_name and lines == []
        assert receivable_services.missing_for_invoice(invoice)[:2] == ["buyer_name", "lines"]

    def test_our_details_are_the_territorys_and_cannot_be_changed_here(self, delhi):
        # `from_details` is gone (2026-12-01): sending it changes nothing.
        invoice = standalone(delhi, company_id=company(delhi).id)

        assert (invoice.seller_name, invoice.seller_gstin) == (delhi.display_name, delhi.gstin)
        with pytest.raises(TypeError):
            receivable_services.prepare_invoice(
                territory_id=delhi.pk, from_details={"seller_name": "X"}
            )

    def test_the_customers_pan_is_taken_from_its_gstin(self, delhi):
        registered = standalone(delhi, company_id=company(delhi, gstin="07AAACA1234A1ZM").id)
        unregistered = standalone(delhi, company_id=company(delhi).id)

        assert registered.buyer_pan == "AAACA1234A"
        assert unregistered.buyer_pan == ""

    def test_ship_to_is_for_this_invoice_only(self, delhi):
        buyer = company(delhi)
        invoice = standalone(delhi, company_id=buyer.id, shipping_address=" Site 4, Hosur ")

        assert invoice.shipping_address == "Site 4, Hosur"
        buyer.refresh_from_db()
        assert buyer.address("shipping") != "Site 4, Hosur"

    def test_an_orders_invoice_may_ship_elsewhere_too(self, delhi):
        _e, _q, order = confirmed_order(delhi)

        invoice = invoice_for(order, shipping_address="Warehouse 2")

        assert invoice.shipping_address == "Warehouse 2"
        order.refresh_from_db()
        assert order.shipping_address != "Warehouse 2"

    def test_needs_a_name_and_a_line(self, delhi):
        with pytest.raises(InvalidInputError):
            standalone(delhi, place_of_supply="Delhi")
        with pytest.raises(InvalidInputError):
            standalone(delhi, company_id=company(delhi).id, lines=[])
        with pytest.raises(InvalidInputError):
            standalone(
                delhi,
                company_id=company(delhi).id,
                lines=[{"description": "", "quantity": 1, "base_price": 1, "gst_rate": 18}],
            )

    def test_an_unknown_company_is_not_found(self, delhi):
        with pytest.raises(NotFoundError):
            standalone(delhi, company_id=uuid.uuid4())

    def test_is_voided_too(self, delhi):
        invoice = standalone(delhi, company_id=company(delhi).id)

        receivable_services.void_invoice(invoice_id=invoice.id, actor_user_id=ACTOR, reason="Typo")

        invoice.refresh_from_db()
        assert invoice.status == InvoiceStatus.VOID


class TestACompanyWithSalesOrders:
    """No 2b (the owner, 2026-12-01): such a company may still be invoiced standalone."""

    def test_may_also_get_a_standalone_invoice(self, delhi):
        buyer = company(delhi)
        _e, _q, order = confirmed_order(delhi, customer=buyer)
        invoice_for(order)

        loose = standalone(delhi, company_id=buyer.id)

        assert (loose.customer_id, loose.sales_order_id) == (buyer.id, None)

    def test_its_order_still_has_only_one_invoice(self, delhi):
        buyer = company(delhi)
        _e, _q, order = confirmed_order(delhi, customer=buyer)
        standalone(delhi, company_id=buyer.id)
        invoice_for(order)

        with pytest.raises(ConflictError) as twice:
            invoice_for(order)
        assert twice.value.code == "order_has_invoice"


class TestTinAndPoNumber:
    def test_are_typed_optional_and_kept(self, delhi):
        _e, _q, order = confirmed_order(delhi)

        invoice = invoice_for(order, tin=" 27aapfu0939f1zv ", po_number="PO-778")
        bare = standalone(delhi, company_id=company(delhi).id)

        assert (invoice.tin, invoice.po_number) == ("27AAPFU0939F1ZV", "PO-778")
        assert (bare.tin, bare.po_number) == ("", "")


class TestVoid:
    def test_keeps_its_number_and_sends_the_order_back(self, delhi):
        _e, _q, order = confirmed_order(delhi)
        invoice = invoice_for(order)

        receivable_services.void_invoice(
            invoice_id=invoice.id, actor_user_id=ACTOR, reason="Wrong price"
        )

        invoice.refresh_from_db()
        order.refresh_from_db()
        assert invoice.status == InvoiceStatus.VOID
        assert invoice.invoice_no == f"IN/DLM/{FY4}/0001"
        assert invoice.void_reason == "Wrong price"
        assert order.status == SalesOrderStatus.CONFIRMED

    def test_a_new_invoice_never_reuses_a_void_number(self, delhi):
        _e, _q, order = confirmed_order(delhi)
        receivable_services.void_invoice(
            invoice_id=invoice_for(order).id, actor_user_id=ACTOR, reason="Wrong price"
        )

        again = invoice_for(order)

        assert again.invoice_no == f"IN/DLM/{FY4}/0002"

    def test_needs_a_reason_and_happens_once(self, delhi):
        _e, _q, order = confirmed_order(delhi)
        invoice = invoice_for(order)
        with pytest.raises(InvalidInputError):
            receivable_services.void_invoice(invoice_id=invoice.id, actor_user_id=ACTOR, reason=" ")
        receivable_services.void_invoice(invoice_id=invoice.id, actor_user_id=ACTOR, reason="x")
        with pytest.raises(InvalidStatusMoveError):
            receivable_services.void_invoice(invoice_id=invoice.id, actor_user_id=ACTOR, reason="x")


class TestTheOrderOnceInvoiced:
    def test_cannot_be_voided(self, delhi):
        _e, _q, order = confirmed_order(delhi)
        invoice_for(order)

        with pytest.raises(ConflictError) as refused:
            order_services.void_sales_order(order_id=order.id, actor_user_id=ACTOR, reason="x")
        assert refused.value.code == "order_has_invoice"


class TestTheAgentsCommission:
    def test_payable_once_invoiced_and_back_to_pending_on_void(self, delhi):
        _e, quote, order = confirmed_order(delhi, commission=500)
        assert quote.commission_status == "PENDING"  # not on confirm (Q102)

        invoice = invoice_for(order)
        quote.refresh_from_db()
        assert quote.commission_status == "PAYABLE"

        receivable_services.void_invoice(invoice_id=invoice.id, actor_user_id=ACTOR, reason="Wrong")
        quote.refresh_from_db()
        assert quote.commission_status == "PENDING"


class TestTheDatabase:
    def test_refuses_an_enquiry_without_its_order(self, delhi):
        """
        An order may have no enquiry (a direct order, 2026-12-02), so an order
        alone is fine since 2026-12-15; an enquiry with no order is not.
        """
        enquiry, _q, _order = confirmed_order(delhi)
        with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
            Invoice.all_territories.bulk_create(
                [Invoice(territory_id=delhi.pk, invoice_no="IN/X/0000/0001", enquiry=enquiry)]
            )


class TestFoundInTheBrowser:
    """The owner, 2026-12-15: a direct order would not invoice, and picked items printed no name."""

    def test_a_direct_order_with_no_enquiry_is_invoiced(self, delhi):
        buyer = company(delhi)
        order = order_services.create_direct_sales_order(
            customer_id=buyer.id, actor_user_id=ACTOR, items=[dict(LINE)], confirm=True
        )
        assert order.status == SalesOrderStatus.CONFIRMED  # no draft step

        invoice = invoice_for(order)
        order.refresh_from_db()
        assert (invoice.sales_order_id, invoice.enquiry_id) == (order.id, None)
        assert order.status == SalesOrderStatus.INVOICED
        with pytest.raises(ConflictError) as refused:
            order_services.update_sales_order(order_id=order.id, actor_user_id=ACTOR, notes="late")
        assert refused.value.code == "order_not_editable"

    def test_a_picked_items_name_is_the_lines_text(self, delhi):
        from products.shared.models import ProductCatalog

        pump = ProductCatalog.all_territories.create(territory_id=delhi.pk, name="Dosing pump")
        # Standalone: the item picked, nothing typed -- was refused, leaving the page as it was.
        invoice = standalone(
            delhi,
            company_id=company(delhi).id,
            lines=[{"product_id": pump.id, "description": "", "quantity": 1, "base_price": "100"}],
        )
        assert [i.description for i in invoice.items.all()] == ["Dosing pump"]

        # From an order: its item's name, then the line's own description.
        order = order_services.create_direct_sales_order(
            customer_id=company(delhi).id,
            actor_user_id=ACTOR,
            confirm=True,
            items=[{**LINE, "product_id": pump.id, "description": "with stand"}],
        )
        invoice = invoice_for(order)
        assert [i.description for i in invoice.items.all()] == ["Dosing pump — with stand"]
