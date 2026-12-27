"""
RECORD PAYMENT WITH A PROOF FILE (found 2026-12-16): with a file attached the
payment goes as a form, its allocations as JSON text -- and was refused,
"Allocations: This field is required", whatever was entered.
"""

from __future__ import annotations

import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from conftest import TEST_TENANT_ALIAS, a_customer, also_give
from core.organizations.models import Membership
from products.accounts.models import InvoiceStatus
from products.accounts.receivables import services as receivable_services
from products.dms.sales.tests.test_sales_permissions import (
    org,  # noqa: F401 -- a fixture
    person,
    tenant_db,  # noqa: F401 -- a fixture
)
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.mark.usefixtures("media")
def test_a_payment_with_a_proof_file_is_recorded(org):  # noqa: F811
    client = person(org, "dms.invoice.view", "dms.invoice.create")
    also_give(Membership.objects.get(user_id=client.user_id), "accounts")
    org.dealer.code = "DLM"  # an invoice number needs a 3-letter code
    org.dealer.save()
    with territory_scope(None), people_scope(None):
        buyer = a_customer(org.dealer.pk, name="Proof Buyer")
        buyer.shipping_state = buyer.billing_state = "Karnataka"
        buyer.created_by_user_id = client.user_id  # their own, so they may see it
        if hasattr(buyer, "owner_user_id"):
            buyer.owner_user_id = client.user_id
        buyer.save()
        invoice = receivable_services.create_invoice(
            actor_user_id=client.user_id,
            territory_id=org.dealer.pk,
            company_id=buyer.id,
            lines=[{"description": "Pump", "quantity": 1, "base_price": "1000", "gst_rate": 18}],
        )

    made = client.post(
        f"/api/v1/orgs/{org.slug}/accounts/payments/",
        {
            "amount": "500.00",
            "mode": "CASH",
            "deposit_kind": "CASH",
            "company_id": str(buyer.id),
            "allocations": json.dumps([{"invoice_id": str(invoice.id), "amount": "500.00"}]),
            "attachments": [SimpleUploadedFile("utr.pdf", b"%PDF", content_type="application/pdf")],
        },
        format="multipart",
    )

    assert made.status_code == 201, made.content
    assert [a["file_name"] for a in made.json()["attachments"]] == ["utr.pdf"]
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PARTIALLY_PAID
