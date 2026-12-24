"""
The rules for vendors.
"""

from __future__ import annotations

import uuid

from django.db import IntegrityError

from config.transactions import tenant_atomic
from products.shared.exceptions import DuplicateVendorNameError, VendorNotFoundError
from products.shared.models import TERMS_DAYS, Vendor, VendorContact, VendorStatus, terms_for_days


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
