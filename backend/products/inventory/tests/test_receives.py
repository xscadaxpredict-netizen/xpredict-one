# ruff: noqa: F811 -- the fixtures are imported from the Accounts bill tests
"""
PURCHASES BRING STOCK IN, ONCE (Inventory Step 2, 2026-12-23): the store receives a sent
purchase order's goods -- accepted ones enter stock, rejected ones do not -- or, when
nobody has, the bill brings them in. Never both.
"""

from __future__ import annotations

import datetime

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from products.accounts import services as accounts_services
from products.accounts.tests.test_bills import (  # noqa: F401 -- fixtures
    ACTOR,
    a_vendor,
    everywhere,
    nashik,
    org,
    person,
    pune,
)
from products.dms.purchase import receiving
from products.dms.purchase import services as purchase_services
from products.dms.purchase.exceptions import PurchaseOrderInvalidTransitionError
from products.dms.purchase.models import PurchaseOrder
from products.inventory import selectors, services
from products.inventory.exceptions import NotEnoughStockError
from products.inventory.models import GoodsReceive, MovementKind, StockBalance, StockMovement
from products.inventory.tests.test_sales_stock import sell, tracked
from shared.base_models import territory_scope
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = [
    pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS]),
    pytest.mark.usefixtures("everywhere"),
]


def on_hand(item) -> int:
    return StockBalance.objects.get(item=item).on_hand


def order(place, *lines):
    """`lines`: (item or None, quantity). A sent purchase order."""
    return purchase_services.create_purchase_order(
        territory_id=place.pk,
        actor_user_id=ACTOR,
        data={
            "vendor_id": a_vendor(place).id,
            "items": [
                {
                    "product_id": item.id if item else None,
                    "item_name": item.name if item else "Freight",
                    "quantity": quantity,
                    "rate": "900.00",
                }
                for item, quantity in lines
            ],
        },
        send_now=True,
    )


def receive(po, accepted, rejected=0, *, line=0, **extra):
    return services.receive_goods(
        purchase_order_id=po.id,
        lines=[
            {
                "purchase_order_item_id": list(po.items.all())[line].id,
                "accepted": accepted,
                "rejected": rejected,
                "reject_reason": "Broken" if rejected else "",
            }
        ],
        actor_user_id=ACTOR,
        **extra,
    )


def bill(place, po, number="V-1"):
    return accounts_services.create_bill(
        territory_id=place.pk, actor_user_id=ACTOR, purchase_order_id=po.id, vendor_bill_no=number
    )


class TestReceiving:
    def test_only_accepted_goods_enter_stock_and_rejected_stay_pending(self, pune):
        item = tracked(opening=1)
        po = order(pune, (item, 10))
        grn = receive(po, 6, 1)

        assert on_hand(item) == 7
        row = StockMovement.objects.get(source_type="receive", source_id=grn.id)
        assert (row.kind, row.quantity, row.source_number) == (
            MovementKind.RECEIVE,
            6,
            grn.receive_no,
        )
        assert grn.receive_no.startswith("GRN/")
        assert grn.territory_id == pune.pk
        assert receiving.receive_status(po) == receiving.PARTIALLY_RECEIVED

        receive(po, 4)  # three more, and the replacement for the broken one
        assert on_hand(item) == 11
        assert receiving.receive_status(po) == receiving.RECEIVED
        assert selectors.receivable_orders() == []

    def test_never_more_than_pending(self, pune):
        item = tracked(opening=0)
        po = order(pune, (item, 5))
        receive(po, 3)

        with pytest.raises(InvalidInputError, match="only 2 still to receive"):
            receive(po, 3)
        assert on_hand(item) == 3

    def test_a_rejection_needs_a_reason_and_the_date_is_not_in_the_future(self, pune):
        po = order(pune, (tracked(opening=0), 5))
        line = po.items.first()
        with pytest.raises(InvalidInputError, match="say why"):
            services.receive_goods(
                purchase_order_id=po.id,
                lines=[{"purchase_order_item_id": line.id, "accepted": 0, "rejected": 1}],
                actor_user_id=ACTOR,
            )
        with pytest.raises(InvalidInputError, match="future"):
            receive(po, 1, receive_date=timezone.localdate() + datetime.timedelta(days=1))

    def test_hand_typed_lines_are_not_received(self, pune):
        item = tracked(opening=0)
        po = order(pune, (item, 2), (None, 1))
        with pytest.raises(InvalidInputError, match="only the goods"):
            receive(po, 1, line=1)
        receive(po, 2)
        assert receiving.receive_status(po) == receiving.RECEIVED

    def test_void_takes_the_goods_out_unless_they_are_sold(self, pune):
        item = tracked(opening=0)
        first, second = order(pune, (item, 5)), order(pune, (item, 5))
        grn = receive(first, 5)
        services.void_goods_receive(receive_id=grn.id, actor_user_id=ACTOR, reason="Wrong order")
        assert on_hand(item) == 0
        assert receiving.receive_status(first) == receiving.NOT_RECEIVED

        sold = receive(second, 5)
        sell(pune, item, 3)
        with pytest.raises(NotEnoughStockError):
            services.void_goods_receive(receive_id=sold.id, actor_user_id=ACTOR, reason="Oops")
        assert on_hand(item) == 2

    def test_a_received_order_is_not_cancelled(self, pune):
        po = order(pune, (tracked(opening=0), 5))
        receive(po, 1)
        with pytest.raises(PurchaseOrderInvalidTransitionError, match="Void the receive"):
            purchase_services.cancel_purchase_order(po_id=po.id, actor_user_id=ACTOR)

    def test_an_online_store_order_brings_nothing_in(self, pune):
        """Its checkout files the customer's order as a purchase order."""
        item = tracked(opening=0)
        po = order(pune, (item, 5))
        PurchaseOrder.all_territories.filter(id=po.id).update(reference_no="ECOMMERCE")

        assert selectors.receivable_orders() == []
        assert selectors.incoming_by_item([item.id]) == {}
        with pytest.raises(InvalidInputError):
            receive(po, 1)


class TestBills:
    def test_a_bill_brings_in_goods_nobody_received_and_its_void_takes_them_out(self, pune):
        item = tracked(opening=0)
        po = order(pune, (item, 4))
        made = bill(pune, po)

        assert on_hand(item) == 4
        assert receiving.receive_status(po) == receiving.RECEIVED
        assert GoodsReceive.objects.get(purchase_order=po).bill_no == made.bill_no

        accounts_services.void_bill(bill_id=made.id, actor_user_id=ACTOR, reason="Typo")
        assert on_hand(item) == 0
        assert receiving.receive_status(po) == receiving.NOT_RECEIVED

    def test_received_goods_are_not_counted_again_by_the_bill(self, pune):
        item = tracked(opening=0)
        po = order(pune, (item, 10))
        grn = receive(po, 6)
        bill(pune, po)
        assert on_hand(item) == 6

        receive(po, 4)  # the rest arrives after the bill
        assert on_hand(item) == 10
        with pytest.raises(ConflictError, match="Void the bill first"):
            services.void_goods_receive(receive_id=grn.id, actor_user_id=ACTOR, reason="x")

    def test_a_standalone_bill_brings_in_its_tracked_items_only(self, pune):
        item = tracked(opening=0)
        accounts_services.create_bill(
            territory_id=pune.pk,
            actor_user_id=ACTOR,
            vendor_id=a_vendor(pune).id,
            vendor_bill_no="S-1",
            items=[
                {"product_id": item.id, "item_name": item.name, "quantity": 3, "rate": "900"},
                {"item_name": "Electricity", "quantity": 1, "rate": "500"},
            ],
        )
        assert on_hand(item) == 3
        assert GoodsReceive.objects.get().lines.count() == 1


class TestReads:
    def test_incoming_counts_what_is_ordered_and_not_accepted(self, pune):
        item = tracked(opening=0)
        receive(order(pune, (item, 10)), 6, 1)

        row = next(r for r in selectors.stock_on_hand() if r["item_id"] == item.id)
        assert (row["on_hand"], row["incoming"]) == (6, 4)

    def test_stock_summary(self, pune):
        item = tracked(opening=4, cost="1000.00")
        void = sell(pune, item, 1)
        accounts_services.void_invoice(invoice_id=void.id, actor_user_id=ACTOR, reason="Typo")
        sell(pune, item, 3)

        summary = selectors.stock_summary()
        row = summary["rows"][0]
        assert (row["quantity_in"], row["quantity_out"], row["closing"]) == (5, 4, 1)
        assert summary["total_value"] == 1000

    def test_the_past_is_valued_as_it_was(self, pune):
        item = tracked(opening=4)
        StockMovement.objects.filter(item=item).update(movement_date=datetime.date(2026, 4, 1))
        sell(pune, item, 3)
        yesterday = timezone.localdate() - datetime.timedelta(days=1)

        row = selectors.stock_summary(date_to=yesterday)["rows"][0]
        assert row["closing"] == 4


class TestEndpoints:
    def client(self, email):
        client = APIClient()
        client.force_authenticate(user=User.objects.get(email=email))
        return client

    def test_pending_receive_and_home(self, org, pune):
        item = tracked(opening=0)
        po = order(pune, (item, 5))
        base = f"/api/v1/orgs/{org.slug}/inventory"
        client = self.client("owner@apex.test")

        pending = client.get(f"{base}/receivable-orders/").json()
        assert [p["po_no"] for p in pending] == [po.po_no]
        line = pending[0]["lines"][0]
        assert line["pending"] == 5
        made = client.post(
            f"{base}/receives/",
            {
                "purchase_order_id": str(po.id),
                "challan_no": "DC-9",
                "lines": [
                    {"purchase_order_item_id": line["purchase_order_item_id"], "accepted": 2}
                ],
            },
            format="json",
        )
        assert made.status_code == 201, made.content
        assert made.json()["lines"][0]["accepted"] == 2
        shown = client.get(f"/api/v1/orgs/{org.slug}/procurement/purchase-orders/{po.id}/").json()
        assert shown["receive_status"] == "PARTIALLY_RECEIVED"
        assert shown["received"][0]["accepted"] == 2
        home = client.get(f"{base}/dashboard/").json()
        assert (home["to_receive_orders"], home["to_receive_units"]) == (1, 3)
        for path in ("reports/stock-summary/", "receives/"):
            assert client.get(f"{base}/{path}").status_code == 200

    def test_another_dealers_receive_is_out_of_reach(self, pune, nashik):
        grn = receive(order(pune, (tracked(opening=0), 5)), 1)

        with territory_scope(frozenset({nashik.pk})):
            assert selectors.get_receive(receive_id=grn.id) is None
            assert selectors.receivable_orders() == []
        with territory_scope(frozenset({pune.pk})):
            assert selectors.get_receive(receive_id=grn.id) is not None
