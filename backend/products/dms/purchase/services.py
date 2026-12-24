"""Business logic for DMS Purchase (Vendors & Purchase Orders)."""

from __future__ import annotations

import datetime
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError
from django.utils import timezone

from config.transactions import tenant_atomic
from core.organizations.identifiers import is_valid_territory_code
from core.organizations.models import Territory
from products.dms.owners import OWNER_FIELD, set_owner
from products.dms.sales.models import Customer, ProductCatalog, SalesOrder, TaxMode
from products.dms.sales.services import _invoice_fy, _next_in_series, assert_lines_fit
from shared.exceptions import InvalidInputError

from .exceptions import (
    DuplicateVendorNameError,
    PurchaseOrderCodeNotThreeError,
    PurchaseOrderEmptyLinesError,
    PurchaseOrderInvalidTransitionError,
    PurchaseOrderNotEditableError,
    PurchaseOrderNotFoundError,
    VendorNotFoundError,
)
from .models import (
    TERMS_DAYS,
    DeliveryType,
    PurchaseOrder,
    PurchaseOrderAttachment,
    PurchaseOrderHistory,
    PurchaseOrderItem,
    PurchaseOrderStatus,
    Vendor,
    VendorContact,
    VendorStatus,
    terms_for_days,
)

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


def _territory_from_snapshot(territory_id: uuid.UUID) -> dict[str, str]:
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
    head = f"PO/{code}/{_invoice_fy(po_date)}/"
    return _next_in_series(PurchaseOrder, "po_no", head, territory_id)


def _sync_vendor_contacts(vendor: Vendor, contacts_data: list[dict] | None) -> None:
    if contacts_data is None:
        return
    vendor.contacts.all().delete()
    primary_seen = False
    for idx, c in enumerate(contacts_data):
        first_name = (c.get("first_name") or "").strip()
        if not first_name:
            continue
        wants_primary = bool(c.get("is_primary")) or (
            idx == 0 and not any(x.get("is_primary") for x in contacts_data)
        )
        is_primary = True if (wants_primary and not primary_seen) else None
        if is_primary:
            primary_seen = True
        VendorContact.objects.create(
            territory_id=vendor.territory_id,
            created_by_user_id=vendor.created_by_user_id,
            vendor=vendor,
            salutation=(c.get("salutation") or "").strip(),
            first_name=first_name,
            last_name=(c.get("last_name") or "").strip(),
            email=(c.get("email") or "").strip(),
            work_phone=(c.get("work_phone") or "").strip(),
            mobile=(c.get("mobile") or "").strip(),
            designation=(c.get("designation") or "").strip(),
            department=(c.get("department") or "").strip(),
            is_primary=is_primary,
        )


def _credit_fields(data: dict) -> dict:
    """
    A vendor's credit period from the form (2026-12-19): `credit_days` wins;
    else the payment-terms preset picked. Both are returned, kept in step.
    """
    days = data.get("credit_days")
    if days is None and data.get("payment_terms"):
        days = TERMS_DAYS.get(data["payment_terms"])
    terms = terms_for_days(days) if days is not None else (data.get("payment_terms") or "")
    return {"credit_days": days, "payment_terms": terms}


@tenant_atomic
def create_vendor(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    data: dict,
) -> Vendor:
    contacts_data = data.pop("contacts", None)
    name = (data.get("name") or "").strip()
    try:
        vendor = Vendor.objects.create(
            territory_id=territory_id,
            created_by_user_id=actor_user_id,
            name=name,
            company_name=(data.get("company_name") or "").strip(),
            salutation=(data.get("salutation") or "").strip(),
            first_name=(data.get("first_name") or "").strip(),
            last_name=(data.get("last_name") or "").strip(),
            email=(data.get("email") or "").strip(),
            work_phone=(data.get("work_phone") or "").strip(),
            mobile=(data.get("mobile") or "").strip(),
            website=(data.get("website") or "").strip(),
            gst_treatment=data.get("gst_treatment") or "",
            gstin=(data.get("gstin") or "").strip().upper(),
            pan=(data.get("pan") or "").strip().upper(),
            source_of_supply=(data.get("source_of_supply") or "").strip(),
            **_credit_fields(data),
            payment_priority=data.get("payment_priority") or "NORMAL",
            billing_attention=(data.get("billing_attention") or "").strip(),
            billing_street1=(data.get("billing_street1") or "").strip(),
            billing_street2=(data.get("billing_street2") or "").strip(),
            billing_city=(data.get("billing_city") or "").strip(),
            billing_state=(data.get("billing_state") or "").strip(),
            billing_zip_code=(data.get("billing_zip_code") or "").strip(),
            billing_country=(data.get("billing_country") or "").strip(),
            billing_phone=(data.get("billing_phone") or "").strip(),
            shipping_attention=(data.get("shipping_attention") or "").strip(),
            shipping_street1=(data.get("shipping_street1") or "").strip(),
            shipping_street2=(data.get("shipping_street2") or "").strip(),
            shipping_city=(data.get("shipping_city") or "").strip(),
            shipping_state=(data.get("shipping_state") or "").strip(),
            shipping_zip_code=(data.get("shipping_zip_code") or "").strip(),
            shipping_country=(data.get("shipping_country") or "").strip(),
            shipping_phone=(data.get("shipping_phone") or "").strip(),
            bank_name=(data.get("bank_name") or "").strip(),
            bank_account_name=(data.get("bank_account_name") or "").strip(),
            bank_account_no=(data.get("bank_account_no") or "").strip(),
            bank_ifsc=(data.get("bank_ifsc") or "").strip().upper(),
            notes=(data.get("notes") or "").strip(),
            status=data.get("status") or VendorStatus.ACTIVE,
        )
    except IntegrityError as exc:
        raise DuplicateVendorNameError(name) from exc

    _sync_vendor_contacts(vendor, contacts_data)
    return Vendor.objects.prefetch_related("contacts").get(pk=vendor.pk)


@tenant_atomic
def update_vendor(*, vendor_id: uuid.UUID | str, data: dict) -> Vendor:
    vendor = Vendor.objects.filter(pk=vendor_id).first()
    if not vendor:
        raise VendorNotFoundError()
    contacts_data = data.pop("contacts", None)
    if "credit_days" in data or "payment_terms" in data:
        data.update(_credit_fields(data))
    for field, value in data.items():
        if isinstance(value, str):
            value = value.strip()
            if field in ("gstin", "pan", "bank_ifsc"):
                value = value.upper()
        setattr(vendor, field, value)
    try:
        vendor.save()
    except IntegrityError as exc:
        raise DuplicateVendorNameError(vendor.name) from exc
    _sync_vendor_contacts(vendor, contacts_data)
    return Vendor.objects.prefetch_related("contacts").get(pk=vendor.pk)


@tenant_atomic
def set_vendor_status(*, vendor_id: uuid.UUID | str, status: str) -> Vendor:
    vendor = Vendor.objects.filter(pk=vendor_id).first()
    if not vendor:
        raise VendorNotFoundError()
    vendor.status = status
    vendor.save(update_fields=["status", "updated_at"])
    return Vendor.objects.prefetch_related("contacts").get(pk=vendor.pk)


def _compute_tax_and_totals(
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
    from_snap = _territory_from_snapshot(territory_id)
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

    tax_mode, subtotal, cgst, sgst, igst, round_off, total = _compute_tax_and_totals(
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
    _save_po_files(po, files, actor_user_id)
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
    po = PurchaseOrder.objects.select_for_update().filter(pk=po_id).first()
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

    from_snap = _territory_from_snapshot(po.territory_id)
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

    tax_mode, subtotal, cgst, sgst, igst, round_off, total = _compute_tax_and_totals(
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
    _save_po_files(po, files, actor_user_id)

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


#: The biggest file kept on an order, and what it may be (as Accounts' proofs).
ATTACHMENT_MAX_BYTES = 10 * 1024 * 1024
ATTACHMENT_TYPES = ("application/pdf", "image/")


def _save_po_files(po: PurchaseOrder, files, actor_user_id) -> None:
    """Keep files on an order -- PDFs and images, up to 10 MB each."""
    for f in files or []:
        name = getattr(f, "name", "") or "attachment"
        size = getattr(f, "size", 0) or 0
        mime = getattr(f, "content_type", "") or ""
        if size > ATTACHMENT_MAX_BYTES:
            raise InvalidInputError(f"{name} is larger than 10 MB.")
        if not mime.startswith(ATTACHMENT_TYPES):
            raise InvalidInputError(f"{name}: attach a PDF or an image.")
        PurchaseOrderAttachment.objects.create(
            territory_id=po.territory_id,
            created_by_user_id=actor_user_id,
            purchase_order=po,
            file=f,
            file_name=name[:255],
            file_size=size,
            mime_type=mime[:100],
        )


@tenant_atomic
def add_purchase_order_attachments(
    *, po_id: uuid.UUID | str, files: list, actor_user_id: uuid.UUID
) -> PurchaseOrder:
    """Attach files to an order later (its panel's Attach file) -- any status but cancelled."""
    po = PurchaseOrder.objects.select_for_update().filter(pk=po_id).first()
    if not po:
        raise PurchaseOrderNotFoundError()
    if po.status == PurchaseOrderStatus.CANCELLED:
        raise PurchaseOrderNotEditableError(po.status)
    if not files:
        raise InvalidInputError("Choose a file to attach.")
    _save_po_files(po, files, actor_user_id)
    return (
        PurchaseOrder.all_territories.select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items", "history", "attachments")
        .get(pk=po.pk)
    )


@tenant_atomic
def send_purchase_order(*, po_id: uuid.UUID | str, actor_user_id: uuid.UUID) -> PurchaseOrder:
    po = PurchaseOrder.objects.select_for_update().filter(pk=po_id).first()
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
    po = PurchaseOrder.objects.select_for_update().filter(pk=po_id).first()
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
    po = PurchaseOrder.objects.select_for_update().filter(pk=po_id).first()
    if not po:
        raise PurchaseOrderNotFoundError()
    if po.status != PurchaseOrderStatus.DRAFT:
        raise PurchaseOrderInvalidTransitionError(
            f"Only draft purchase orders can be deleted (current: {po.status})."
        )
    po.delete()
