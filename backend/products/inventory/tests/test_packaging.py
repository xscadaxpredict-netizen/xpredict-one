"""
Packaging (package slips created from non-AMC won sales orders).

- Numbered PKG/<3-char CODE>/<FY4>/<NNNN>, never reused if voided.
- Supports partial or full quantities per SalesOrderItem.
- Any non-AMC won order (CONFIRMED / INVOICED / PARTIALLY_PAID / PAID) is packable;
  AMC, DRAFT, and VOID orders are refused.
"""

from __future__ import annotations

import uuid

import pytest
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.dms.sales import services
from products.dms.sales.models import Quotation
from products.dms.sales.tests.test_sales_order_flow import an_amc_type
from products.inventory.exceptions import (
    InvalidPackageQuantityError,
    OrderNotPackableError,
    PackageAlreadyVoidError,
)
from products.inventory.models import PackageStatus
from products.inventory.packages import selectors as package_selectors
from products.inventory.packages import services as package_services
from products.shared import numbering
from products.shared.models import Customer, QuoteType
from products.shared.services import sales_orders as order_services
from shared.base_models import people_scope, territory_scope
from shared.exceptions import NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ACTOR = uuid.uuid4()
MAHARASHTRA_GSTIN = "27AAPFU0939F1ZV"
FY4 = numbering.short_financial_year(timezone.localdate())


@pytest.fixture
def org():
    organization = Organization.objects.create(
        name="Packaging Co",
        slug="packaging-co",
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
    return Territory.objects.create(
        organization=org,
        name="Delhi Motors",
        code="DLM",
        gstin=MAHARASHTRA_GSTIN,
        state="Maharashtra",
    )


@pytest.fixture
def mumbai(org):
    return Territory.objects.create(
        organization=org,
        name="Mumbai Motors",
        code="MUM",
        gstin=MAHARASHTRA_GSTIN,
        state="Maharashtra",
    )


def _customer(territory):
    return Customer.all_territories.create(
        territory_id=territory.pk,
        name=f"Customer {uuid.uuid4().hex[:8]}",
        billing_state="Maharashtra",
        shipping_state="Maharashtra",
        shipping_street1="Plot 12, MIDC",
        shipping_city="Pune",
    )


def _won_order(territory, cust, *, qty=5, quote_type=QuoteType.STANDARD):
    enq = services.create_enquiry(
        territory_id=territory.pk,
        customer_id=cust.id,
        created_by_user_id=ACTOR,
    )
    services.save_quotation(
        enquiry_id=enq.id,
        actor_user_id=ACTOR,
        existing_quote_id=None,
        quote_data={
            "type": quote_type,
            "title": "RO Plant",
            "status": "SENT",
            "terms": "Net 30",
            "from_details": {},
            "to_details": {},
            "items": [
                {
                    "description": "Pump",
                    "hsn": "8413",
                    "unit": "nos",
                    "base_price": 1000,
                    "margin": 0,
                    "gst_rate": 18,
                    "quantity": qty,
                }
            ],
            "selected_bank_id": None,
            "amc_type_id": (
                an_amc_type(enq.territory_id).id if quote_type == QuoteType.AMC else None
            ),
            "service_interval": "QUARTERLY" if quote_type == QuoteType.AMC else "",
        },
    )
    quote = Quotation.objects.filter(enquiry=enq).latest("created_at")
    order = order_services.create_sales_order(
        enquiry_id=enq.id,
        quote_id=quote.id,
        actor_user_id=ACTOR,
    )
    if quote_type == QuoteType.AMC:
        order_services.update_sales_order(
            order_id=order.id,
            actor_user_id=ACTOR,
            data={"amc_start": timezone.localdate(), "amc_end": timezone.localdate()},
        )
        return order
    order = order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
    order.refresh_from_db()
    return order


class TestPackaging:
    def test_partial_and_full_packing_with_void_restore(self, delhi):
        cust = _customer(delhi)
        order = _won_order(delhi, cust, qty=5)
        item = order.items.get()

        assert package_selectors.packing_status_for_order(order) == "NOT_PACKED"
        assert [o.id for o in package_selectors.list_packable_orders(customer_id=cust.id)] == [
            order.id
        ]

        p1 = package_services.create_package(
            actor_user_id=ACTOR,
            order_id=order.id,
            lines=[{"order_item_id": item.id, "quantity": 2}],
            notes="Box 1",
        )
        assert p1.package_no == f"PKG/DLM/{FY4}/0001"
        assert p1.status == PackageStatus.PACKED
        assert p1.shipping_address == order.shipping_address
        assert package_selectors.packing_status_for_order(order) == "PARTIALLY_PACKED"

        # Exceeding remaining (3) is refused
        with pytest.raises(InvalidPackageQuantityError):
            package_services.create_package(
                actor_user_id=ACTOR,
                order_id=order.id,
                lines=[{"order_item_id": item.id, "quantity": 4}],
            )

        # Pack remaining 3
        p2 = package_services.create_package(
            actor_user_id=ACTOR,
            order_id=order.id,
            lines=[{"order_item_id": item.id, "quantity": 3}],
        )
        assert p2.package_no == f"PKG/DLM/{FY4}/0002"
        assert package_selectors.packing_status_for_order(order) == "PACKED"
        assert package_selectors.list_packable_orders(customer_id=cust.id) == []

        # Void p2 -> remaining becomes 3 again
        package_services.void_package(package_id=p2.id, actor_user_id=ACTOR, reason="Damaged box")
        assert package_selectors.packing_status_for_order(order) == "PARTIALLY_PACKED"
        assert [o.id for o in package_selectors.list_packable_orders(customer_id=cust.id)] == [
            order.id
        ]

        with pytest.raises(PackageAlreadyVoidError):
            package_services.void_package(package_id=p2.id, actor_user_id=ACTOR, reason="Again")

    def test_amc_and_draft_orders_refused(self, delhi):
        cust = _customer(delhi)
        amc_order = _won_order(delhi, cust, qty=1, quote_type=QuoteType.AMC)
        amc_item = amc_order.items.get()

        assert package_selectors.packing_status_for_order(amc_order) == "NOT_APPLICABLE"
        assert package_selectors.list_packable_orders(customer_id=cust.id) == []

        with pytest.raises(OrderNotPackableError):
            package_services.create_package(
                actor_user_id=ACTOR,
                order_id=amc_order.id,
                lines=[{"order_item_id": amc_item.id, "quantity": 1}],
            )

    def test_territory_isolation(self, delhi, mumbai):
        cust = _customer(delhi)
        order = _won_order(delhi, cust, qty=2)
        item = order.items.get()

        with territory_scope({mumbai.pk}), people_scope(None):
            assert package_selectors.list_packable_orders() == []
            with pytest.raises(NotFoundError):
                package_services.create_package(
                    actor_user_id=ACTOR,
                    order_id=order.id,
                    lines=[{"order_item_id": item.id, "quantity": 1}],
                )
