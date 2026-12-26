"""
Accounts' OWN invoice endpoints (`/accounts/invoices/...`, 2026-12-17): moved from
DMS with the page. What a person may see and reach still holds -- another
person's invoice is not found, an order out of reach cannot be invoiced -- and an
invoice is never edited or deleted. (Accounts has no permissions yet, so DMS's
permission checks on these endpoints went with DMS's views.)
"""

# ruff: noqa: F811 -- pytest fixtures are re-declared as arguments
from __future__ import annotations

from conftest import also_give
from core.organizations.models import Membership
from products.accounts.models import Invoice
from products.dms.sales.tests.test_sales_permissions import (  # noqa: F401 -- `org` is a fixture
    enquiry_of,
    invoice_on,
    order_on,
    org,
    pytestmark,
    quote_on,
    tenant_db,
)
from products.dms.sales.tests.test_sales_permissions import person as dms_person
from products.shared.models import Customer
from shared.base_models import people_scope, territory_scope


def person(org, *codes):
    """Somebody holding DMS (whose territories Accounts follows) and Accounts."""
    client = dms_person(org, *codes)
    also_give(Membership.objects.get(user_id=client.user_id), "accounts")
    return client


def acc_base(org) -> str:
    return f"/api/v1/orgs/{org.slug}/accounts"


class TestAccountsInvoices:
    """Invoices (`permissions/0032`, 2026-11-30): review and create, void -- each its own."""

    def _confirmed(self, org, client):
        enquiry = enquiry_of(org, client)
        return order_on(enquiry, quote_on(enquiry, status="CONFIRMED"), "CONFIRMED")

    def _url(self, org, client):
        return f"{acc_base(org)}/invoices/{invoice_on(self._confirmed(org, client)).pk}/"

    def test_the_review_saves_nothing(self, org):
        client = person(org, "dms.invoice.view", "dms.invoice.create", "dms.order.view")
        order = self._confirmed(org, client)

        response = client.post(
            f"{acc_base(org)}/invoices/preview/", {"order_id": str(order.pk)}, format="json"
        )

        assert response.status_code == 200, response.content
        assert response.json()["invoice_no"] == ""
        # The test dealer's code is longer than 3 (`code_for`), so it says so.
        assert "territory_code" in response.json()["missing"]
        with territory_scope(None), people_scope(None):
            assert not Invoice.objects.exists()

    def test_an_invoice_is_never_edited_or_deleted(self, org):
        client = person(org, "dms.invoice.view", "dms.invoice.create", "dms.invoice.void")
        url = self._url(org, client)
        assert client.patch(url, {"notes": "x"}, format="json").status_code == 405
        assert client.delete(url).status_code == 405

    def test_another_persons_invoice_is_not_found(self, org):
        owner_of_it = person(org, "dms.invoice.view")
        url = self._url(org, owner_of_it)
        stranger = person(org, "dms.invoice.view")
        assert owner_of_it.get(url).status_code == 200
        assert stranger.get(url).status_code == 404

    def test_a_standalone_invoice_is_seen_by_who_made_it(self, org):
        maker = person(org, "dms.invoice.view")
        with territory_scope(None), people_scope(None):
            theirs = Customer.objects.create(
                territory_id=org.dealer.pk, name="Mine Co", created_by_user_id=maker.user_id
            )
        url = f"{acc_base(org)}/invoices/{invoice_on(company=theirs, by=maker.user_id).pk}/"
        stranger = person(org, "dms.invoice.view")
        assert maker.get(url).status_code == 200
        assert stranger.get(url).status_code == 404

    def test_an_order_out_of_reach_cannot_be_invoiced(self, org):
        owner_of_it = person(org, "dms.order.view")
        order = self._confirmed(org, owner_of_it)
        stranger = person(org, "dms.invoice.view", "dms.invoice.create", "dms.order.view")
        for path in ("invoices/preview/", "invoices/"):
            response = stranger.post(
                f"{acc_base(org)}/{path}", {"order_id": str(order.pk)}, format="json"
            )
            assert response.status_code == 404, path
