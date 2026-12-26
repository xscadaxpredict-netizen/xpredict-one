"""
Purchase module tests: Vendors & Purchase Orders.

- Vendor CRUD, primary contact, duplicate name rejection, Active/Inactive status.
- PurchaseOrder numbering PO/<3-char CODE>/<FY4>/<NNNN>.
- PurchaseOrder lifecycle: DRAFT -> SENT -> CANCELLED, plus hard DELETE on DRAFT.
- GST calculation: INTRA (CGST + SGST) vs INTER (IGST).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.shared.exceptions import (
    DuplicateVendorNameError,
    PurchaseOrderInvalidTransitionError,
    PurchaseOrderNotEditableError,
)
from products.shared.models import PurchaseOrderStatus, TaxMode, VendorStatus
from products.shared.numbering import short_financial_year
from products.shared.selectors import purchase_orders as po_selectors
from products.shared.selectors import vendors as vendor_selectors
from products.shared.services import purchase_orders as po_services
from products.shared.services import vendors as vendor_services
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ACTOR = uuid.uuid4()
MAHARASHTRA_GSTIN = "27AAPFU0939F1ZV"
FY4 = short_financial_year(timezone.localdate())


@pytest.fixture
def org():
    organization = Organization.objects.create(
        name="Purchase Co",
        slug="purchase-co",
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
def pune(org):
    return Territory.objects.create(
        organization=org,
        name="Pune Motors",
        code="PUN",
        gstin=MAHARASHTRA_GSTIN,
        state="Maharashtra",
    )


def test_vendor_crud_contacts_and_status(pune):
    vendor = vendor_services.create_vendor(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        data={
            "name": "Apex Pumps Pvt Ltd",
            "company_name": "Apex Pumps Pvt Ltd",
            "gstin": "27AAACA1234A1Z5",
            "source_of_supply": "Maharashtra",
            "contacts": [
                {
                    "first_name": "Ravi",
                    "last_name": "Kumar",
                    "mobile": "9876543210",
                    "is_primary": True,
                },
                {"first_name": "Meena", "email": "meena@apex.test"},
            ],
        },
    )
    assert vendor.status == VendorStatus.ACTIVE
    assert vendor.contacts.count() == 2
    assert vendor.primary_contact is not None
    assert vendor.primary_contact.first_name == "Ravi"

    with pytest.raises(DuplicateVendorNameError):
        vendor_services.create_vendor(
            territory_id=pune.pk,
            actor_user_id=ACTOR,
            data={"name": "Apex Pumps Pvt Ltd"},
        )

    inactive = vendor_services.set_vendor_status(vendor_id=vendor.id, status=VendorStatus.INACTIVE)
    assert inactive.status == VendorStatus.INACTIVE
    assert vendor_selectors.list_vendors(status=VendorStatus.ACTIVE).count() == 0


def test_purchase_order_lifecycle_and_gst(pune):
    local_vendor = vendor_services.create_vendor(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        data={"name": "Local Spares", "source_of_supply": "Maharashtra"},
    )
    inter_vendor = vendor_services.create_vendor(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        data={"name": "Gujarat Motors", "source_of_supply": "Gujarat"},
    )

    po1 = po_services.create_purchase_order(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        data={
            "vendor_id": local_vendor.id,
            "items": [
                {
                    "item_name": "Dosing Pump",
                    "hsn_code": "8413",
                    "quantity": 2,
                    "rate": "1000.00",
                    "gst_rate": "18.00",
                }
            ],
        },
    )
    assert po1.po_no == f"PO/PUN/{FY4}/0001"
    assert po1.status == PurchaseOrderStatus.DRAFT
    assert po1.tax_mode == TaxMode.INTRA
    assert po1.subtotal == Decimal("2000.00")
    assert po1.cgst_total == Decimal("180.00")
    assert po1.sgst_total == Decimal("180.00")
    assert po1.igst_total == Decimal("0.00")
    assert po1.total_amount == Decimal("2360.00")

    po1 = po_services.update_purchase_order(
        po_id=po1.id,
        actor_user_id=ACTOR,
        data={
            "vendor_id": inter_vendor.id,
            "items": [
                {
                    "item_name": "Dosing Pump",
                    "hsn_code": "8413",
                    "quantity": 1,
                    "rate": "1000.00",
                    "gst_rate": "18.00",
                }
            ],
        },
    )
    assert po1.tax_mode == TaxMode.INTER
    assert po1.cgst_total == Decimal("0.00")
    assert po1.igst_total == Decimal("180.00")
    assert po1.total_amount == Decimal("1180.00")

    po1 = po_services.send_purchase_order(po_id=po1.id, actor_user_id=ACTOR)
    assert po1.status == PurchaseOrderStatus.SENT
    assert po1.sent_at is not None

    with pytest.raises(PurchaseOrderNotEditableError):
        po_services.update_purchase_order(po_id=po1.id, actor_user_id=ACTOR, data={"notes": "nope"})

    with pytest.raises(PurchaseOrderInvalidTransitionError):
        po_services.delete_purchase_order(po_id=po1.id)

    po1 = po_services.cancel_purchase_order(
        po_id=po1.id, actor_user_id=ACTOR, reason="Vendor out of stock"
    )
    assert po1.status == PurchaseOrderStatus.CANCELLED
    assert po1.cancel_reason == "Vendor out of stock"
    assert po1.history.count() == 4


def test_delete_draft_purchase_order(pune):
    vendor = vendor_services.create_vendor(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        data={"name": "Draft Vendor", "source_of_supply": "Maharashtra"},
    )
    po = po_services.create_purchase_order(
        territory_id=pune.pk,
        actor_user_id=ACTOR,
        data={
            "vendor_id": vendor.id,
            "items": [{"item_name": "Valve", "quantity": 1, "rate": "500.00", "gst_rate": "18.00"}],
        },
    )
    po_id = po.id
    po_services.delete_purchase_order(po_id=po_id)
    assert po_selectors.get_purchase_order(po_id=po_id) is None
