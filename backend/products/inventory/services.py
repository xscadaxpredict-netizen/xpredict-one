"""
INVENTORY'S WRITES (Step 1, 2026-12-22; plan `context/21-INVENTORY-BUILD-STEPS.md`).

`post_movement()` is the ONLY code that changes stock. Everything else here --
opening stock from the item form, adjustments, goods receives (IN), invoices (OUT)
and sales returns (IN) -- goes through it. Packages and shipments move nothing.

Valued at the item's own cost price (the owner, 2026-12-22: no average cost).
Whole numbers only. Stock never goes below 0.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.utils import timezone

from config.transactions import tenant_atomic
from products.dms.numbering import FY_ZONE, financial_year_label
from products.dms.purchase import receiving
from products.dms.purchase.exceptions import PurchaseOrderNotFoundError
from products.dms.purchase.models import PurchaseOrder, PurchaseOrderStatus
from products.dms.sales import selectors as sales_selectors
from products.dms.sales import services as sales_services
from products.dms.sales.models import ItemType, Package, PackageStatus, ProductCatalog
from shared.exceptions import ConflictError, InvalidInputError

from . import challan
from .exceptions import (
    AdjustmentNotDraftError,
    InventoryRecordNotFoundError,
    ItemNotTrackedError,
    NotEnoughStockError,
    TrackedItemNeedsCostError,
)
from .models import (
    AdjustmentReason,
    AdjustmentStatus,
    GoodsReceive,
    GoodsReceiveAttachment,
    GoodsReceiveLine,
    GoodsReceiveStatus,
    MovementKind,
    ReasonDirection,
    Shipment,
    ShipmentStatus,
    StockAdjustment,
    StockAdjustmentLine,
    StockBalance,
    StockMovement,
    TransportReason,
)

# Packaging still lives in DMS Sales; Inventory's screens call it through here.
set_item_active = sales_services.set_item_active
create_package = sales_services.create_package


# ============================================================================
# The ledger
# ============================================================================


@tenant_atomic
def post_movement(
    *,
    item: ProductCatalog,
    quantity: int,
    kind: str,
    source_type: str,
    source_id: uuid.UUID | None = None,
    source_number: str = "",
    note: str = "",
    movement_date=None,
    actor_user_id: uuid.UUID | None = None,
) -> StockMovement:
    """
    Stock in (+quantity) or out (-quantity) for one item. Locks the item's balance,
    refuses an untracked item and anything that would take stock below 0, writes the
    ledger row at the item's cost price, and moves the balance.
    """
    if not isinstance(quantity, int) or quantity == 0:
        raise InvalidInputError("A stock movement needs a whole, non-zero quantity.")
    if not item.track_inventory:
        raise ItemNotTrackedError(item.name)
    balance = StockBalance.objects.select_for_update().filter(item=item).first()
    if balance is None:
        balance = StockBalance.objects.create(item=item, created_by_user_id=actor_user_id)
    new_on_hand = balance.on_hand + quantity
    if new_on_hand < 0:
        raise NotEnoughStockError(item.name, balance.on_hand, -quantity)
    rate = item.cost_price or Decimal("0")
    movement = StockMovement.objects.create(
        item=item,
        movement_date=movement_date or timezone.localdate(),
        kind=kind,
        quantity=quantity,
        rate=rate,
        value=rate * quantity,
        balance_after=new_on_hand,
        source_type=source_type,
        source_id=source_id,
        source_number=source_number or "",
        note=note or "",
        created_by_user_id=actor_user_id,
    )
    balance.on_hand = new_on_hand
    balance.updated_by_user_id = actor_user_id
    balance.save(update_fields=["on_hand", "updated_by_user_id", "updated_at"])
    return movement


# ============================================================================
# Items: Track inventory + opening stock (on the item form)
# ============================================================================


def _start_tracking(item: ProductCatalog, actor_user_id: uuid.UUID) -> None:
    """
    TRACK INVENTORY ticked (the owner, 2026-12-22): goods only (DMS's item rules refuse
    a service), a cost price to value the stock at, and the opening stock becomes the
    ledger's first row. Runs once per item: after that stock moves by documents only.
    """
    if not item.track_inventory:
        return
    if item.item_type != ItemType.GOODS:  # DMS's rules already refuse this; belt and braces
        raise InvalidInputError("Stock is tracked for goods only, not services.")
    if item.cost_price is None:
        raise TrackedItemNeedsCostError()
    for label, value in (
        ("Opening stock", item.opening_stock),
        ("Reorder level", item.reorder_point),
    ):
        if value is not None and Decimal(value) != Decimal(value).to_integral_value():
            raise InvalidInputError(f"{label} is a whole number.")
    if StockBalance.objects.filter(item=item).exists():
        return
    StockBalance.objects.create(item=item, created_by_user_id=actor_user_id)
    opening = int(item.opening_stock or 0)
    if opening:
        post_movement(
            item=item,
            quantity=opening,
            kind=MovementKind.OPENING,
            source_type="item",
            source_id=item.id,
            source_number=item.item_code or "",
            note="Opening stock",
            movement_date=timezone.localdate(),
            actor_user_id=actor_user_id,
        )


@tenant_atomic
def create_item(*, territory_id, actor_user_id: uuid.UUID, image=None, **fields) -> ProductCatalog:
    item = sales_services.create_item(
        territory_id=territory_id, actor_user_id=actor_user_id, image=image, **fields
    )
    _start_tracking(item, actor_user_id)
    return item


@tenant_atomic
def update_item(
    *,
    item_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    organisation_level: bool,
    image=None,
    remove_image: bool = False,
    **fields,
) -> ProductCatalog:
    item = sales_services.update_item(
        item_id=item_id,
        actor_user_id=actor_user_id,
        organisation_level=organisation_level,
        image=image,
        remove_image=remove_image,
        **fields,
    )
    _start_tracking(item, actor_user_id)
    return item


# ============================================================================
# Adjustment reasons (Settings)
# ============================================================================


def _clean_reason_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise InvalidInputError("A reason needs a name.")
    return name


def _assert_reason_name_free(name: str, except_id=None) -> None:
    clash = AdjustmentReason.objects.filter(name__iexact=name)
    if except_id:
        clash = clash.exclude(id=except_id)
    if clash.exists():
        raise ConflictError(f"“{name}” is already a reason.", code="reason_name_taken")


@tenant_atomic
def create_reason(*, name: str, direction: str, actor_user_id: uuid.UUID) -> AdjustmentReason:
    name = _clean_reason_name(name)
    if direction not in ReasonDirection.values:
        raise InvalidInputError("Pick increase, decrease or both.")
    _assert_reason_name_free(name)
    last = AdjustmentReason.objects.order_by("-sort_order").values_list("sort_order", flat=True)
    return AdjustmentReason.objects.create(
        name=name,
        direction=direction,
        sort_order=(last.first() or 0) + 1,
        created_by_user_id=actor_user_id,
    )


@tenant_atomic
def update_reason(*, reason_id, actor_user_id: uuid.UUID, **fields) -> AdjustmentReason:
    reason = AdjustmentReason.objects.filter(id=reason_id).first()
    if reason is None:
        raise InventoryRecordNotFoundError("Reason")
    if "name" in fields:
        reason.name = _clean_reason_name(fields["name"])
        _assert_reason_name_free(reason.name, except_id=reason.id)
    if "direction" in fields:
        if fields["direction"] not in ReasonDirection.values:
            raise InvalidInputError("Pick increase, decrease or both.")
        reason.direction = fields["direction"]
    if "is_active" in fields:
        reason.is_active = bool(fields["is_active"])
    reason.updated_by_user_id = actor_user_id
    reason.save()
    return reason


# ============================================================================
# Stock adjustments
# ============================================================================


def _next_no(manager, field: str, prefix: str) -> str:
    """ADJ/26-27/0001 -- one series for the organisation (stock is not a territory's)."""
    fy = financial_year_label(timezone.now().astimezone(FY_ZONE).date())
    head = f"{prefix}/{fy}/"
    last = 0
    for number in (
        manager.select_for_update()
        .filter(**{f"{field}__startswith": head})
        .values_list(field, flat=True)
    ):
        tail = number[len(head) :]
        if tail.isdigit():
            last = max(last, int(tail))
    return f"{head}{last + 1:04d}"


def _get_adjustment(adjustment_id, *, lock: bool = False) -> StockAdjustment:
    qs = StockAdjustment.objects.select_related("reason")
    if lock:
        qs = qs.select_for_update()
    adjustment = qs.filter(id=adjustment_id).first()
    if adjustment is None:
        raise InventoryRecordNotFoundError("Adjustment")
    return adjustment


def _clean_lines(lines: list[dict], reason: AdjustmentReason) -> list[tuple[ProductCatalog, int]]:
    if not lines:
        raise InvalidInputError("Add at least one item.")
    cleaned: list[tuple[ProductCatalog, int]] = []
    seen: set = set()
    for line in lines:
        item = ProductCatalog.objects.filter(id=line.get("item_id")).first()
        if item is None:
            raise InventoryRecordNotFoundError("Item")
        if item.id in seen:
            raise InvalidInputError(f"“{item.name}” is on the adjustment twice.")
        seen.add(item.id)
        if not item.track_inventory:
            raise ItemNotTrackedError(item.name)
        quantity = int(line.get("quantity") or 0)
        if quantity == 0:
            raise InvalidInputError(f"Give a change for “{item.name}” (more or less than 0).")
        if reason.direction == ReasonDirection.INCREASE and quantity < 0:
            raise InvalidInputError(f"“{reason.name}” only adds stock.")
        if reason.direction == ReasonDirection.DECREASE and quantity > 0:
            raise InvalidInputError(f"“{reason.name}” only takes stock out.")
        cleaned.append((item, quantity))
    return cleaned


def _active_reason(reason_id, *, keeping=None) -> AdjustmentReason:
    """A reason in use -- or the one the adjustment already has (`keeping`), used or not."""
    reason = AdjustmentReason.objects.filter(id=reason_id).first()
    if reason is None:
        raise InventoryRecordNotFoundError("Reason")
    if not reason.is_active and reason.id != keeping:
        raise ConflictError(f"“{reason.name}” is no longer in use.", code="reason_inactive")
    return reason


def _write_lines(adjustment: StockAdjustment, lines, actor_user_id) -> None:
    adjustment.lines.all().delete()
    StockAdjustmentLine.objects.bulk_create(
        StockAdjustmentLine(
            adjustment=adjustment, item=item, quantity=quantity, created_by_user_id=actor_user_id
        )
        for item, quantity in lines
    )


def _post(adjustment: StockAdjustment, actor_user_id) -> None:
    for line in adjustment.lines.select_related("item"):
        post_movement(
            item=line.item,
            quantity=line.quantity,
            kind=MovementKind.ADJUSTMENT,
            source_type="adjustment",
            source_id=adjustment.id,
            source_number=adjustment.adjustment_no,
            note=adjustment.reason.name,
            movement_date=adjustment.adjustment_date,
            actor_user_id=actor_user_id,
        )
    adjustment.status = AdjustmentStatus.POSTED
    adjustment.posted_at = timezone.now()
    adjustment.updated_by_user_id = actor_user_id
    adjustment.save(update_fields=["status", "posted_at", "updated_by_user_id", "updated_at"])


@tenant_atomic
def create_adjustment(
    *,
    reason_id,
    lines: list[dict],
    actor_user_id: uuid.UUID,
    adjustment_date=None,
    reference: str = "",
    notes: str = "",
    post: bool = False,
) -> StockAdjustment:
    reason = _active_reason(reason_id)
    cleaned = _clean_lines(lines, reason)
    adjustment = StockAdjustment.objects.create(
        adjustment_no=_next_no(StockAdjustment.objects, "adjustment_no", "ADJ"),
        adjustment_date=adjustment_date or timezone.localdate(),
        reason=reason,
        reference=(reference or "").strip(),
        notes=(notes or "").strip(),
        created_by_user_id=actor_user_id,
    )
    _write_lines(adjustment, cleaned, actor_user_id)
    if post:
        _post(adjustment, actor_user_id)
    return adjustment


@tenant_atomic
def update_adjustment(
    *,
    adjustment_id,
    actor_user_id: uuid.UUID,
    reason_id,
    lines: list[dict],
    adjustment_date=None,
    reference: str = "",
    notes: str = "",
    post: bool = False,
) -> StockAdjustment:
    """
    Change an adjustment. A DRAFT is simply rewritten (and posted, when asked). A POSTED
    one was a mistake being put right (the owner, 2026-12-24): stock is corrected by the
    difference and it stays posted, under its own number. A void one is finished.
    """
    adjustment = _get_adjustment(adjustment_id, lock=True)
    if adjustment.status == AdjustmentStatus.VOID:
        raise ConflictError(
            f"{adjustment.adjustment_no} is void and cannot be edited. Make a new one.",
            code="adjustment_void",
        )
    posted = adjustment.status == AdjustmentStatus.POSTED
    old_date, old_reason = adjustment.adjustment_date, adjustment.reason
    before = {line.item_id: (line.item, line.quantity) for line in adjustment.lines.all()}
    reason = _active_reason(reason_id, keeping=adjustment.reason_id)
    cleaned = _clean_lines(lines, reason)
    adjustment.reason = reason
    adjustment.adjustment_date = adjustment_date or adjustment.adjustment_date
    adjustment.reference = (reference or "").strip()
    adjustment.notes = (notes or "").strip()
    adjustment.updated_by_user_id = actor_user_id
    if posted:
        adjustment.edited_at = timezone.now()
    adjustment.save()
    _write_lines(adjustment, cleaned, actor_user_id)
    if posted:
        _correct_stock(
            adjustment,
            before=before,
            after={item.id: (item, quantity) for item, quantity in cleaned},
            old_date=old_date,
            old_reason=old_reason,
            actor_user_id=actor_user_id,
        )
    elif post:
        _post(adjustment, actor_user_id)
    return adjustment


def _correct_stock(
    adjustment: StockAdjustment, *, before: dict, after: dict, old_date, old_reason, actor_user_id
) -> None:
    """
    Move what an edit changed, and nothing else: the rows already in the ledger stay, and
    a new one says "Edited: was -18, now -8". A changed DATE takes the old quantity back on
    the old date and puts the new one on the new, so stock as on any day reads right.
    """
    moves = []  # (item, quantity, date, note)
    for item_id in before.keys() | after.keys():
        item = (after.get(item_id) or before[item_id])[0]
        old = before[item_id][1] if item_id in before else 0
        new = after[item_id][1] if item_id in after else 0
        note = f"Edited: was {old:+d}, now {new:+d}"
        if adjustment.adjustment_date != old_date:
            note = f"Edited: date was {old_date:%d-%m-%Y}"
            moves += [(item, -old, old_date, note), (item, new, adjustment.adjustment_date, note)]
        else:
            moves.append((item, new - old, adjustment.adjustment_date, note))
    # Stock coming back first, so an edit that ends above 0 never dips below it midway.
    for item, quantity, day, note in sorted(moves, key=lambda move: -move[1]):
        if quantity:
            post_movement(
                item=item,
                quantity=quantity,
                kind=MovementKind.ADJUSTMENT,
                source_type="adjustment",
                source_id=adjustment.id,
                source_number=adjustment.adjustment_no,
                note=note,
                movement_date=day,
                actor_user_id=actor_user_id,
            )
    if adjustment.reason_id != old_reason.id:
        # Only the label: no quantity or value in the ledger is ever rewritten.
        StockMovement.objects.filter(
            source_type="adjustment", source_id=adjustment.id, note=old_reason.name
        ).update(note=adjustment.reason.name)


@tenant_atomic
def post_adjustment(*, adjustment_id, actor_user_id: uuid.UUID) -> StockAdjustment:
    adjustment = _get_adjustment(adjustment_id, lock=True)
    if adjustment.status != AdjustmentStatus.DRAFT:
        raise AdjustmentNotDraftError(adjustment.adjustment_no, adjustment.status)
    _post(adjustment, actor_user_id)
    return adjustment


@tenant_atomic
def delete_adjustment(*, adjustment_id, actor_user_id: uuid.UUID) -> None:
    """A draft never moved stock, so it can simply go."""
    adjustment = _get_adjustment(adjustment_id, lock=True)
    if adjustment.status != AdjustmentStatus.DRAFT:
        raise AdjustmentNotDraftError(adjustment.adjustment_no, adjustment.status)
    adjustment.delete()


@tenant_atomic
def void_adjustment(
    *, adjustment_id, actor_user_id: uuid.UUID, reason: str = ""
) -> StockAdjustment:
    """A posted adjustment is undone by the exact reverse movements -- never by deleting rows."""
    adjustment = _get_adjustment(adjustment_id, lock=True)
    if adjustment.status != AdjustmentStatus.POSTED:
        raise ConflictError(
            f"{adjustment.adjustment_no} is not posted; only a posted adjustment can be voided.",
            code="adjustment_not_posted",
        )
    for line in adjustment.lines.select_related("item"):
        post_movement(
            item=line.item,
            quantity=-line.quantity,
            kind=MovementKind.REVERSAL,
            source_type="adjustment",
            source_id=adjustment.id,
            source_number=adjustment.adjustment_no,
            note=f"Void of {adjustment.adjustment_no}",
            actor_user_id=actor_user_id,
        )
    adjustment.status = AdjustmentStatus.VOID
    adjustment.voided_at = timezone.now()
    adjustment.void_reason = (reason or "").strip()
    adjustment.updated_by_user_id = actor_user_id
    adjustment.save(
        update_fields=["status", "voided_at", "void_reason", "updated_by_user_id", "updated_at"]
    )
    return adjustment


# ============================================================================
# Sales: an invoice takes stock OUT, its void puts it back, a received sales
# return puts it back IN (the owner, 2026-12-22: "Sales order -> Invoice -> stock
# goes outwards"; packages move no stock while the invoice does).
# ============================================================================


def _tracked_quantities(lines) -> list[tuple[ProductCatalog, int]]:
    """(item, qty) per tracked item on the lines, quantities added up; others ignored."""
    totals: dict = {}
    for line in lines:
        if line.product_id and line.quantity:
            totals[line.product_id] = totals.get(line.product_id, 0) + int(line.quantity)
    items = ProductCatalog.all_territories.filter(id__in=totals, track_inventory=True)
    return [(item, totals[item.id]) for item in items.order_by("name")]


def assert_stock_for_lines(lines) -> None:
    """Refuse selling more than is in stock, naming every short item at once."""
    short = []
    for item, qty in _tracked_quantities(lines):
        balance = StockBalance.objects.filter(item=item).first()
        on_hand = balance.on_hand if balance else 0
        if qty > on_hand:
            short.append(f"{item.name}: {on_hand} in stock, {qty} on the invoice")
    if short:
        raise NotEnoughStockError.for_lines(short)


@tenant_atomic
def stock_out_for_invoice(*, invoice, actor_user_id: uuid.UUID) -> None:
    lines = list(invoice.items.model.all_territories.filter(invoice=invoice))
    assert_stock_for_lines(lines)
    for item, qty in _tracked_quantities(lines):
        post_movement(
            item=item,
            quantity=-qty,
            kind=MovementKind.SALE,
            source_type="invoice",
            source_id=invoice.id,
            source_number=invoice.invoice_no,
            note=invoice.buyer_name or "",
            movement_date=invoice.invoice_date,
            actor_user_id=actor_user_id,
        )


def _reverse_document(*, source_type: str, source_id, number: str, actor_user_id) -> None:
    """Undo exactly what a document moved, by its own ledger rows."""
    moved: dict = {}
    for row in StockMovement.objects.filter(source_type=source_type, source_id=source_id):
        moved[row.item_id] = moved.get(row.item_id, 0) + row.quantity
    for item in ProductCatalog.all_territories.filter(id__in=moved):
        if moved[item.id]:
            post_movement(
                item=item,
                quantity=-moved[item.id],
                kind=MovementKind.REVERSAL,
                source_type=source_type,
                source_id=source_id,
                source_number=number,
                note=f"Void of {number}",
                actor_user_id=actor_user_id,
            )


@tenant_atomic
def stock_back_for_void_invoice(*, invoice, actor_user_id: uuid.UUID) -> None:
    """Exactly what the invoice took out goes back."""
    _reverse_document(
        source_type="invoice",
        source_id=invoice.id,
        number=invoice.invoice_no,
        actor_user_id=actor_user_id,
    )


@tenant_atomic
def stock_in_for_sales_return(*, sales_return, actor_user_id: uuid.UUID) -> None:
    lines = list(
        sales_return.items.model.all_territories.filter(sales_return=sales_return).select_related(
            "invoice_item"
        )
    )
    # A line taken from an invoice names its item through that invoice line.
    for line in lines:
        if not line.product_id and line.invoice_item_id and line.invoice_item:
            line.product_id = line.invoice_item.product_id
    for item, qty in _tracked_quantities(lines):
        post_movement(
            item=item,
            quantity=qty,
            kind=MovementKind.SALES_RETURN,
            source_type="sales_return",
            source_id=sales_return.id,
            source_number=sales_return.return_no,
            note=sales_return.customer_name or "",
            movement_date=sales_return.return_date,
            actor_user_id=actor_user_id,
        )


# ============================================================================
# Purchases: goods received come IN (Step 2, 2026-12-23)
# ============================================================================

#: The biggest file kept on a receive, and what it may be (as a purchase order's).
_FILE_MAX_BYTES = 10 * 1024 * 1024
_FILE_TYPES = ("application/pdf", "image/")


def _save_receive_files(receive: GoodsReceive, files, actor_user_id) -> None:
    for f in files or []:
        name = getattr(f, "name", "") or "attachment"
        size = getattr(f, "size", 0) or 0
        mime = getattr(f, "content_type", "") or ""
        if size > _FILE_MAX_BYTES:
            raise InvalidInputError(f"{name} is larger than 10 MB.")
        if not mime.startswith(_FILE_TYPES):
            raise InvalidInputError(f"{name}: attach a PDF or an image.")
        GoodsReceiveAttachment.objects.create(
            territory_id=receive.territory_id,
            created_by_user_id=actor_user_id,
            receive=receive,
            file=f,
            file_name=name[:255],
            file_size=size,
            mime_type=mime[:100],
        )


def _save_receive(*, lines: list[dict], actor_user_id: uuid.UUID, **fields) -> GoodsReceive:
    """The receive, its lines, and one stock movement per tracked item accepted."""
    receive = GoodsReceive.all_territories.create(
        receive_no=_next_no(GoodsReceive.all_territories, "receive_no", "GRN"),
        created_by_user_id=actor_user_id,
        **fields,
    )
    accepted: dict = {}
    for line in lines:
        GoodsReceiveLine.all_territories.create(
            territory_id=receive.territory_id,
            receive=receive,
            created_by_user_id=actor_user_id,
            **line,
        )
        item = line["item"]
        if item.track_inventory and line["accepted"]:
            _, so_far = accepted.get(item.id, (item, 0))
            accepted[item.id] = (item, so_far + line["accepted"])
    for item, quantity in accepted.values():
        post_movement(
            item=item,
            quantity=quantity,
            kind=MovementKind.RECEIVE,
            source_type="receive",
            source_id=receive.id,
            source_number=receive.receive_no,
            note=receive.vendor_name,
            movement_date=receive.receive_date,
            actor_user_id=actor_user_id,
        )
    return receive


@tenant_atomic
def receive_goods(
    *,
    purchase_order_id,
    lines: list[dict],
    actor_user_id: uuid.UUID,
    receive_date=None,
    challan_no: str = "",
    notes: str = "",
    files: list | None = None,
) -> GoodsReceive:
    """
    RECEIVE GOODS against a sent purchase order. Each line says how many were
    accepted and how many rejected (with why); together never more than is still
    pending on that line. Accepted goods go into stock.
    """
    po = PurchaseOrder.objects.select_for_update().filter(id=purchase_order_id).first()
    if po is None:
        raise PurchaseOrderNotFoundError()
    if po.status != PurchaseOrderStatus.SENT:
        raise ConflictError(
            f"{po.po_no} is {po.get_status_display().lower()}. Only a sent purchase order "
            "can be received.",
            code="purchase_order_not_sent",
        )
    receive_date = receive_date or timezone.localdate()
    if receive_date > timezone.localdate():
        raise InvalidInputError("The received date cannot be in the future.")
    order_lines = {line.id: line for line in receiving.goods_lines(po)}
    done = receiving.received_by_line(po)
    cleaned: list[dict] = []
    seen: set = set()
    for line in lines:
        accepted, rejected = line.get("accepted") or 0, line.get("rejected") or 0
        if not accepted and not rejected:
            continue
        order_line = order_lines.get(line["purchase_order_item_id"])
        if order_line is None or order_line.id in seen:
            raise InvalidInputError("Receive only the goods on this purchase order, once each.")
        seen.add(order_line.id)
        name = order_line.item_name or order_line.product.name
        pending = order_line.quantity - done.get(order_line.id, (0, 0))[0]
        if accepted + rejected > pending:
            raise InvalidInputError(
                f"{name}: only {pending} still to receive, {accepted + rejected} entered."
            )
        reason = (line.get("reject_reason") or "").strip()
        if rejected and not reason:
            raise InvalidInputError(f"{name}: say why {rejected} were rejected.")
        cleaned.append(
            {
                "purchase_order_item": order_line,
                "item": order_line.product,
                "accepted": accepted,
                "rejected": rejected,
                "reject_reason": reason if rejected else "",
                "rate": order_line.rate,
            }
        )
    if not cleaned:
        raise InvalidInputError("Enter how many you received.")
    receive = _save_receive(
        lines=cleaned,
        actor_user_id=actor_user_id,
        territory_id=po.territory_id,
        purchase_order=po,
        vendor_id=po.vendor_id,
        vendor_name=po.vendor_name,
        receive_date=receive_date,
        challan_no=(challan_no or "").strip(),
        notes=(notes or "").strip(),
    )
    _save_receive_files(receive, files, actor_user_id)
    return receive


@tenant_atomic
def receive_for_bill(*, bill, actor_user_id: uuid.UUID) -> GoodsReceive | None:
    """
    GOODS BILLED BEFORE ANYBODY RECEIVED THEM come in with the bill, as a receive of
    their own. From an order: all its goods -- unless a receive already exists, when
    the store is counting them in and the bill moves nothing. Standalone: the
    tracked items on the bill. Returns None when the bill brings nothing in.
    """
    po = bill.purchase_order
    if po is not None:
        PurchaseOrder.all_territories.select_for_update().get(id=po.id)
        if receiving.live_receives(po):
            return None
        lines = [
            {
                "purchase_order_item": line,
                "item": line.product,
                "accepted": line.quantity,
                "rate": line.rate,
            }
            for line in receiving.goods_lines(po)
        ]
    else:
        bill_items = bill.items.model.all_territories.filter(bill=bill).select_related("product")
        lines = [
            {"item": line.product, "accepted": line.quantity, "rate": line.rate}
            for line in bill_items
            if line.product_id and line.product.track_inventory
        ]
    if not lines:
        return None
    return _save_receive(
        lines=lines,
        actor_user_id=actor_user_id,
        territory_id=bill.territory_id,
        purchase_order=po,
        vendor_id=bill.vendor_id,
        vendor_name=bill.vendor_name,
        receive_date=bill.bill_date,
        bill_id=bill.id,
        bill_no=bill.bill_no,
        notes=f"Came in with bill {bill.bill_no}",
    )


def _void_receive(receive: GoodsReceive, *, reason: str, actor_user_id) -> None:
    _reverse_document(
        source_type="receive",
        source_id=receive.id,
        number=receive.receive_no,
        actor_user_id=actor_user_id,
    )
    receive.status = GoodsReceiveStatus.VOID
    receive.voided_at = timezone.now()
    receive.void_reason = reason
    receive.updated_by_user_id = actor_user_id
    receive.save(
        update_fields=["status", "voided_at", "void_reason", "updated_by_user_id", "updated_at"]
    )


@tenant_atomic
def void_goods_receive(*, receive_id, actor_user_id: uuid.UUID, reason: str) -> GoodsReceive:
    """
    Undo a receive: its goods leave stock again. Refused once the order is billed
    (void the bill first) and when some of the goods are already sold.
    """
    receive = GoodsReceive.objects.select_for_update().filter(id=receive_id).first()
    if receive is None:
        raise InventoryRecordNotFoundError("Goods receive")
    if receive.status == GoodsReceiveStatus.VOID:
        raise ConflictError(f"{receive.receive_no} is already void.", code="receive_void")
    if not (reason or "").strip():
        raise InvalidInputError("Say why it is voided.")
    bill_no = receive.bill_no
    if not bill_no and receive.purchase_order_id:
        bill = receive.purchase_order.bills(manager="all_territories").exclude(status="VOID")
        bill_no = bill.values_list("bill_no", flat=True).first() or ""
    if bill_no:
        raise ConflictError(
            f"{receive.receive_no} is billed on {bill_no}. Void the bill first.",
            code="receive_billed",
        )
    _void_receive(receive, reason=reason.strip(), actor_user_id=actor_user_id)
    return receive


@tenant_atomic
def void_receive_of_bill(*, bill, actor_user_id: uuid.UUID) -> None:
    """Goods that came in with a bill go back out when that bill is voided."""
    for receive in GoodsReceive.all_territories.select_for_update().filter(
        bill_id=bill.id, status=GoodsReceiveStatus.RECEIVED
    ):
        _void_receive(receive, reason=f"Bill {bill.bill_no} voided", actor_user_id=actor_user_id)


# ============================================================================
# Shipments (Step 3, 2026-12-23): dispatch only, no stock
# ============================================================================


def _visible_package(package_id) -> Package:
    """In the person's reach (as Packaging's list decides), and locked."""
    if sales_selectors.get_package(package_id=package_id) is None:
        raise InventoryRecordNotFoundError("Package")
    return Package.all_territories.select_for_update().get(id=package_id)


def _live_shipment(package: Package) -> Shipment | None:
    return (
        Shipment.all_territories.filter(package=package)
        .exclude(status=ShipmentStatus.CANCELLED)
        .first()
    )


def _clean_transport(details: dict) -> dict:
    """Transport details as typed. An e-way bill number is 12 digits, spaces allowed."""
    cleaned = {k: v.strip() if isinstance(v, str) else v for k, v in details.items()}
    for key in ("vehicle_no", "transporter_id"):
        if cleaned.get(key):
            cleaned[key] = cleaned[key].upper()
    eway = (cleaned.get("eway_bill_no") or "").replace(" ", "")
    if eway and not (eway.isdigit() and len(eway) == 12):
        raise InvalidInputError("An e-way bill number has 12 digits.")
    if "eway_bill_no" in cleaned:
        cleaned["eway_bill_no"] = eway
    return cleaned


@tenant_atomic
def ship_package(
    *,
    package_id,
    actor_user_id: uuid.UUID,
    shipped_on=None,
    reason: str = TransportReason.SUPPLY,
    place_of_supply: str = "",
    **transport,
) -> Shipment:
    """The goods leave: the shipment, and its delivery challan numbered and frozen."""
    package = _visible_package(package_id)
    if package.status != PackageStatus.PACKED:
        raise ConflictError(f"{package.package_no} is void.", code="package_void")
    if _live_shipment(package):
        raise ConflictError(f"{package.package_no} is already shipped.", code="already_shipped")
    shipped_on = shipped_on or timezone.localdate()
    if shipped_on < package.package_date:
        raise InvalidInputError("The shipped date cannot be before the package date.")
    transport = _clean_transport(transport)
    paper = challan.work_out(package, reason=reason, place_of_supply=place_of_supply)
    return Shipment.objects.create(
        territory_id=package.territory_id,
        package=package,
        shipped_on=shipped_on,
        reason=reason,
        challan_no=challan.next_number(package.territory_id, shipped_on),
        challan=paper,
        created_by_user_id=actor_user_id,
        **transport,
    )


def _shipment_on_its_way(shipment_id) -> Shipment:
    shipment = Shipment.objects.select_for_update().filter(id=shipment_id).first()
    if shipment is None:
        raise InventoryRecordNotFoundError("Shipment")
    if shipment.status != ShipmentStatus.SHIPPED:
        raise ConflictError(
            f"This shipment is {shipment.get_status_display().lower()} and cannot be changed.",
            code="shipment_closed",
        )
    return shipment


@tenant_atomic
def update_transport(*, shipment_id, actor_user_id: uuid.UUID, **transport) -> Shipment:
    """
    Vehicle, LR, e-way bill... known only once the goods are booked -- the e-way bill
    portal asks for the challan number first. The challan's own figures stay as they are.
    """
    shipment = _shipment_on_its_way(shipment_id)
    for key, value in _clean_transport(transport).items():
        setattr(shipment, key, value)
    shipment.updated_by_user_id = actor_user_id
    shipment.save()
    return shipment


@tenant_atomic
def deliver_shipment(
    *, shipment_id, actor_user_id: uuid.UUID, delivered_on=None, received_by: str = ""
) -> Shipment:
    shipment = _shipment_on_its_way(shipment_id)
    delivered_on = delivered_on or timezone.localdate()
    if delivered_on < shipment.shipped_on:
        raise InvalidInputError("The delivered date cannot be before the shipped date.")
    shipment.status = ShipmentStatus.DELIVERED
    shipment.delivered_on = delivered_on
    shipment.received_by = (received_by or "").strip()
    shipment.updated_by_user_id = actor_user_id
    shipment.save()
    return shipment


@tenant_atomic
def cancel_shipment(*, shipment_id, actor_user_id: uuid.UUID) -> Shipment:
    """
    Shipped by mistake: the package goes back to packed. The challan is kept, cancelled:
    its number is part of a consecutive series and is never given out again.
    """
    shipment = _shipment_on_its_way(shipment_id)
    shipment.status = ShipmentStatus.CANCELLED
    shipment.cancelled_at = timezone.now()
    shipment.updated_by_user_id = actor_user_id
    shipment.save()
    return shipment


@tenant_atomic
def void_package(*, package_id, actor_user_id: uuid.UUID, reason: str = "") -> Package:
    """Packaging's void, refused once the package has gone out."""
    package = _visible_package(package_id)
    if _live_shipment(package):
        raise ConflictError(
            f"{package.package_no} is shipped. Cancel the shipment first.",
            code="package_shipped",
        )
    return sales_services.void_package(
        package_id=package_id, actor_user_id=actor_user_id, reason=reason
    )
