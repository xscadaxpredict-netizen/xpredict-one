"""
The rules for purchase orders: made, edited, sent, cancelled.
"""

from __future__ import annotations

import datetime
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from config.transactions import tenant_atomic
from core.organizations.identifiers import is_valid_territory_code
from core.organizations.models import Territory
from products.shared.exceptions import (
    PurchaseOrderCodeNotThreeError,
    PurchaseOrderEmptyLinesError,
    PurchaseOrderInvalidTransitionError,
    PurchaseOrderNotEditableError,
    PurchaseOrderNotFoundError,
    VendorNotFoundError,
)
from products.shared.models import (
    TERMS_DAYS,
    Customer,
    DeliveryType,
    ProductCatalog,
    PurchaseOrder,
    PurchaseOrderHistory,
    PurchaseOrderItem,
    PurchaseOrderStatus,
    SalesOrder,
    TaxMode,
    Vendor,
    terms_for_days,
)
from products.shared.numbering import next_in_series, short_financial_year
from products.shared.owners import OWNER_FIELD, set_owner
from products.shared.services.files import keep_files
from products.shared.services.items import assert_lines_fit
from products.shared.source import seen_here_q
from shared.exceptions import InvalidInputError

TWO_PLACES = Decimal("0.01")


def _actor_name(user_id: uuid.UUID | None) -> str:
    if not user_id:
        return ""
    from core.accounts.models import User

    user = User.objects.using("default").filter(pk=user_id).first()
    if not user:
        return ""
    full = f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip()
    return full or getattr(user, "email", "") or ""


def territory_from_snapshot(territory_id: uuid.UUID) -> dict[str, str]:
    territory = Territory.objects.using("default").get(pk=territory_id)
    parts = [
        getattr(territory, "address", ""),
        ", ".join(
            p
            for p in (
                getattr(territory, "city", ""),
                getattr(territory, "state", ""),
                getattr(territory, "pincode", ""),
            )
            if p
        ),
    ]
    return {
        "company_name": territory.display_name or "",
        "address": "\n".join(p for p in parts if p),
        "phone": getattr(territory, "phone", "") or "",
        "email": getattr(territory, "email", "") or "",
        "state": getattr(territory, "state", "") or "",
        "gst": getattr(territory, "gstin", "") or "",
        "pan": getattr(territory, "pan", "") or "",
    }


def _generate_po_number(territory_id: uuid.UUID, po_date: datetime.date) -> str:
    """PO/<3-char CODE>/<FY4>/<NNNN>, e.g. PO/DLM/2627/0001."""
    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise PurchaseOrderCodeNotThreeError(territory.display_name, code)
    head = f"PO/{code}/{short_financial_year(po_date)}/"
    return next_in_series(PurchaseOrder, "po_no", head, territory_id)


def compute_tax_and_totals(
    *,
    from_state: str,
    source_of_supply: str,
    lines: list[dict],
) -> tuple[str, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    same_state = bool(
        from_state
        and source_of_supply
        and from_state.strip().casefold() == source_of_supply.strip().casefold()
    )
    tax_mode = TaxMode.INTRA if (same_state or not source_of_supply) else TaxMode.INTER

    subtotal = Decimal("0.00")
    gst_sum = Decimal("0.00")
    for line in lines:
        qty = Decimal(str(line["quantity"]))
        rate = Decimal(str(line["rate"]))
        discount = Decimal(str(line.get("discount_pct") or 0))
        gst_rate = Decimal(str(line.get("gst_rate") if line.get("gst_rate") is not None else 18))
        taxable = (qty * rate * (Decimal("1") - discount / Decimal("100"))).quantize(
            TWO_PLACES, rounding=ROUND_HALF_UP
        )
        line_gst = (taxable * gst_rate / Decimal("100")).quantize(
            TWO_PLACES, rounding=ROUND_HALF_UP
        )
        subtotal += taxable
        gst_sum += line_gst

    if tax_mode == TaxMode.INTRA:
        cgst_total = (gst_sum / Decimal("2")).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        sgst_total = (gst_sum - cgst_total).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        igst_total = Decimal("0.00")
    else:
        cgst_total = Decimal("0.00")
        sgst_total = Decimal("0.00")
        igst_total = gst_sum.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    raw_total = subtotal + cgst_total + sgst_total + igst_total
    rounded = raw_total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    round_off = (rounded - raw_total).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_amount = (raw_total + round_off).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return tax_mode, subtotal, cgst_total, sgst_total, igst_total, round_off, total_amount


def _replace_po_items(po: PurchaseOrder, lines: list[dict]) -> None:
    product_ids = [line["product_id"] for line in lines if line.get("product_id")]
    # R3: an item new to this purchase order fits its territory; lines keep theirs.
    assert_lines_fit(
        product_ids,
        po.territory_id,
        kept=set(po.items.exclude(product_id=None).values_list("product_id", flat=True)),
    )
    po.items.all().delete()
    products = {
        str(p.pk): p for p in ProductCatalog.all_territories.filter(pk__in=product_ids)
    }
    for idx, line in enumerate(lines):
        pid = str(line["product_id"]) if line.get("product_id") else None
        product = products.get(pid) if pid else None
        PurchaseOrderItem.objects.create(
            territory_id=po.territory_id,
            created_by_user_id=po.created_by_user_id,
            purchase_order=po,
            product=product,
            item_name=(line.get("item_name") or (product.name if product else "")).strip(),
            description=(line.get("description") or "").strip(),
            hsn_code=(line.get("hsn_code") or (product.hsn_code if product else "")).strip(),
            unit=(line.get("unit") or (product.unit if product else "")).strip(),
            quantity=int(line["quantity"]),
            rate=Decimal(str(line["rate"])),
            discount_pct=Decimal(str(line.get("discount_pct") or 0)),
            gst_rate=Decimal(str(line.get("gst_rate") if line.get("gst_rate") is not None else 18)),
            sort_order=idx,
        )


def _apply_po_fields(
    po: PurchaseOrder,
    data: dict,
    vendor: Vendor | None,
    from_snap: dict[str, str],
) -> None:
    if vendor is not None:
        primary = vendor.primary_contact
        fallback_contact = (
            primary.name
            if primary
            else (
                " ".join(p for p in (vendor.salutation, vendor.first_name, vendor.last_name) if p)
            )
        )
        po.vendor = vendor
        po.vendor_name = (data.get("vendor_name") or vendor.company_name or vendor.name).strip()
        po.contact_person = (data.get("contact_person") or fallback_contact).strip()
        po.phone = (
            data.get("phone")
            or (primary.phone if primary else "")
            or vendor.mobile
            or vendor.work_phone
        ).strip()
        po.email = (data.get("email") or (primary.email if primary else "") or vendor.email).strip()
        po.vendor_gst = (data.get("vendor_gst") or vendor.gstin).strip().upper()
        po.vendor_pan = (data.get("vendor_pan") or vendor.pan).strip().upper()
        po.source_of_supply = (
            data.get("source_of_supply") or vendor.source_of_supply or vendor.billing_state or ""
        ).strip()
        po.vendor_billing_address = (
            data.get("vendor_billing_address") or vendor.address("billing")
        ).strip()
    else:
        po.vendor = None
        po.vendor_name = (data.get("vendor_name") or "").strip()
        po.contact_person = (data.get("contact_person") or "").strip()
        po.phone = (data.get("phone") or "").strip()
        po.email = (data.get("email") or "").strip()
        po.vendor_gst = (data.get("vendor_gst") or "").strip().upper()
        po.vendor_pan = (data.get("vendor_pan") or "").strip().upper()
        po.source_of_supply = (data.get("source_of_supply") or "").strip()
        po.vendor_billing_address = (data.get("vendor_billing_address") or "").strip()

    po.from_company_name = (data.get("from_company_name") or from_snap["company_name"]).strip()
    po.from_address = (data.get("from_address") or from_snap["address"]).strip()
    po.from_phone = (data.get("from_phone") or from_snap["phone"]).strip()
    po.from_email = (data.get("from_email") or from_snap["email"]).strip()
    po.from_state = (data.get("from_state") or from_snap["state"]).strip()
    po.from_gst = (data.get("from_gst") or from_snap["gst"]).strip()
    po.from_pan = (data.get("from_pan") or from_snap["pan"]).strip()

    po.po_date = data.get("po_date") or po.po_date or timezone.localdate()
    po.expected_delivery_date = data.get("expected_delivery_date")
    po.reference_no = (data.get("reference_no") or "").strip()
    # THE CREDIT PERIOD (2026-12-19): what the form says, else the terms picked,
    # else the vendor's. `payment_terms` follows it when it is a preset.
    credit_days = data.get("credit_days")
    if credit_days is None and data.get("payment_terms"):
        credit_days = TERMS_DAYS.get(data["payment_terms"])
    if credit_days is None and "credit_days" not in data and not data.get("payment_terms"):
        credit_days = vendor.credit_days if vendor else po.credit_days
    po.credit_days = credit_days
    po.payment_terms = (
        terms_for_days(credit_days)
        if credit_days is not None
        else (
            data.get("payment_terms")
            if data.get("payment_terms") is not None
            else (vendor.payment_terms if vendor else "")
        )
    )
    po.shipment_preference = (data.get("shipment_preference") or "").strip()
    po.delivery_type = data.get("delivery_type") or DeliveryType.ORGANIZATION

    delivery_customer_id = data.get("delivery_customer_id")
    if po.delivery_type == DeliveryType.CUSTOMER and delivery_customer_id:
        # What the order already names is kept as it is (an editor of the
        # order may not see it); a new pick is one they can see.
        customer = (
            po.delivery_customer
            if str(delivery_customer_id) == str(po.delivery_customer_id)
            else Customer.objects.filter(pk=delivery_customer_id).first()
        )
        po.delivery_customer = customer
        po.delivery_name = (
            data.get("delivery_name")
            or (customer.company_name or customer.name if customer else "")
        ).strip()
        po.delivery_address = (
            data.get("delivery_address")
            or (customer.address("shipping") or customer.address("billing") if customer else "")
        ).strip()
        po.delivery_phone = (
            data.get("delivery_phone")
            or (customer.mobile or customer.work_phone if customer else "")
        ).strip()
    else:
        po.delivery_customer = None
        po.delivery_name = (data.get("delivery_name") or from_snap["company_name"]).strip()
        po.delivery_address = (data.get("delivery_address") or from_snap["address"]).strip()
        po.delivery_phone = (data.get("delivery_phone") or from_snap["phone"]).strip()

    sales_order_id = data.get("sales_order_id")
    if sales_order_id and str(sales_order_id) == str(po.sales_order_id):
        pass  # kept as it is (2b-2c), as the delivery customer above
    else:
        po.sales_order = (
            SalesOrder.objects.filter(pk=sales_order_id).first() if sales_order_id else None
        )

    po.terms_and_conditions = (data.get("terms_and_conditions") or "").strip()
    po.notes = (data.get("notes") or "").strip()


def _locked(po_id: uuid.UUID | str) -> PurchaseOrder | None:
    """The order, locked, if the open app shows it (`products/shared/source.py`)."""
    return (
        PurchaseOrder.objects.select_for_update()
        .filter(seen_here_q(PurchaseOrder), pk=po_id)
        .first()
    )


@tenant_atomic
def create_purchase_order(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    data: dict,
    send_now: bool = False,
    files: list | None = None,
) -> PurchaseOrder:
    lines = data.get("items") or []
    if not lines:
        raise PurchaseOrderEmptyLinesError()
    vendor_id = data.get("vendor_id")
    vendor: Vendor | None = None
    if vendor_id:
        vendor = Vendor.objects.prefetch_related("contacts").filter(pk=vendor_id).first()
        if not vendor:
            raise VendorNotFoundError()

    po_date = data.get("po_date") or timezone.localdate()
    from_snap = territory_from_snapshot(territory_id)
    po = PurchaseOrder(
        territory_id=territory_id,
        created_by_user_id=actor_user_id,
        po_no=_generate_po_number(territory_id, po_date),
        po_date=po_date,
        status=PurchaseOrderStatus.SENT if send_now else PurchaseOrderStatus.DRAFT,
        sent_at=timezone.now() if send_now else None,
    )
    _apply_po_fields(po, data, vendor, from_snap)
    # ITS OWNER (2b-2b): the one the form named, checked by the view; else the
    # maker (`OwnedRecord.save()`).
    set_owner(po, data.get(OWNER_FIELD))

    tax_mode, subtotal, cgst, sgst, igst, round_off, total = compute_tax_and_totals(
        from_state=po.from_state,
        source_of_supply=po.source_of_supply,
        lines=lines,
    )
    po.tax_mode = tax_mode
    po.subtotal = subtotal
    po.cgst_total = cgst
    po.sgst_total = sgst
    po.igst_total = igst
    po.round_off = round_off
    po.total_amount = total
    po.save()

    _replace_po_items(po, lines)
    keep_files(files, actor_user_id=actor_user_id, purchase_order=po)
    PurchaseOrderHistory.objects.create(
        territory_id=territory_id,
        created_by_user_id=actor_user_id,
        purchase_order=po,
        action="SENT" if send_now else "CREATED",
        from_status="",
        to_status=po.status,
        actor_user_id=actor_user_id,
        actor_name=_actor_name(actor_user_id),
    )
    # Read back past the people test (2b-2b): the caller just acted on it, and
    # handing it to an owner they do not sit above must not turn the reply into a 500.
    return (
        PurchaseOrder.all_territories.select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items", "history", "attachments")
        .get(pk=po.pk)
    )


@tenant_atomic
def update_purchase_order(
    *,
    po_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    data: dict,
    files: list | None = None,
    remove_attachment_ids: list | None = None,
) -> PurchaseOrder:
    po = _locked(po_id)
    if not po:
        raise PurchaseOrderNotFoundError()
    if po.status != PurchaseOrderStatus.DRAFT:
        raise PurchaseOrderNotEditableError(po.status)

    lines = data.get("items")
    if lines is not None and not lines:
        raise PurchaseOrderEmptyLinesError()

    vendor_id = data.get("vendor_id") if "vendor_id" in data else po.vendor_id
    vendor: Vendor | None = None
    if vendor_id and str(vendor_id) == str(po.vendor_id):
        # THE ORDER KEEPS ITS OWN VENDOR (2026-12-11): somebody who may edit a
        # purchase order may not see its vendor (filed at another territory),
        # so an unchanged vendor is not looked up again. Picking a DIFFERENT
        # vendor still needs one they can see.
        vendor = po.vendor
    elif vendor_id:
        vendor = Vendor.objects.prefetch_related("contacts").filter(pk=vendor_id).first()
        if not vendor:
            raise VendorNotFoundError()

    from_snap = territory_from_snapshot(po.territory_id)
    _apply_po_fields(po, data, vendor, from_snap)
    # A NEW OWNER comes by editing (2b-2b), checked by the view.
    set_owner(po, data.get(OWNER_FIELD))

    if lines is not None:
        _replace_po_items(po, lines)
        calc_lines = lines
    else:
        calc_lines = [
            {
                "quantity": item.quantity,
                "rate": item.rate,
                "discount_pct": item.discount_pct,
                "gst_rate": item.gst_rate,
            }
            for item in po.items.all()
        ]

    tax_mode, subtotal, cgst, sgst, igst, round_off, total = compute_tax_and_totals(
        from_state=po.from_state,
        source_of_supply=po.source_of_supply,
        lines=calc_lines,
    )
    po.tax_mode = tax_mode
    po.subtotal = subtotal
    po.cgst_total = cgst
    po.sgst_total = sgst
    po.igst_total = igst
    po.round_off = round_off
    po.total_amount = total
    po.save()
    if remove_attachment_ids:
        po.attachments.filter(pk__in=remove_attachment_ids).delete()
    keep_files(files, actor_user_id=actor_user_id, purchase_order=po)

    PurchaseOrderHistory.objects.create(
        territory_id=po.territory_id,
        created_by_user_id=actor_user_id,
        purchase_order=po,
        action="UPDATED",
        from_status=po.status,
        to_status=po.status,
        actor_user_id=actor_user_id,
        actor_name=_actor_name(actor_user_id),
    )
    # Read back past the people test (2b-2b): the caller just acted on it, and
    # handing it to an owner they do not sit above must not turn the reply into a 500.
    return (
        PurchaseOrder.all_territories.select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items", "history", "attachments")
        .get(pk=po.pk)
    )


@tenant_atomic
def add_purchase_order_attachments(
    *, po_id: uuid.UUID | str, files: list, actor_user_id: uuid.UUID
) -> PurchaseOrder:
    """Attach files to an order later (its panel's Attach file) -- any status but cancelled."""
    po = _locked(po_id)
    if not po:
        raise PurchaseOrderNotFoundError()
    if po.status == PurchaseOrderStatus.CANCELLED:
        raise PurchaseOrderNotEditableError(po.status)
    if not files:
        raise InvalidInputError("Choose a file to attach.")
    keep_files(files, actor_user_id=actor_user_id, purchase_order=po)
    return (
        PurchaseOrder.all_territories.select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items", "history", "attachments")
        .get(pk=po.pk)
    )


@tenant_atomic
def send_purchase_order(*, po_id: uuid.UUID | str, actor_user_id: uuid.UUID) -> PurchaseOrder:
    po = _locked(po_id)
    if not po:
        raise PurchaseOrderNotFoundError()
    if po.status != PurchaseOrderStatus.DRAFT:
        raise PurchaseOrderInvalidTransitionError(
            f"Only draft purchase orders can be marked as sent (current: {po.status})."
        )
    if not po.items.exists():
        raise PurchaseOrderEmptyLinesError()
    po.status = PurchaseOrderStatus.SENT
    po.sent_at = timezone.now()
    po.save(update_fields=["status", "sent_at", "updated_at"])
    PurchaseOrderHistory.objects.create(
        territory_id=po.territory_id,
        created_by_user_id=actor_user_id,
        purchase_order=po,
        action="SENT",
        from_status=PurchaseOrderStatus.DRAFT,
        to_status=PurchaseOrderStatus.SENT,
        actor_user_id=actor_user_id,
        actor_name=_actor_name(actor_user_id),
    )
    # Read back past the people test (2b-2b): the caller just acted on it, and
    # handing it to an owner they do not sit above must not turn the reply into a 500.
    return (
        PurchaseOrder.all_territories.select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items", "history", "attachments")
        .get(pk=po.pk)
    )


@tenant_atomic
def cancel_purchase_order(
    *,
    po_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    reason: str = "",
) -> PurchaseOrder:
    po = _locked(po_id)
    if not po:
        raise PurchaseOrderNotFoundError()
    if po.status != PurchaseOrderStatus.SENT:
        raise PurchaseOrderInvalidTransitionError(
            f"Only sent purchase orders can be cancelled (current: {po.status})."
        )
    if po.goods_receives(manager="all_territories").exclude(status="VOID").exists():
        raise PurchaseOrderInvalidTransitionError(
            "Goods have been received on this purchase order. Void the receive first."
        )
    po.status = PurchaseOrderStatus.CANCELLED
    po.cancel_reason = (reason or "").strip()
    po.cancelled_at = timezone.now()
    po.save(update_fields=["status", "cancel_reason", "cancelled_at", "updated_at"])
    PurchaseOrderHistory.objects.create(
        territory_id=po.territory_id,
        created_by_user_id=actor_user_id,
        purchase_order=po,
        action="CANCELLED",
        from_status=PurchaseOrderStatus.SENT,
        to_status=PurchaseOrderStatus.CANCELLED,
        actor_user_id=actor_user_id,
        actor_name=_actor_name(actor_user_id),
        reason=po.cancel_reason,
    )
    # Read back past the people test (2b-2b): the caller just acted on it, and
    # handing it to an owner they do not sit above must not turn the reply into a 500.
    return (
        PurchaseOrder.all_territories.select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items", "history", "attachments")
        .get(pk=po.pk)
    )


@tenant_atomic
def delete_purchase_order(*, po_id: uuid.UUID | str) -> None:
    po = _locked(po_id)
    if not po:
        raise PurchaseOrderNotFoundError()
    if po.status != PurchaseOrderStatus.DRAFT:
        raise PurchaseOrderInvalidTransitionError(
            f"Only draft purchase orders can be deleted (current: {po.status})."
        )
    po.delete()
