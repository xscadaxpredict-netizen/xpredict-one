"""
PACKAGES: what is packed from a sales order.
"""

from __future__ import annotations

import datetime
import uuid

from django.utils import timezone

from config.transactions import tenant_atomic
from core.organizations.identifiers import is_valid_territory_code
from products.dms.sales.services import locked_enquiry
from products.inventory.exceptions import (
    InvalidPackageQuantityError,
    OrderNotPackableError,
    PackageAlreadyVoidError,
    PackageCodeNotThreeError,
)
from products.inventory.models import Package, PackageItem, PackageStatus
from products.shared.models import WON_ORDER_STATUSES, QuoteType, SalesOrder, SalesOrderItem
from products.shared.numbering import next_in_series, short_financial_year
from products.shared.services.sales_orders import get_order, order_line_text
from shared.exceptions import field_error, not_found

# ============================================================================
# Packaging (package slips created from non-AMC won sales orders)
# ============================================================================


def _generate_package_number(territory_id: uuid.UUID, package_date: datetime.date) -> str:
    """PKG/<3-char CODE>/<FY4>/<NNNN>, e.g. PKG/DLM/2627/0001."""
    from core.organizations.models import Territory

    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise PackageCodeNotThreeError(territory.display_name, code)
    head = f"PKG/{code}/{short_financial_year(package_date)}/"
    return next_in_series(Package, "package_no", head, territory_id)


def _get_package(package_id: uuid.UUID | str) -> Package:
    from products.inventory.packages.selectors import get_package

    package = get_package(package_id=package_id)
    if not package:
        raise not_found("Package")
    return package


@tenant_atomic
def create_package(
    *,
    actor_user_id: uuid.UUID,
    order_id: uuid.UUID | str,
    package_date: datetime.date | None = None,
    shipping_address: str | None = None,
    notes: str = "",
    lines: list[dict] | None = None,
) -> Package:
    """
    Create a numbered package slip from a won non-AMC SalesOrder.
    Supports partial or full quantities per SalesOrderItem.
    """
    from products.inventory.packages.selectors import packed_quantities_for_order

    order = get_order(order_id)
    if order.enquiry_id:
        locked_enquiry(order.enquiry_id)
    order = SalesOrder.all_territories.select_for_update().get(id=order.id)

    if order.order_type == QuoteType.AMC:
        raise OrderNotPackableError(
            message="AMC sales orders are service contracts and cannot be packaged."
        )
    if order.status not in WON_ORDER_STATUSES:
        raise OrderNotPackableError(
            message="Only confirmed, invoiced, or paid sales orders can be packaged."
        )

    if not lines:
        raise InvalidPackageQuantityError(message="Add at least one item to pack.")

    order_items = {item.id: item for item in order.items.all()}
    packed_so_far = packed_quantities_for_order(order.id)

    parsed_lines: list[tuple[SalesOrderItem, int]] = []
    seen_items: set[uuid.UUID] = set()
    for row in lines:
        raw_id = row.get("order_item_id")
        if not raw_id:
            raise InvalidPackageQuantityError(message="Each packed line needs an order item.")
        item_uuid = uuid.UUID(str(raw_id))
        if item_uuid in seen_items:
            raise InvalidPackageQuantityError(
                message="Each sales order line can appear only once per package."
            )
        seen_items.add(item_uuid)

        order_item = order_items.get(item_uuid)
        if order_item is None:
            raise InvalidPackageQuantityError(
                message="One of the selected items does not belong to this sales order."
            )
        try:
            qty = int(row.get("quantity", 0))
        except (TypeError, ValueError) as exc:
            raise InvalidPackageQuantityError(message="Enter a whole-number quantity.") from exc
        if qty <= 0:
            raise InvalidPackageQuantityError(
                message=f"Quantity to pack for {order_line_text(order_item)} must be more than 0."
            )
        remaining = order_item.quantity - packed_so_far.get(order_item.id, 0)
        if qty > remaining:
            raise InvalidPackageQuantityError(
                message=(
                    f"Cannot pack {qty} of {order_line_text(order_item)}; "
                    f"only {remaining} remaining."
                )
            )
        parsed_lines.append((order_item, qty))

    customer = order.customer or (order.enquiry.customer if order.enquiry_id else None)
    if customer is None:
        raise OrderNotPackableError(message="This sales order has no customer attached.")

    day = package_date or timezone.localdate()
    package_no = _generate_package_number(order.territory_id, day)
    ship_to = (
        shipping_address.strip()
        if shipping_address is not None
        else (order.shipping_address or order.billing_address or "")
    )

    package = Package.objects.create(
        territory_id=order.territory_id,
        sales_order=order,
        customer=customer,
        package_no=package_no,
        status=PackageStatus.PACKED,
        package_date=day,
        shipping_address=ship_to,
        notes=(notes or "").strip(),
        packed_at=timezone.now(),
        created_by_user_id=actor_user_id,
    )

    for order_item, qty in parsed_lines:
        PackageItem.objects.create(
            territory_id=order.territory_id,
            package=package,
            order_item=order_item,
            # The item's NAME first (2026-12-23): a picked item's line often has no
            # description of its own, and the slip then showed only its HSN.
            description=order_line_text(order_item),
            hsn_code=order_item.hsn_code,
            unit=order_item.unit,
            quantity=qty,
            created_by_user_id=actor_user_id,
        )

    return package


@tenant_atomic
def void_package(
    *, package_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str = ""
) -> Package:
    """Void a packed package slip, restoring remaining quantities on the sales order."""
    package = _get_package(package_id)
    package = Package.all_territories.select_for_update().get(id=package.id)
    if not (reason or "").strip():
        raise field_error("reason", "required", "Say why it is voided.")
    if package.status == PackageStatus.VOID:
        raise PackageAlreadyVoidError()

    package.status = PackageStatus.VOID
    package.voided_at = timezone.now()
    package.void_reason = reason.strip()
    package.updated_by_user_id = actor_user_id
    package.save(
        update_fields=["status", "voided_at", "void_reason", "updated_by_user_id", "updated_at"]
    )
    return package
