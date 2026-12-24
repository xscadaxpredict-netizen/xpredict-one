"""Business logic for the Procurement product, delegating to shared purchase services."""

from __future__ import annotations

import uuid

from config.transactions import tenant_atomic
from products.accounts.models import Bill, BillStatus
from products.shared.models import Vendor
from products.shared.services import purchase_orders as po_services
from products.shared.services import vendors as vendor_services
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

from .models import SCORE_FIELDS, VendorRating

create_purchase_order = po_services.create_purchase_order
update_purchase_order = po_services.update_purchase_order
send_purchase_order = po_services.send_purchase_order
cancel_purchase_order = po_services.cancel_purchase_order
delete_purchase_order = po_services.delete_purchase_order
create_vendor = vendor_services.create_vendor
update_vendor = vendor_services.update_vendor


# ---- Vendor ratings (the owner, 2026-12-19) ---------------------------------------


def _scores(scores: dict) -> dict:
    """The four 1-5 scores, checked."""
    out = {}
    for name in SCORE_FIELDS:
        value = scores.get(name)
        try:
            n = int(value)
        except (TypeError, ValueError):
            n = 0
        if not 1 <= n <= 5:
            raise InvalidInputError(f"Give {name} 1 to 5 stars.")
        out[name] = n
    return out


@tenant_atomic
def rate_vendor(
    *,
    actor_user_id: uuid.UUID,
    scores: dict,
    comment: str = "",
    vendor_id: uuid.UUID | str | None = None,
    bill_id: uuid.UUID | str | None = None,
) -> VendorRating:
    """
    Rate a vendor -- FROM A BILL (its vendor, its order; one rating per bill, so
    rating it again edits that one) or straight from the vendor (no bill). A void
    bill cannot be rated.
    """
    checked = _scores(scores)
    bill = None
    if bill_id:
        bill = Bill.objects.select_related("vendor").filter(pk=bill_id).first()
        if bill is None:
            raise NotFoundError("Bill not found.")
        if bill.status == BillStatus.VOID:
            raise ConflictError("A void bill cannot be rated.")
        if bill.vendor is None:
            raise InvalidInputError("This bill has no vendor on record to rate.")
        vendor = bill.vendor
    else:
        vendor = Vendor.objects.filter(pk=vendor_id).first() if vendor_id else None
        if vendor is None:
            raise NotFoundError("Vendor not found.")

    rating = VendorRating.all_territories.filter(bill=bill).first() if bill else None
    if rating is None:
        rating = VendorRating(
            territory_id=vendor.territory_id,
            created_by_user_id=actor_user_id,
            vendor=vendor,
            bill=bill,
            purchase_order_id=bill.purchase_order_id if bill else None,
        )
    for name, n in checked.items():
        setattr(rating, name, n)
    rating.comment = (comment or "").strip()
    rating.work_out_overall()
    rating.save()
    return rating


@tenant_atomic
def update_rating(*, rating_id: uuid.UUID | str, scores: dict, comment: str = "") -> VendorRating:
    """Change a rating's stars or comment."""
    rating = VendorRating.objects.filter(pk=rating_id).first()
    if rating is None:
        raise NotFoundError("Rating not found.")
    for name, n in _scores(scores).items():
        setattr(rating, name, n)
    rating.comment = (comment or "").strip()
    rating.work_out_overall()
    rating.save()
    return rating
