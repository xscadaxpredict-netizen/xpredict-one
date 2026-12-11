"""
Sales checks its own permissions (`permissions/0029`, 2026-11-28).

Before, several Sales actions borrowed another action's permission: deleting
an enquiry was `dms.enquiry.close`, deleting a quote `dms.quotation.approve`,
voiding and paying out `dms.order.confirm`, follow-ups
`dms.enquiry.update`, editing a quote was checked as `create`. Each now has its
own. Every test here gives a person a role holding EVERYTHING for the action
except the one permission under test (refused, 403), then that one too
(allowed: whatever the endpoint answers next, never 403).
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_GSTIN, TEST_TENANT_ALIAS, a_customer, code_for
from core.accounts.models import User
from core.organizations.models import ActivationCode, Membership, Organization, TerritoryKind
from core.organizations.services import add_position, add_territory, grant_app_access, sign_up
from core.permissions.models import AppCode, Permission, Role, RolePermission
from products.dms.sales.models import (
    BankAccount,
    ConfirmedSite,
    Customer,
    Enquiry,
    Followup,
    Invoice,
    Quotation,
    SalesOrder,
)
from shared.base_models import people_scope, territory_scope

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]


@pytest.fixture
def tenant_db():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        yield
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def org(tenant_db):
    ActivationCode.objects.create(code="CODE-SALESPERM")
    result = sign_up(
        activation_code="CODE-SALESPERM",
        organization_name="Apex Motors",
        email="owner@apex.test",
        password="correct horse battery staple",
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    organization = Organization.objects.get(pk=result.organization.pk)
    organization.dealer = add_territory(
        organization=organization,
        kind=TerritoryKind.DEALER,
        name="Delhi Motors",
        gstin=TEST_GSTIN,
        code=code_for("Delhi Motors"),
    )
    organization.position = add_position(organization=organization, name="Sales Executive")
    return organization


def person(org, *codes):
    """Somebody at the dealership whose DMS role holds exactly `codes`."""
    role = Role.objects.create(
        app_id=AppCode.DMS,
        code=f"dms.test_{uuid.uuid4().hex[:8]}",
        name="Test",
        level="unit",
        summary="Test",
    )
    for code in codes:
        RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))
    user = User.objects.create_user(email=f"{uuid.uuid4().hex[:8]}@apex.test", password="x")
    membership = Membership.objects.create(user=user, organization=org)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=role,
        territories=[org.dealer],
        position=org.position,
    )
    client = APIClient()
    client.force_authenticate(user=user)
    client.user_id = user.id
    return client


def enquiry_of(org, client, **extra) -> Enquiry:
    """Their own enquiry, so the people test lets it through."""
    with territory_scope(None), people_scope(None):
        return Enquiry.objects.create(
            enquiry_no=f"ENQ/TEST/{uuid.uuid4().hex[:12]}",
            territory_id=org.dealer.pk,
            customer=a_customer(org.dealer.pk),
            created_by_user_id=client.user_id,
            **extra,
        )


def quote_on(enquiry, status="DRAFT", **extra) -> Quotation:
    with territory_scope(None), people_scope(None):
        return Quotation.objects.create(
            enquiry=enquiry,
            title="RO plant",
            quote_no=f"QT/TEST/{uuid.uuid4().hex[:12]}",
            status=status,
            **extra,
        )


def base(org) -> str:
    return f"/api/v1/orgs/{org.slug}/dms/sales"


def quote_payload(org, status="DRAFT") -> dict:
    with territory_scope(None), people_scope(None):
        bank = BankAccount.objects.create(
            territory_id=org.dealer.pk, bank_name="B", account_no="1", ifsc_code="I"
        )
    return {
        "title": "RO plant",
        "quote_no": "Q-1",
        "type": "STANDARD",
        "status": status,
        "from_details": {},
        "to_details": {},
        "selected_bank_id": str(bank.pk),
        "items": [
            {
                "description": "Plant",
                "base_price": "100.00",
                "margin": "10.00",
                "gst_rate": "18.00",
                "quantity": 1,
            }
        ],
    }


def refused_then_allowed(org, needs: str, holds: list[str], call) -> None:
    without = person(org, *holds)
    assert call(without).status_code == 403
    allowed = person(org, *holds, needs)
    assert call(allowed).status_code != 403


class TestEnquiries:
    def test_delete_needs_its_own_permission_not_close(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            return client.delete(f"{base(org)}/enquiries/{enquiry.pk}/")

        refused_then_allowed(
            org, "dms.enquiry.delete", ["dms.enquiry.view", "dms.enquiry.close"], call
        )

    def test_add_followup_needs_its_own_not_update(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            return client.post(
                f"{base(org)}/enquiries/{enquiry.pk}/followups/", {"remarks": "Call"}, format="json"
            )

        refused_then_allowed(
            org, "dms.enquiry.add_followup", ["dms.enquiry.view", "dms.enquiry.update"], call
        )

    def _followup(self, org, client):
        enquiry = enquiry_of(org, client)
        with territory_scope(None), people_scope(None):
            followup = Followup.objects.create(enquiry=enquiry, remarks="First")
        return f"{base(org)}/enquiries/{enquiry.pk}/followups/{followup.pk}/"

    def test_edit_followup_needs_its_own(self, org):
        refused_then_allowed(
            org,
            "dms.enquiry.edit_followup",
            ["dms.enquiry.view", "dms.enquiry.update"],
            lambda c: c.patch(self._followup(org, c), {"remarks": "Again"}, format="json"),
        )

    def test_delete_followup_needs_its_own(self, org):
        refused_then_allowed(
            org,
            "dms.enquiry.delete_followup",
            ["dms.enquiry.view", "dms.enquiry.update"],
            lambda c: c.delete(self._followup(org, c)),
        )


class TestQuotations:
    def test_a_new_quote_needs_create(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            return client.post(
                f"{base(org)}/enquiries/{enquiry.pk}/quotations/",
                quote_payload(org),
                format="json",
            )

        refused_then_allowed(org, "dms.quotation.create", ["dms.quotation.view"], call)

    def test_saving_over_a_quote_needs_update_not_create(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry)
            return client.post(
                f"{base(org)}/enquiries/{enquiry.pk}/quotations/?quote_id={quote.pk}",
                quote_payload(org),
                format="json",
            )

        refused_then_allowed(
            org, "dms.quotation.update", ["dms.quotation.view", "dms.quotation.create"], call
        )

    def test_sending_a_new_quote_needs_send(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            return client.post(
                f"{base(org)}/enquiries/{enquiry.pk}/quotations/",
                quote_payload(org, status="SENT"),
                format="json",
            )

        refused_then_allowed(
            org, "dms.quotation.send", ["dms.quotation.view", "dms.quotation.create"], call
        )

    def test_sending_a_draft_needs_send(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry, status="DRAFT")
            return client.post(
                f"{base(org)}/enquiries/{enquiry.pk}/quotations/?quote_id={quote.pk}",
                quote_payload(org, status="SENT"),
                format="json",
            )

        refused_then_allowed(
            org, "dms.quotation.send", ["dms.quotation.view", "dms.quotation.update"], call
        )

    def test_editing_a_quote_already_sent_is_refused_as_a_state_not_a_permission(self, org):
        # A sent quote is revised, never edited (2026-11-30): a 409 that says
        # so, never a 403 asking for `send`.
        client = person(org, "dms.quotation.view", "dms.quotation.update")
        enquiry = enquiry_of(org, client)
        quote = quote_on(enquiry, status="SENT")

        response = client.post(
            f"{base(org)}/enquiries/{enquiry.pk}/quotations/?quote_id={quote.pk}",
            quote_payload(org, status="SENT"),
            format="json",
        )

        assert response.status_code == 409, response.content
        assert response.json()["code"] == "quote_sent"

    def test_revise_needs_update(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry, status="SENT")
            return client.post(
                f"{base(org)}/enquiries/{enquiry.pk}/quotations/{quote.pk}/revise/",
                {"reason": "New price"},
                format="json",
            )

        refused_then_allowed(
            org, "dms.quotation.update", ["dms.quotation.view", "dms.quotation.create"], call
        )

    def test_delete_needs_its_own_permission_not_approve(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry)
            return client.delete(f"{base(org)}/enquiries/{enquiry.pk}/quotations/{quote.pk}/")

        refused_then_allowed(
            org, "dms.quotation.delete", ["dms.quotation.view", "dms.quotation.approve"], call
        )


def order_on(enquiry, quote, status="DRAFT"):
    """A sales order on `quote`, made directly (the service is tested elsewhere)."""
    with territory_scope(None), people_scope(None):
        # A confirmed order has its site (a database check).
        site = ConfirmedSite.objects.create(enquiry=enquiry) if status == "CONFIRMED" else None
        return SalesOrder.objects.create(
            enquiry=enquiry,
            quotation=quote,
            site=site,
            order_no=f"OC/TEST/{uuid.uuid4().hex[:12]}",
            order_type="STANDARD",
            status=status,
        )


class TestQuoteMoves:
    def test_reject_needs_its_own_not_update(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry, status="SENT")
            url = f"{base(org)}/enquiries/{enquiry.pk}/quotations/{quote.pk}/reject/"
            return client.post(url, {}, format="json")

        refused_then_allowed(
            org, "dms.quotation.reject", ["dms.quotation.view", "dms.quotation.update"], call
        )

    def test_reopen_is_sending_again(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry, status="REJECTED")
            url = f"{base(org)}/enquiries/{enquiry.pk}/quotations/{quote.pk}/reopen/"
            return client.post(url, {}, format="json")

        refused_then_allowed(
            org, "dms.quotation.send", ["dms.quotation.view", "dms.quotation.reject"], call
        )


class TestOrders:
    def test_convert_needs_order_create(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry, status="SENT")
            url = f"{base(org)}/enquiries/{enquiry.pk}/quotations/{quote.pk}/convert/"
            return client.post(url, {}, format="json")

        refused_then_allowed(
            org, "dms.order.create", ["dms.quotation.view", "dms.quotation.update"], call
        )

    def test_the_list_needs_order_view(self, org):
        refused_then_allowed(
            org,
            "dms.order.view",
            ["dms.quotation.view"],
            lambda c: c.get(f"{base(org)}/sales-orders/"),
        )

    def _order(self, org, client, status="DRAFT"):
        enquiry = enquiry_of(org, client)
        quote = quote_on(enquiry, status="SENT")
        return f"{base(org)}/sales-orders/{order_on(enquiry, quote, status).pk}/"

    def test_editing_a_draft_needs_order_update(self, org):
        refused_then_allowed(
            org,
            "dms.order.update",
            ["dms.order.view", "dms.order.create"],
            lambda c: c.patch(self._order(org, c), {"notes": "x"}, format="json"),
        )

    def test_deleting_a_draft_needs_order_delete(self, org):
        refused_then_allowed(
            org,
            "dms.order.delete",
            ["dms.order.view", "dms.order.update"],
            lambda c: c.delete(self._order(org, c)),
        )

    def test_confirm_needs_order_confirm(self, org):
        refused_then_allowed(
            org,
            "dms.order.confirm",
            ["dms.order.view", "dms.order.update"],
            lambda c: c.post(f"{self._order(org, c)}confirm/", {}, format="json"),
        )

    def test_void_needs_its_own_not_confirm(self, org):
        refused_then_allowed(
            org,
            "dms.order.void",
            ["dms.order.view", "dms.order.confirm"],
            lambda c: c.post(f"{self._order(org, c, 'CONFIRMED')}void/", {}, format="json"),
        )

    def test_another_persons_order_is_not_found(self, org):
        owner_of_it = person(org, "dms.order.view")
        url = self._order(org, owner_of_it)
        stranger = person(org, "dms.order.view")
        assert owner_of_it.get(url).status_code == 200
        assert stranger.get(url).status_code == 404


def invoice_on(order=None, company=None, by=None):
    """An issued invoice, made directly (the service is tested in test_invoices)."""
    with territory_scope(None), people_scope(None):
        return Invoice.objects.create(
            enquiry=order.enquiry if order else None,
            sales_order=order,
            company=company or (order.enquiry.customer if order else None),
            territory_id=(order.enquiry if order else company).territory_id,
            created_by_user_id=by,
            invoice_no=f"IN/T/{uuid.uuid4().hex[:8]}",
        )


class TestInvoices:
    """Invoices (`permissions/0032`, 2026-11-30): review and create, void -- each its own."""

    def _confirmed(self, org, client):
        enquiry = enquiry_of(org, client)
        return order_on(enquiry, quote_on(enquiry, status="CONFIRMED"), "CONFIRMED")

    def _url(self, org, client):
        return f"{base(org)}/invoices/{invoice_on(self._confirmed(org, client)).pk}/"

    def test_the_list_needs_invoice_view_not_order_view(self, org):
        refused_then_allowed(
            org, "dms.invoice.view", ["dms.order.view"], lambda c: c.get(f"{base(org)}/invoices/")
        )

    def test_the_review_needs_invoice_create(self, org):
        def call(client):
            order = self._confirmed(org, client)
            return client.post(
                f"{base(org)}/invoices/preview/", {"order_id": str(order.pk)}, format="json"
            )

        refused_then_allowed(
            org, "dms.invoice.create", ["dms.invoice.view", "dms.order.view"], call
        )

    def test_the_review_saves_nothing(self, org):
        client = person(org, "dms.invoice.view", "dms.invoice.create", "dms.order.view")
        order = self._confirmed(org, client)

        response = client.post(
            f"{base(org)}/invoices/preview/", {"order_id": str(order.pk)}, format="json"
        )

        assert response.status_code == 200, response.content
        assert response.json()["invoice_no"] == ""
        # The test dealer's code is longer than 3 (`code_for`), so it says so.
        assert "territory_code" in response.json()["missing"]
        with territory_scope(None), people_scope(None):
            assert not Invoice.objects.exists()

    def test_create_needs_invoice_create(self, org):
        def call(client):
            order = self._confirmed(org, client)
            return client.post(f"{base(org)}/invoices/", {"order_id": str(order.pk)}, format="json")

        refused_then_allowed(
            org, "dms.invoice.create", ["dms.invoice.view", "dms.order.view"], call
        )

    def test_an_invoice_is_never_edited_or_deleted(self, org):
        client = person(org, "dms.invoice.view", "dms.invoice.create", "dms.invoice.void")
        url = self._url(org, client)
        assert client.patch(url, {"notes": "x"}, format="json").status_code == 405
        assert client.delete(url).status_code == 405

    def test_void_needs_invoice_void_not_create(self, org):
        refused_then_allowed(
            org,
            "dms.invoice.void",
            ["dms.invoice.view", "dms.invoice.create"],
            lambda c: c.post(f"{self._url(org, c)}void/", {"reason": "x"}, format="json"),
        )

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
        url = f"{base(org)}/invoices/{invoice_on(company=theirs, by=maker.user_id).pk}/"
        stranger = person(org, "dms.invoice.view")
        assert maker.get(url).status_code == 200
        assert stranger.get(url).status_code == 404

    def test_an_order_out_of_reach_cannot_be_invoiced(self, org):
        owner_of_it = person(org, "dms.order.view")
        order = self._confirmed(org, owner_of_it)
        stranger = person(org, "dms.invoice.view", "dms.invoice.create", "dms.order.view")
        for path in ("invoices/preview/", "invoices/"):
            response = stranger.post(
                f"{base(org)}/{path}", {"order_id": str(order.pk)}, format="json"
            )
            assert response.status_code == 404, path

    def test_the_order_shows_its_invoice(self, org):
        client = person(org, "dms.order.view")
        order = self._confirmed(org, client)
        invoice = invoice_on(order)
        body = client.get(f"{base(org)}/sales-orders/{order.pk}/").json()
        assert body["invoice"] == {
            "id": str(invoice.pk), "invoice_no": invoice.invoice_no, "status": "SENT"
        }


class TestCompanyGstin:
    """A company carries its GSTIN (2026-11-30): checked, kept in capitals."""

    def test_a_valid_one_is_kept_in_capitals_and_a_bad_one_refused(self, org):
        client = person(org, "dms.customer.view", "dms.customer.create")
        url = f"{base(org)}/customers/directory/"

        bad = client.post(url, {"name": "Bad Co", "gstin": "27AAPFU0939F1ZX"}, format="json")
        good = client.post(url, {"name": "Good Co", "gstin": TEST_GSTIN.lower()}, format="json")

        assert bad.status_code == 422, bad.content
        assert good.status_code == 201, good.content
        assert good.json()["gstin"] == TEST_GSTIN
        with territory_scope(None), people_scope(None):
            assert Customer.all_territories.get(name="Good Co").gstin == TEST_GSTIN


class TestCommissions:
    def test_the_list_needs_commission_view_not_quotation_view(self, org):
        refused_then_allowed(
            org,
            "dms.commission.view",
            ["dms.quotation.view"],
            lambda c: c.get(f"{base(org)}/commissions/"),
        )

    def test_a_payout_needs_record_payout_not_confirm(self, org):
        def call(client):
            enquiry = enquiry_of(org, client)
            quote = quote_on(enquiry, commission_amount=500)
            return client.post(
                f"{base(org)}/commissions/record-payment/",
                {"type": "COMMISSION", "reference_id": str(quote.pk), "payment_ref": "UTR-1"},
                format="json",
            )

        refused_then_allowed(
            org,
            "dms.commission.record_payout",
            ["dms.commission.view", "dms.order.confirm"],
            call,
        )


class TestTechnoCommercial:
    def test_the_list_needs_its_own_view(self, org):
        refused_then_allowed(
            org,
            "dms.techno_commercial.view",
            ["dms.enquiry.view"],
            lambda c: c.get(f"{base(org)}/techno-commercial/"),
        )

    def test_delete_needs_its_own_not_quotation_update(self, org):
        refused_then_allowed(
            org,
            "dms.techno_commercial.delete",
            ["dms.techno_commercial.view", "dms.quotation.update", "dms.order.confirm"],
            lambda c: c.delete(f"{base(org)}/techno-commercial/{uuid.uuid4()}/"),
        )


class TestBankAccounts:
    def test_adding_one_needs_bank_account_create_not_confirm(self, org):
        refused_then_allowed(
            org,
            "dms.bank_account.create",
            ["dms.enquiry.view", "dms.order.confirm"],
            lambda c: c.post(f"{base(org)}/banks/", {}, format="json"),
        )

    def test_editing_one_needs_bank_account_update(self, org):
        refused_then_allowed(
            org,
            "dms.bank_account.update",
            ["dms.bank_account.view", "dms.order.confirm"],
            lambda c: c.patch(f"{base(org)}/banks/{uuid.uuid4()}/", {}, format="json"),
        )
