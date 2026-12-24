"""
THE DELIVERY CHALLAN (the owner, 2026-12-23: "proper government standard format").

GST Rule 55(1) says what it carries: a date and a CONSECUTIVE NUMBER OF AT MOST 16
CHARACTERS, one series per financial year; the consignor's and consignee's name, address
and GSTIN; HSN and description; quantity; taxable value; the tax, when the goods go out as
a supply; the place of supply; a signature. Rule 55(2): three copies -- consignee,
transporter, consigner (the paper prints them).

FROZEN WHEN THE GOODS LEAVE: the figures are worked out once, by the invoice's own maths,
and kept on the shipment (`Shipment.challan`), so a price or an address changed later never
changes a challan already on the road. What is learnt afterwards -- vehicle, LR, e-way
bill -- is the shipment's own and stays editable until it is delivered.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from core.organizations.identifiers import is_valid_territory_code
from core.organizations.models import Territory
from products.accounts.exceptions import InvoiceCodeNotThreeError
from products.accounts.models import InvoiceStatus
from products.accounts.receivables import services as receivable_services
from products.inventory.models import Package
from products.shared import numbering
from shared.exceptions import ConflictError, InvalidInputError

from .models import Shipment, TransportReason

#: Rule 138: goods worth more than this move with an e-way bill.
EWAY_BILL_ABOVE = Decimal("50000")


def next_number(territory_id, day: datetime.date) -> str:
    """DC/SIM/2627/0001 -- 16 characters, the invoice's shape, never used twice."""
    territory = Territory.objects.using("default").get(pk=territory_id)
    if not is_valid_territory_code(territory.code or ""):
        raise InvoiceCodeNotThreeError(territory.display_name, territory.code or "")
    head = f"DC/{territory.code}/{numbering.short_financial_year(day)}/"
    number = numbering.next_in_series(Shipment, "challan_no", head, territory_id)
    if len(number) > 16:
        raise ConflictError(
            f"{territory.display_name} has used all 9999 challan numbers this year.",
            code="challan_series_full",
        )
    return number


def _hsn(order_line) -> str:
    """The order line's HSN, else the one on the item now."""
    return order_line.hsn_code or (order_line.product.hsn_code if order_line.product_id else "")


def work_out(package: Package, *, reason: str, place_of_supply: str = "") -> dict:
    """
    Everything the challan says besides its number, date and transport. Refuses when
    something the rule asks for is missing AND can be filled in: our GSTIN, the place of
    supply, an item's HSN.
    """
    order = package.sales_order
    invoice = (
        order.invoices(manager="all_territories")
        .exclude(status=InvoiceStatus.VOID)
        .order_by("-created_at")
        .first()
    )
    # The whole order as its invoice would be; the package's lines are picked from it.
    paper, items = receivable_services.prepare_invoice(
        order_id=order.id,
        place_of_supply=place_of_supply or (invoice.place_of_supply if invoice else None) or None,
        shipping_address=package.shipping_address,
    )
    buyer_gstin = paper.buyer_gstin or (invoice.buyer_gstin if invoice else "")
    if not paper.seller_gstin:
        raise InvalidInputError(
            "A delivery challan needs your GSTIN. Add it on the territory in DMS settings, "
            "Territory Management.",
            code="seller_gstin_missing",
        )
    if not paper.place_of_supply_code:
        raise InvalidInputError("Pick the place of supply (state).", code="place_of_supply_missing")

    by_order_line = dict(zip([line.id for line in order.items.all()], items, strict=True))
    is_supply = reason in TransportReason.supplies()
    lines, no_hsn = [], []
    for packed in package.items(manager="all_territories").select_related("order_item__product"):
        line = by_order_line[packed.order_item_id]
        line.quantity = packed.quantity
        line.hsn_code = _hsn(packed.order_item)
        if not line.hsn_code and packed.order_item.product_id:
            no_hsn.append(line.description)
        if not is_supply:
            line.gst_rate = Decimal("0")  # not a supply: a value is declared, no tax
        lines.append(line)
    if no_hsn:
        raise InvalidInputError(
            f"Add the HSN code on the item first: {', '.join(no_hsn)}. A delivery challan "
            "must show it.",
            code="hsn_missing",
        )
    receivable_services.work_out_totals(paper, lines)

    return {
        "consignor": {
            "name": order.from_company_name or paper.seller_name,
            "address": order.from_address or paper.seller_address,
            "state": paper.seller_state,
            "state_code": paper.seller_state_code,
            "gstin": paper.seller_gstin,
            "pan": paper.seller_pan,
            "phone": order.from_phone or paper.seller_phone,
            "email": order.from_email or paper.seller_email,
        },
        "consignee": {
            "name": paper.buyer_name,
            "gstin": buyer_gstin,  # blank: unregistered
            "billing_address": paper.billing_address,
            "shipping_address": paper.shipping_address or paper.billing_address,
            "contact_person": paper.contact_person,
            "phone": paper.phone,
        },
        "place_of_supply": paper.place_of_supply,
        "place_of_supply_code": paper.place_of_supply_code,
        "is_supply": is_supply,
        "tax_mode": paper.tax_mode,
        "order_no": order.order_no,
        "order_date": order.order_date.isoformat(),
        "customer_reference": order.reference_no,
        "invoice_no": invoice.invoice_no if invoice else "",
        "invoice_date": invoice.invoice_date.isoformat() if invoice else None,
        "lines": [
            {
                "description": line.description,
                "hsn": line.hsn_code,
                "quantity": line.quantity,
                "unit": line.unit,
                "rate": str(line.rate),
                "taxable": str(line.taxable_amount),
                "gst_rate": str(line.gst_rate),
                "cgst": str(line.cgst_amount),
                "sgst": str(line.sgst_amount),
                "igst": str(line.igst_amount),
                "total": str(line.total_amount),
            }
            for line in lines
        ],
        "subtotal": str(paper.subtotal),
        "cgst": str(paper.cgst),
        "sgst": str(paper.sgst),
        "igst": str(paper.igst),
        "round_off": str(paper.round_off),
        "total": str(paper.total),
    }
