# ruff: noqa: F811 -- the fixtures are imported from the packaging tests
"""
SHIPMENTS AND RESERVED STOCK (Inventory Step 3, 2026-12-23). A shipment records how a
package went out and moves no stock; a confirmed sales order reserves its items until
its invoice takes them out.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest

from conftest import TEST_TENANT_ALIAS
from products.inventory import selectors, services
from products.inventory.api.package_serializers import PackageReadSerializer
from products.inventory.models import ShipmentStatus, StockMovement
from products.inventory.packages import services as package_services
from products.inventory.tests.test_packaging import (  # noqa: F401 -- fixtures
    ACTOR,
    _customer,
    _won_order,
    delhi,
    org,
)
from products.inventory.tests.test_sales_stock import on_hand, tracked
from products.shared.models import ProductCatalog, SalesOrderItem
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


@pytest.fixture
def order(delhi):
    return _won_order(delhi, _customer(delhi), qty=3)


@pytest.fixture
def package(order):
    line = order.items.get()
    return package_services.create_package(
        actor_user_id=ACTOR,
        order_id=order.id,
        lines=[{"order_item_id": line.id, "quantity": line.quantity}],
    )


class TestShipments:
    def test_ship_then_deliver_moves_no_stock(self, package):
        shipment = services.ship_package(
            package_id=package.id, actor_user_id=ACTOR, transporter="VRL", lr_no="LR-9"
        )
        assert selectors.live_shipment(selectors.shippable_packages().get()) == shipment
        with pytest.raises(ConflictError, match="already shipped"):
            services.ship_package(package_id=package.id, actor_user_id=ACTOR)

        done = services.deliver_shipment(
            shipment_id=shipment.id, actor_user_id=ACTOR, received_by="Ravi"
        )
        assert done.status == ShipmentStatus.DELIVERED
        with pytest.raises(ConflictError):
            services.cancel_shipment(shipment_id=shipment.id, actor_user_id=ACTOR)
        with pytest.raises(ConflictError):
            services.update_transport(shipment_id=shipment.id, actor_user_id=ACTOR, lr_no="2")
        assert not StockMovement.objects.exists()

    def test_a_cancelled_challan_keeps_its_number_and_frees_the_package(self, package):
        first = services.ship_package(package_id=package.id, actor_user_id=ACTOR)
        with pytest.raises(ConflictError, match="Cancel the shipment"):
            services.void_package(package_id=package.id, actor_user_id=ACTOR, reason="x")

        services.cancel_shipment(shipment_id=first.id, actor_user_id=ACTOR)
        again = services.ship_package(package_id=package.id, actor_user_id=ACTOR)
        assert first.challan_no.endswith("/0001")
        assert again.challan_no.endswith("/0002")

        services.cancel_shipment(shipment_id=again.id, actor_user_id=ACTOR)
        services.void_package(package_id=package.id, actor_user_id=ACTOR, reason="x")
        assert not selectors.shippable_packages().exists()

    def test_dates_run_forward_and_an_unknown_package_is_not_found(self, package):
        before = package.package_date - datetime.timedelta(days=1)
        with pytest.raises(InvalidInputError):
            services.ship_package(package_id=package.id, actor_user_id=ACTOR, shipped_on=before)
        with pytest.raises(NotFoundError):
            services.ship_package(package_id=ACTOR, actor_user_id=ACTOR)


class TestDeliveryChallan:
    """GST Rule 55: what the paper must carry."""

    def test_it_carries_both_parties_hsn_value_tax_and_a_16_character_number(self, package):
        shipment = services.ship_package(package_id=package.id, actor_user_id=ACTOR)
        paper = shipment.challan

        assert shipment.challan_no.startswith("DC/DLM/")
        assert len(shipment.challan_no) == 16
        assert paper["consignor"]["gstin"]
        assert paper["consignor"]["state_code"] == "27"
        assert paper["consignee"]["name"]
        assert paper["place_of_supply_code"] == "27"
        line = paper["lines"][0]
        assert (line["description"], line["hsn"], line["quantity"]) == ("Pump", "8413", 3)
        # 3 x 1000 within the state: CGST 9% + SGST 9%.
        assert (paper["subtotal"], paper["cgst"], paper["sgst"]) == ("3000.00", "270.00", "270.00")
        assert Decimal(paper["total"]) == 3540

    def test_goods_not_sold_carry_a_value_and_no_tax(self, package):
        shipment = services.ship_package(
            package_id=package.id, actor_user_id=ACTOR, reason="JOB_WORK"
        )
        assert Decimal(shipment.challan["total"]) == 3000
        assert Decimal(shipment.challan["cgst"]) == 0

    def test_it_is_frozen_but_the_transport_is_not(self, package, order):
        shipment = services.ship_package(package_id=package.id, actor_user_id=ACTOR)
        order.items.update(locked_base_price=1)
        services.update_transport(
            shipment_id=shipment.id,
            actor_user_id=ACTOR,
            vehicle_no="mh12ab1234",
            eway_bill_no="1234 5678 9012",
        )
        shipment.refresh_from_db()
        assert Decimal(shipment.challan["total"]) == 3540
        assert (shipment.vehicle_no, shipment.eway_bill_no) == ("MH12AB1234", "123456789012")
        with pytest.raises(InvalidInputError, match="12 digits"):
            services.update_transport(
                shipment_id=shipment.id, actor_user_id=ACTOR, eway_bill_no="123"
            )

    def test_an_item_without_an_hsn_is_asked_for_first(self, package, order):
        item = tracked(opening=4)  # made with no HSN
        order.items.update(product=item, hsn_code="")
        with pytest.raises(InvalidInputError, match="HSN"):
            services.ship_package(package_id=package.id, actor_user_id=ACTOR)

        ProductCatalog.all_territories.filter(id=item.id).update(hsn_code="8413")
        shipment = services.ship_package(package_id=package.id, actor_user_id=ACTOR)
        assert shipment.challan["lines"][0]["hsn"] == "8413"


def test_a_package_line_says_the_items_name(order):
    """A picked item's line has a name and often no description of its own."""
    order.items.update(item_name="STP machine", description="")
    line = order.items.get()
    package = package_services.create_package(
        actor_user_id=ACTOR,
        order_id=order.id,
        lines=[{"order_item_id": line.id, "quantity": 1}],
    )
    package.items.update(description="")  # as packages made before 2026-12-23 are

    shown = PackageReadSerializer(selectors.shippable_packages().get()).data
    assert shown["items"][0]["description"] == "STP machine"


def test_a_confirmed_order_reserves_stock_and_leaves_itself_out(order):
    item = tracked(opening=4)
    SalesOrderItem.all_territories.filter(sales_order=order).update(product=item)

    row = next(r for r in selectors.stock_on_hand() if r["item_id"] == item.id)
    assert (row["on_hand"], row["committed"], row["available"]) == (4, 3, 1)
    assert on_hand(item) == 4
    own = selectors.sellable_stock(except_order_id=order.id)
    assert own == [{"item_id": str(item.id), "on_hand": 4, "available": 4}]
