"""
QUOTE REVISIONS (the owner, 2026-11-30).

A sent quote is what the customer holds, so it is never edited: Revise copies
it into a new DRAFT on the same enquiry, numbered as the original plus "-R1",
"-R2", and the quote it replaced becomes REVISED -- read only, kept as sent.

- Revise from Sent or Rejected; a reason is required.
- Not from a draft (edit it), a confirmed quote (void its order), a revised
  one (revise the latest), on a closed enquiry, with a draft sales order, or
  once commission has been paid.
- One revision per quote: the versions are a line, only the last is live.
- A revised version cannot be sent, rejected, converted or deleted; deleting
  the latest version brings the one before it back as it was.
- The enquiry's status and the commissions count only the latest versions.
"""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.dms.sales import services
from products.dms.sales.models import EnquiryStatus, Quotation, QuotationStatus
from products.dms.sales.tests.test_sales_order_flow import (
    ACTOR,
    FY,
    fresh,
    new_enquiry,
    save_quote,
)
from products.shared.models import QuoteType, SalesDocument, SalesStatusChange
from products.shared.services import sales_orders as order_services
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


@pytest.fixture
def delhi():
    org = Organization.objects.create(
        name="Revise Co",
        slug="revise-co",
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


def revise(quote, reason="Customer asked for a lower price") -> Quotation:
    return services.revise_quotation(
        enquiry_id=quote.enquiry_id, quote_id=quote.id, actor_user_id=ACTOR, reason=reason
    )


def sent_quote(territory, **extra):
    enquiry = new_enquiry(territory)
    return enquiry, save_quote(enquiry, **extra)


class TestRevise:
    def test_copies_a_sent_quote_into_a_draft_and_keeps_the_old_one_as_revised(self, delhi):
        enquiry, quote = sent_quote(delhi, agent_name="Rajesh", commission_amount=500)

        revision = revise(quote)

        fresh(quote)
        assert quote.status == QuotationStatus.REVISED
        assert revision.status == QuotationStatus.DRAFT
        assert revision.enquiry_id == enquiry.id
        assert revision.revised_from_id == quote.id
        assert revision.revision_no == 1
        assert revision.quote_no == f"QT/DLM/{FY}/0001-R1"
        assert revision.revision_reason == "Customer asked for a lower price"
        # Everything the quote says comes along: lines, terms, commission.
        assert revision.title == quote.title
        assert revision.terms == quote.terms
        assert revision.agent_name == "Rajesh"
        assert float(revision.commission_amount) == 500
        old_lines = [(i.description, i.locked_base_price) for i in quote.items.all()]
        assert [(i.description, i.locked_base_price) for i in revision.items.all()] == old_lines
        # The old one keeps its own lines: they were copied, not moved.
        assert quote.items.count() == 1

    def test_numbers_every_revision_from_the_original(self, delhi):
        enquiry, quote = sent_quote(delhi)
        first = revise(quote)
        save_quote(enquiry, quote=first)  # Save and Send the revision
        second = revise(first)

        assert second.quote_no == f"QT/DLM/{FY}/0001-R2"
        assert second.revised_from_id == first.id
        # The next new quote takes the next number, not one after a revision.
        other = save_quote(enquiry)
        assert other.quote_no == f"QT/DLM/{FY}/0002"

    def test_records_the_reason_in_the_history(self, delhi):
        _, quote = sent_quote(delhi)
        revision = revise(quote, reason="Added a softener")

        moved = SalesStatusChange.objects.get(
            document=SalesDocument.QUOTATION,
            document_id=quote.id,
            to_status=QuotationStatus.REVISED,
        )
        assert (moved.from_status, moved.reason) == (QuotationStatus.SENT, "Added a softener")
        made = SalesStatusChange.objects.get(document_id=revision.id)
        assert made.to_status == QuotationStatus.DRAFT
        assert "Added a softener" in made.reason

    def test_a_rejected_quote_may_be_revised(self, delhi):
        enquiry, quote = sent_quote(delhi)
        services.reject_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        fresh(enquiry)
        assert enquiry.status == EnquiryStatus.LOST

        revise(quote)

        fresh(enquiry)
        # The latest version is a draft, so the enquiry is being quoted again.
        assert enquiry.status == EnquiryStatus.QUOTED

    def test_needs_a_reason(self, delhi):
        _, quote = sent_quote(delhi)
        with pytest.raises(InvalidInputError):
            revise(quote, reason="   ")
        fresh(quote)
        assert quote.status == QuotationStatus.SENT

    @pytest.mark.parametrize("status", ["DRAFT"])
    def test_a_draft_is_edited_not_revised(self, delhi, status):
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, status=status)
        with pytest.raises(ConflictError) as refused:
            revise(quote)
        assert refused.value.code == "quote_not_revisable"

    def test_a_revised_version_cannot_be_revised_again(self, delhi):
        _, quote = sent_quote(delhi)
        revise(quote)
        fresh(quote)
        with pytest.raises(ConflictError) as refused:
            revise(quote)
        assert refused.value.code == "quote_not_revisable"

    def test_a_confirmed_quote_is_not_revised(self, delhi):
        enquiry, quote = sent_quote(delhi)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
        fresh(quote)
        with pytest.raises(ConflictError) as refused:
            revise(quote)
        assert refused.value.code == "quote_not_revisable"

    def test_not_while_the_quote_has_a_draft_order(self, delhi):
        enquiry, quote = sent_quote(delhi)
        order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        with pytest.raises(ConflictError) as refused:
            revise(quote)
        assert refused.value.code == "quote_has_order"

    def test_one_revision_per_quote_in_the_database_too(self, delhi):
        _, quote = sent_quote(delhi)
        revision = revise(quote)
        with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
            Quotation.objects.create(
                enquiry_id=quote.enquiry_id,
                title="Second branch",
                quote_no="QT/DLM/X-R9",
                revised_from=quote,
                revision_no=1,
            )
        assert quote.revisions.get() == revision


class TestTheRevisedVersion:
    def test_cannot_be_edited_rejected_or_converted(self, delhi):
        enquiry, quote = sent_quote(delhi)
        revise(quote)
        fresh(quote)
        for act in (
            lambda: save_quote(enquiry, quote=quote),
            lambda: services.reject_quotation(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
            ),
            lambda: services.reopen_quotation(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
            ),
            lambda: order_services.create_sales_order(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
            ),
        ):
            with pytest.raises(ConflictError):
                act()
        fresh(quote)
        assert quote.status == QuotationStatus.REVISED

    def test_cannot_be_deleted(self, delhi):
        enquiry, quote = sent_quote(delhi)
        revise(quote)
        with pytest.raises(ConflictError) as refused:
            services.delete_quotation(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR, confirmed=True
            )
        assert refused.value.code == "delete_blocked"

    @pytest.mark.parametrize("reject_first", [False, True])
    def test_deleting_the_revision_brings_the_earlier_one_back_as_it_was(
        self, delhi, reject_first
    ):
        enquiry, quote = sent_quote(delhi)
        if reject_first:
            services.reject_quotation(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
            )
        revision = revise(quote)

        services.delete_quotation(
            enquiry_id=enquiry.id, quote_id=revision.id, actor_user_id=ACTOR
        )

        fresh(quote, enquiry)
        expected = QuotationStatus.REJECTED if reject_first else QuotationStatus.SENT
        assert quote.status == expected
        assert enquiry.status == (EnquiryStatus.LOST if reject_first else EnquiryStatus.QUOTED)
        # It can be revised again: the line is free.
        assert revise(quote).quote_no == f"QT/DLM/{FY}/0001-R1"


class TestTheEnquiry:
    def test_counts_only_the_latest_versions(self, delhi):
        enquiry, quote = sent_quote(delhi)
        revision = revise(quote)
        save_quote(enquiry, quote=revision)  # sent
        fresh(revision)
        services.reject_quotation(
            enquiry_id=enquiry.id, quote_id=revision.id, actor_user_id=ACTOR
        )

        fresh(enquiry)
        # The original is Revised, its revision Rejected: every LIVE quote is
        # rejected, so the enquiry is Lost.
        assert enquiry.status == EnquiryStatus.LOST

    def test_the_revision_is_converted_and_confirmed_like_any_quote(self, delhi):
        enquiry, quote = sent_quote(delhi)
        revision = revise(quote)
        save_quote(enquiry, quote=revision)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=revision.id, actor_user_id=ACTOR
        )
        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)

        fresh(quote, revision, enquiry, order)
        assert order.quotation_id == revision.id
        assert revision.status == QuotationStatus.CONFIRMED
        assert quote.status == QuotationStatus.REVISED
        assert enquiry.status == EnquiryStatus.CLOSED


class TestCommissions:
    def test_an_earlier_version_owes_no_commission(self, delhi):
        from products.accounts.receivables import selectors as receivable_selectors

        _, quote = sent_quote(delhi, agent_name="Rajesh", commission_amount=500)
        revision = revise(quote)

        listed = [
            row["id"] for row in receivable_selectors.list_agent_commissions(is_org_admin=True)
        ]
        assert f"comm-{revision.id}" in listed
        assert f"comm-{quote.id}" not in listed


def test_amc_quotes_are_revised_too(delhi):
    enquiry = new_enquiry(delhi)
    quote = save_quote(enquiry, QuoteType.AMC)
    revision = revise(quote)
    assert revision.quote_type == QuoteType.AMC
    assert quote.amc_type == "Comprehensive"
    assert (revision.amc_type, revision.amc_type_id) == (quote.amc_type, quote.amc_type_id)
