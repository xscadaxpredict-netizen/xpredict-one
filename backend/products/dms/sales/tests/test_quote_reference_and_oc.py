"""
A QUOTATION CARRIES ITS REFERENCE AND ITS OWN OC NUMBER (the owner, 2026-11-26).

- `reference_no`: what the quote is for -- the enquiry's number, or for an AMC
  raised on a confirmed order that order's OC number. Set on every save.
- `oc_number`: once confirmed, the quote's own order confirmation number, from
  ONE OC series: a machine order and an AMC contract each take the next.
"""

from __future__ import annotations

import uuid

import pytest
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_customer
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.dms.sales import services
from products.dms.sales.models import (
    ConfirmedSite,
    Enquiry,
    Quotation,
    QuotationStatus,
    QuoteReferenceType,
    QuoteType,
)
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

FY = services._financial_year_label(timezone.now().astimezone(services._FY_ZONE).date())
ACTOR = uuid.uuid4()


@pytest.fixture
def delhi():
    org = Organization.objects.create(
        name="Reference Co",
        slug="reference-co",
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


def new_enquiry(territory) -> Enquiry:
    return Enquiry.objects.create(
        territory_id=territory.pk,
        enquiry_no=services._generate_enquiry_number(territory.pk),
        customer=a_customer(territory.pk),
    )


def save_quote(enquiry: Enquiry, quote_type: str) -> Quotation:
    """A quote through the real service, as the quote page saves it."""
    services.save_quotation(
        enquiry_id=enquiry.id,
        actor_user_id=ACTOR,
        quote_data={
            "type": quote_type,
            "title": f"{quote_type} quote",
            "status": QuotationStatus.QUOTE_SENT,
            "terms": "",
            "from_details": {},
            "to_details": {},
            "items": [],
            "selected_bank_id": None,
            "service_interval": "3 Months" if quote_type == QuoteType.AMC else "",
        },
    )
    return Quotation.objects.filter(enquiry=enquiry, quote_type=quote_type).latest("created_at")


def won_order(territory) -> tuple[Enquiry, Quotation]:
    enquiry = new_enquiry(territory)
    quote = save_quote(enquiry, QuoteType.STANDARD)
    services.confirm_order(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
    quote.refresh_from_db()
    enquiry.refresh_from_db()
    return enquiry, quote


class TestTheReference:
    def test_a_quote_on_an_enquiry_references_the_enquiry_number(self, delhi):
        enquiry = new_enquiry(delhi)

        quote = save_quote(enquiry, QuoteType.STANDARD)

        assert quote.reference_no == enquiry.enquiry_no == f"ENQ/DLM/{FY}/0001"

    def test_an_amc_on_a_confirmed_order_references_the_order_oc(self, delhi):
        enquiry, _ = won_order(delhi)

        amc = save_quote(enquiry, QuoteType.AMC)

        assert amc.order is not None
        assert amc.reference_no == enquiry.confirmed_quote.oc_number == f"OC/DLM/{FY}/0001"

    def test_an_amc_on_an_open_enquiry_references_the_enquiry(self, delhi):
        enquiry = new_enquiry(delhi)

        amc = save_quote(enquiry, QuoteType.AMC)

        assert amc.order is None
        assert amc.reference_no == enquiry.enquiry_no


class TestOneOcSeries:
    def test_a_confirmed_machine_order_puts_its_oc_on_its_quote(self, delhi):
        enquiry, quote = won_order(delhi)

        assert quote.oc_number == enquiry.confirmed_quote.oc_number == f"OC/DLM/{FY}/0001"
        assert ConfirmedSite.objects.get(enquiry=enquiry).oc_number == quote.oc_number

    def test_a_confirmed_amc_takes_the_next_number_of_the_same_series(self, delhi):
        enquiry, _ = won_order(delhi)
        amc = save_quote(enquiry, QuoteType.AMC)

        services.confirm_amc_quote(enquiry_id=enquiry.id, quote_id=amc.id, actor_user_id=ACTOR)
        amc.refresh_from_db()

        assert amc.oc_number == f"OC/DLM/{FY}/0002"

    def test_the_next_machine_order_counts_past_the_amc(self, delhi):
        """One series: an AMC's number is never handed to a machine order."""
        enquiry, _ = won_order(delhi)
        amc = save_quote(enquiry, QuoteType.AMC)
        services.confirm_amc_quote(enquiry_id=enquiry.id, quote_id=amc.id, actor_user_id=ACTOR)

        _, second = won_order(delhi)

        assert second.oc_number == f"OC/DLM/{FY}/0003"

    def test_an_amc_keeps_its_number_through_unconfirm_and_confirm_again(self, delhi):
        enquiry, _ = won_order(delhi)
        amc = save_quote(enquiry, QuoteType.AMC)
        services.confirm_amc_quote(enquiry_id=enquiry.id, quote_id=amc.id, actor_user_id=ACTOR)
        services.unconfirm_amc_quote(enquiry_id=enquiry.id, quote_id=amc.id, actor_user_id=ACTOR)

        services.confirm_amc_quote(enquiry_id=enquiry.id, quote_id=amc.id, actor_user_id=ACTOR)
        amc.refresh_from_db()

        assert amc.oc_number == f"OC/DLM/{FY}/0002"

    def test_unconfirming_a_machine_order_takes_its_number_off_the_quote(self, delhi):
        """The number is the order's: its site keeps it for the next confirmation."""
        enquiry, quote = won_order(delhi)

        services.unconfirm_order(enquiry_id=enquiry.id, actor_user_id=ACTOR)
        quote.refresh_from_db()

        assert quote.oc_number is None
        assert ConfirmedSite.objects.get(enquiry=enquiry).oc_number == f"OC/DLM/{FY}/0001"

    def test_an_unconfirmed_quote_has_no_oc_number(self, delhi):
        assert save_quote(new_enquiry(delhi), QuoteType.STANDARD).oc_number is None


class TestOneQuoteSeries:
    def test_machine_and_amc_quotes_take_turns_from_qt(self, delhi):
        """AMC quotes are QT/ (the owner, 2026-11-26): one count, never a repeat."""
        enquiry, machine = won_order(delhi)
        amc = save_quote(enquiry, QuoteType.AMC)
        later = save_quote(new_enquiry(delhi), QuoteType.STANDARD)

        assert [machine.quote_no, amc.quote_no, later.quote_no] == [
            f"QT/DLM/{FY}/0001",
            f"QT/DLM/{FY}/0002",
            f"QT/DLM/{FY}/0003",
        ]


class TestTheSiteTakesTheCustomersAddress:
    def test_a_confirmed_order_s_site_is_at_its_customer_s_address(self, delhi):
        """The enquiry has no address of its own any more (2026-11-27): the customer's."""
        enquiry = new_enquiry(delhi)
        enquiry.customer.address = "12 Mill Road"
        enquiry.customer.pincode = "560001"
        enquiry.customer.save()
        quote = save_quote(enquiry, QuoteType.STANDARD)

        services.confirm_order(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)

        site = ConfirmedSite.objects.get(enquiry=enquiry)
        assert (site.address, site.pincode) == ("12 Mill Road", "560001")


class TestTheEnquiryKeepsNoCopyOfItsOrder:
    """
    2026-11-27 (`0023`): which quote won, and its OC number, are the quote's own.
    The enquiry works them out (`confirmed_quote`); the API sends them from it.
    """

    def test_a_won_enquiry_s_order_is_its_confirmed_quote(self, delhi):
        enquiry, quote = won_order(delhi)

        assert enquiry.confirmed_quote == quote

    def test_an_amc_confirmed_on_the_order_is_never_the_order(self, delhi):
        enquiry, quote = won_order(delhi)
        amc = save_quote(enquiry, QuoteType.AMC)
        services.confirm_amc_quote(enquiry_id=enquiry.id, quote_id=amc.id, actor_user_id=ACTOR)
        enquiry.refresh_from_db()

        assert enquiry.confirmed_quote == quote

    def test_unconfirmed_it_has_none_and_confirmed_again_it_keeps_its_number(self, delhi):
        enquiry, quote = won_order(delhi)
        number = quote.oc_number

        services.unconfirm_order(enquiry_id=enquiry.id, actor_user_id=ACTOR)
        enquiry.refresh_from_db()
        assert enquiry.confirmed_quote is None

        services.confirm_order(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        enquiry.refresh_from_db()
        assert enquiry.confirmed_quote.oc_number == number

    def test_the_api_sends_both_worked_out(self, delhi):
        from products.dms.sales.api.serializers import EnquiryReadSerializer

        enquiry, quote = won_order(delhi)
        body = EnquiryReadSerializer(enquiry).data
        assert (body["confirmed_quote_id"], body["oc_number"]) == (str(quote.id), quote.oc_number)

        services.unconfirm_order(enquiry_id=enquiry.id, actor_user_id=ACTOR)
        enquiry.refresh_from_db()
        body = EnquiryReadSerializer(enquiry).data
        assert (body["confirmed_quote_id"], body["oc_number"]) == (None, None)

    def test_of_several_machine_quotes_the_order_is_the_one_confirmed(self, delhi):
        enquiry = new_enquiry(delhi)
        save_quote(enquiry, QuoteType.STANDARD)  # an earlier offer, not taken
        chosen = save_quote(enquiry, QuoteType.STANDARD)

        services.confirm_order(enquiry_id=enquiry.id, quote_id=chosen.id, actor_user_id=ACTOR)
        enquiry.refresh_from_db()

        assert enquiry.confirmed_quote == chosen


class TestStandardOrAmcAndWhatItIsFor:
    """
    2026-11-27 (`0024`): a quote is STANDARD or AMC, and its `reference_type`
    says whether it is for an enquiry or a confirmed order -- never neither.
    """

    def test_a_standard_quote_is_for_its_enquiry(self, delhi):
        quote = save_quote(new_enquiry(delhi), QuoteType.STANDARD)

        assert (quote.reference_type, quote.order) == (QuoteReferenceType.ENQUIRY, None)

    def test_an_amc_on_a_confirmed_order_is_for_the_order(self, delhi):
        enquiry, _ = won_order(delhi)

        amc = save_quote(enquiry, QuoteType.AMC)

        assert amc.reference_type == QuoteReferenceType.ORDER_CONFIRMATION
        # Its order is its enquiry's: the quote stores no link to it (`0025`).
        assert amc.order == ConfirmedSite.objects.get(enquiry=enquiry)

    @pytest.mark.parametrize("old", ["NORMAL", "SPARES"])
    def test_the_old_type_names_are_refused(self, delhi, old):
        from shared.exceptions import InvalidInputError

        with pytest.raises(InvalidInputError):
            save_quote(new_enquiry(delhi), old)

    def test_a_quote_has_no_order_link_of_its_own(self, delhi):
        """2026-11-27 (`0025`): the only link is the enquiry, so they cannot disagree."""
        field_names = {field.name for field in Quotation._meta.get_fields()}

        assert "enquiry" in field_names
        assert "site" not in field_names

    def test_the_api_still_sends_the_order(self, delhi):
        from products.dms.sales.api.serializers import QuotationReadSerializer

        enquiry, _ = won_order(delhi)
        amc = save_quote(enquiry, QuoteType.AMC)
        order = ConfirmedSite.objects.get(enquiry=enquiry)

        body = QuotationReadSerializer(amc).data
        assert (body["reference_type"], body["site_id"]) == ("ORDER_CONFIRMATION", str(order.id))

    def test_an_amc_raised_before_the_order_moves_onto_it_when_confirmed(self, delhi):
        enquiry = new_enquiry(delhi)
        amc = save_quote(enquiry, QuoteType.AMC)  # open enquiry: for the enquiry
        assert amc.reference_type == QuoteReferenceType.ENQUIRY
        machine = save_quote(enquiry, QuoteType.STANDARD)
        services.confirm_order(enquiry_id=enquiry.id, quote_id=machine.id, actor_user_id=ACTOR)

        services.confirm_amc_quote(enquiry_id=enquiry.id, quote_id=amc.id, actor_user_id=ACTOR)
        amc.refresh_from_db()

        assert amc.reference_type == QuoteReferenceType.ORDER_CONFIRMATION
        assert amc.order == ConfirmedSite.objects.get(enquiry=enquiry)
        assert amc.reference_no == amc.order.oc_number

    def test_an_enquiry_with_an_amc_on_its_order_can_still_be_deleted(self, delhi):
        """Its quotes go first: they PROTECT the enquiry and the order."""
        enquiry, _ = won_order(delhi)
        save_quote(enquiry, QuoteType.AMC)  # not confirmed, so no field records
        services.unconfirm_order(enquiry_id=enquiry.id, actor_user_id=ACTOR)

        services.delete_enquiry(enquiry_id=enquiry.id)

        assert not Enquiry.objects.filter(id=enquiry.id).exists()
        assert not Quotation.objects.filter(enquiry_id=enquiry.id).exists()


class TestTheOrderLinksOnlyItsEnquiry:
    """
    2026-11-27 (`0026`): an order (`ConfirmedSite`) is one-to-one with its
    enquiry and links nothing else; its customer and winning quote are read
    through it, and a won enquiry keeps its customer.
    """

    def test_its_customer_and_winning_quote_are_its_enquirys(self, delhi):
        enquiry, quote = won_order(delhi)
        order = ConfirmedSite.objects.get(enquiry=enquiry)

        assert order.customer == enquiry.customer
        assert order.confirmed_quote == quote
        field_names = {field.name for field in ConfirmedSite._meta.get_fields()}
        assert not {"customer", "confirmed_quote"} & field_names

    def test_a_won_enquiry_keeps_its_customer(self, delhi):
        from conftest import a_customer
        from shared.exceptions import ConflictError

        enquiry, _ = won_order(delhi)
        other = a_customer(delhi.pk)

        with pytest.raises(ConflictError) as refused:
            services.update_enquiry(
                enquiry_id=enquiry.id, actor_user_id=ACTOR, customer_id=other.id
            )
        assert refused.value.code == "customer_locked"

    def test_unconfirmed_it_may_change_customer_again(self, delhi):
        from conftest import a_customer

        enquiry, _ = won_order(delhi)
        services.unconfirm_order(enquiry_id=enquiry.id, actor_user_id=ACTOR)
        other = a_customer(delhi.pk)

        services.update_enquiry(enquiry_id=enquiry.id, actor_user_id=ACTOR, customer_id=other.id)
        enquiry.refresh_from_db()

        assert enquiry.customer_id == other.id

    def test_confirming_again_keeps_the_installation_address_it_was_given(self, delhi):
        enquiry, quote = won_order(delhi)
        order = ConfirmedSite.objects.get(enquiry=enquiry)
        order.address = "Plot 7, Industrial Area"  # the plant's, set in Site Services
        order.save()

        services.unconfirm_order(enquiry_id=enquiry.id, actor_user_id=ACTOR)
        services.confirm_order(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        order.refresh_from_db()

        assert order.address == "Plot 7, Industrial Area"
