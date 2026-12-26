"""
A QUOTE LINE NAMES ITS ITEM; THE DESCRIPTION IS OPTIONAL (the owner, 2026-12-02).

- A line picking an item stores the item's name (`item_name`), taken by the
  server from the item -- whatever the client sends is not used.
- Its description may then be left empty; a line with no item needs one.
- Converting to a sales order copies the name; an order's lines follow the
  same rule when edited.
"""

from __future__ import annotations

import pytest

from conftest import TEST_TENANT_ALIAS
from products.dms.sales.models import QuotationItem
from products.dms.sales.tests.test_sales_order_flow import (
    ACTOR,
    LINE,
    delhi,  # noqa: F401 -- a fixture
    new_enquiry,
    save_quote,
)
from products.shared.models import ProductCatalog, SalesOrderItem
from products.shared.services import sales_orders as order_services
from shared.exceptions import InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def membrane(territory) -> ProductCatalog:
    return ProductCatalog.objects.create(
        territory_id=territory.pk, name="RO Membrane 4040", base_price=8500
    )


def item_line(product, **extra) -> dict:
    return {**LINE, "product_id": product.id, "description": "", **extra}


class TestQuoteLines:
    def test_an_item_line_needs_no_description_and_keeps_the_items_name(self, delhi):  # noqa: F811
        product = membrane(delhi)
        quote = save_quote(new_enquiry(delhi), items=[item_line(product, item_name="Forged")])

        line = QuotationItem.objects.get(quotation=quote)
        assert line.item_name == "RO Membrane 4040"  # the server's, not the client's
        assert line.description == ""

    def test_a_line_with_neither_item_nor_description_is_refused(self, delhi):  # noqa: F811
        enquiry = new_enquiry(delhi)
        with pytest.raises(InvalidInputError) as refused:
            save_quote(enquiry, items=[dict(LINE), {**LINE, "description": "  "}])
        assert "Line 2" in str(refused.value)

    def test_a_custom_line_keeps_its_description_and_has_no_item_name(self, delhi):  # noqa: F811
        quote = save_quote(new_enquiry(delhi))
        line = QuotationItem.objects.get(quotation=quote)
        assert line.item_name == ""
        assert line.description == "Plant"


class TestOrderLines:
    def test_convert_copies_the_items_name(self, delhi):  # noqa: F811
        product = membrane(delhi)
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, items=[item_line(product)])

        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )

        line = SalesOrderItem.objects.get(sales_order=order)
        assert line.item_name == "RO Membrane 4040"
        assert line.description == ""

    def test_an_order_edit_follows_the_same_rule(self, delhi):  # noqa: F811
        product = membrane(delhi)
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )

        order_services.update_sales_order(
            order_id=order.id, actor_user_id=ACTOR, items=[item_line(product)]
        )
        assert SalesOrderItem.objects.get(sales_order=order).item_name == "RO Membrane 4040"

        with pytest.raises(InvalidInputError):
            order_services.update_sales_order(
                order_id=order.id, actor_user_id=ACTOR, items=[{**LINE, "description": ""}]
            )
