"""
The rules for items, and for the item on a document's line.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import IntegrityError

from config.transactions import tenant_atomic
from products.shared.exceptions import (
    ItemCodeTakenError,
    ItemNameTakenError,
    ItemNotForThisTerritoryError,
)
from products.shared.models import ITEM_UNITS, ItemType, ProductCatalog, item_fits
from shared.base_models import NOT_SET, item_place
from shared.exceptions import (
    AuthorizationError,
    ConflictError,
    FieldError,
    InvalidInputError,
    not_found,
)


def locked_base_price(item: dict, previous_prices: dict) -> Decimal:
    """
    THE BASE PRICE OF A CATALOGUE ITEM IS NOT THE QUOTE-MAKER'S TO SET. It
    comes from the product catalogue; whoever builds the quote sets only the
    margin. Whatever the client sent for a catalogue item is ignored.

    - Editing a quote keeps the price that product already had on this quote,
      so a catalogue price change never re-prices a quote already sent.
    - A product new to the quote takes today's catalogue price.
    - A custom line (no product) has no catalogue price, so the typed price
      stands.
    """
    product_id = item.get("product_id")
    if not product_id:
        return item.get("base_price", 0)
    if product_id in previous_prices:
        return previous_prices[product_id]
    # Items the person may see (2026-11-27; was `all_units`, a name the territory
    # rename removed, so a catalogue line crashed every save).
    product = ProductCatalog.objects.filter(id=product_id, is_active=True).first()
    if product is None:
        raise InvalidInputError(
            message="A product on this quote no longer exists in the catalogue. "
            "Pick it again or remove the line.",
            product_id=str(product_id),
        )
    return product.base_price


def line_item_name(item: dict, index: int) -> str:
    """
    A line's ITEM NAME, from the item it picks (2026-12-02) -- never the
    client's. A line with no item needs a description (the description is
    otherwise optional, the owner).
    """
    product_id = item.get("product_id")
    if product_id:
        # Checked (`assert_lines_fit`) or already on the record (R3): read as it is.
        product = ProductCatalog.all_territories.filter(id=product_id).only("name").first()
        if product:
            return product.name[:255]
    if not (item.get("description") or "").strip():
        raise InvalidInputError(
            message=f"Line {index + 1}: pick an item or type a description.", line=index + 1
        )
    return ""


def line_unit(item: dict) -> str:
    """A quote line's unit: the one typed on the line, else its item's, else none."""
    if item.get("unit"):
        return str(item["unit"])[:20]
    product_id = item.get("product_id")
    if product_id:
        product = ProductCatalog.all_territories.filter(id=product_id).only("unit").first()
        if product:
            return product.unit
    return ""


def line_text(product_id, item_name: str, description: str) -> str:
    """
    WHAT AN INVOICE LINE SAYS (the owner, 2026-12-15): the ITEM'S NAME first --
    a picked item's line was printing its HSN code alone -- then the line's own
    description, if it adds anything.
    """
    name = (item_name or "").strip()
    if not name and product_id:
        product = ProductCatalog.all_territories.filter(id=product_id).only("name").first()
        name = product.name.strip() if product else ""
    description = (description or "").strip()
    if name and description and description.lower() != name.lower():
        return f"{name} — {description}"[:500]
    return (name or description)[:500]


# ---- Items (the owner, 2026-11-27) -------------------------------------------
#
# The Product Catalog is DMS's ITEM LIST. Who sees an item is the territory
# wall plus Items' sharing default, fixed here until the Sharing tab makes it
# editable: an item filed at the ORGANISATION (territory_id NULL) is "Public:
# Read" -- every territory sees it, only organisation-level people change it;
# an item filed at a territory is "Private" -- its territory and those above
# it see and change it (`ProductCatalogManager` does the seeing).

#: What New Item / Edit may set; anything else is not the form's to change.
ITEM_FIELDS = (
    "name",
    "item_code",
    "item_type",
    "unit",
    "hsn_code",
    # Sales information
    "is_sellable",
    "base_price",
    "gst_rate",
    "sales_description",
    # Purchase information
    "is_purchasable",
    "cost_price",
    "purchase_description",
    # Inventory (no accounts)
    "track_inventory",
    "opening_stock",
    "reorder_point",
)


def _clean_item_fields(fields: dict) -> dict:
    cleaned = {key: value for key, value in fields.items() if key in ITEM_FIELDS}
    for key in ("name", "hsn_code", "sales_description", "purchase_description", "unit"):
        if key in cleaned:
            cleaned[key] = (cleaned[key] or "").strip()
    if "item_code" in cleaned:
        # Optional: an empty code is no code (NULL, which may repeat).
        cleaned["item_code"] = (cleaned["item_code"] or "").strip() or None
    if "name" in cleaned and not cleaned["name"]:
        raise InvalidInputError(message="An item needs a name.")
    # "" is no unit -- allowed for a service only (_assert_goods_have_a_unit).
    if "unit" in cleaned and cleaned["unit"] and cleaned["unit"] not in ITEM_UNITS:
        raise InvalidInputError(message="Pick a unit from the list.", unit=cleaned["unit"])
    if "item_type" in cleaned and cleaned["item_type"] not in ItemType.values:
        raise InvalidInputError(message="An item is goods or a service.")
    return cleaned


def _assert_sold_or_bought(item: ProductCatalog) -> None:
    """
    SALES AND PURCHASE INFORMATION (the owner, 2026-11-27): at least one is
    switched on (the database checks it too), and a section switched on has
    its price -- a selling price to quote, a cost price to buy at.
    """
    if not item.is_sellable and not item.is_purchasable:
        raise InvalidInputError(
            message="Tick Sales information, Purchase information, or both.",
            code="item_neither_sold_nor_bought",
        )
    if item.is_sellable and item.base_price is None:
        raise InvalidInputError(message="Give the selling price.", code="selling_price_missing")
    if item.is_purchasable and item.cost_price is None:
        raise InvalidInputError(message="Give the cost price.", code="cost_price_missing")


def _assert_goods_have_a_unit(item: ProductCatalog) -> None:
    """The unit is required for goods and optional for a service (the owner, 2026-11-27)."""
    if item.item_type == ItemType.GOODS and not item.unit:
        raise InvalidInputError(code="unit_missing", message="Goods need a unit.")


def _apply_inventory(
    item: ProductCatalog, *, was_tracked: bool, old_opening_stock: Decimal | None, cleaned: dict
) -> None:
    """
    TRACK INVENTORY (the owner, 2026-11-27), as in Zoho with no accounts:
    goods only; once tracked an item stays tracked; the opening stock is set
    when tracking starts (0 when not given) and is FIXED after; the reorder
    point stays editable. An untracked item carries no stock figures.
    """
    if was_tracked and not item.track_inventory:
        raise ConflictError(
            code="inventory_tracking_stays_on",
            message="Stock is tracked for this item, and tracking cannot be switched off.",
        )
    if not item.track_inventory:
        item.opening_stock = None
        item.reorder_point = None
        return
    if item.item_type != ItemType.GOODS:
        raise InvalidInputError(
            code="inventory_for_goods_only",
            message="Stock is tracked for goods only, not services.",
        )
    if was_tracked:
        given = cleaned.get("opening_stock", old_opening_stock)
        if given is not None and Decimal(str(given)) != old_opening_stock:
            raise ConflictError(
                code="opening_stock_fixed",
                message="The opening stock is fixed once the item is saved.",
            )
        item.opening_stock = old_opening_stock
    elif item.opening_stock is None:
        item.opening_stock = Decimal("0")
    if item.opening_stock < 0:
        raise InvalidInputError(
            code="opening_stock_negative", message="Opening stock cannot be below 0."
        )
    if item.reorder_point is not None and item.reorder_point < 0:
        raise InvalidInputError(
            code="reorder_point_negative", message="The reorder point cannot be below 0."
        )


def _assert_item_code_free(code: str | None, *, except_id: uuid.UUID | None = None) -> None:
    """Unique in the organisation when given, ignoring case (the column's collation)."""
    if not code:
        return
    clash = ProductCatalog.all_territories.filter(item_code__iexact=code)
    if except_id:
        clash = clash.exclude(id=except_id)
    if clash.exists():
        raise ItemCodeTakenError(code)


def _assert_may_change_item(item: ProductCatalog, *, organisation_level: bool) -> None:
    """
    Items' sharing default (2026-11-27): the organisation's items are Public:
    Read -- seen by everyone, changed only at the organisation level; a
    territory's are changed inside its part of the tree (seeing it already
    means being there, `ProductCatalogManager`).
    """
    if item.territory_id is None and not organisation_level:
        raise AuthorizationError(
            code="item_is_the_organisations",
            message="This item belongs to the organisation. Only the organisation can change it.",
        )


def _assert_item_shareable(territory_id, shared: bool) -> None:
    """Only the organisation's own items are shared with territories (R3)."""
    if shared and territory_id is not None:
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="shared",
                    code="invalid",
                    detail="Only an organisation item can be shared with territories.",
                )
            ]
        )


def _assert_item_name_free(
    name: str, *, territory_id, shared: bool, except_id: uuid.UUID | None = None
) -> None:
    """
    ITEM NAMES (R3, the owner 2026-12-18), ignoring case: unique within one
    territory (the organisation counts as one); a territory's item never takes
    a SHARED organisation item's name (use that one); and an organisation item
    is not shared under a name a territory's item already has. Two territories
    may each have their own item of the same name.
    """
    others = ProductCatalog.all_territories.filter(name__iexact=name)
    if except_id is not None:
        others = others.exclude(pk=except_id)
    here = (
        others.filter(territory_id__isnull=True)
        if territory_id is None
        else others.filter(territory_id=territory_id)
    )
    if here.exists():
        raise ItemNameTakenError(f"Another item here is already named {name}.")
    if territory_id is not None and others.filter(territory_id__isnull=True, shared=True).exists():
        raise ItemNameTakenError(f"The organisation shares an item named {name}: use that one.")
    if territory_id is None and shared and others.filter(territory_id__isnull=False).exists():
        raise ItemNameTakenError(
            f"A territory already has an item named {name}, so it cannot be shared under that "
            "name."
        )


def assert_item_fits(item: ProductCatalog, territory_id) -> None:
    """
    A LINE PICKS ONLY AN ITEM THAT FITS ITS RECORD'S TERRITORY (R3, the owner
    2026-12-18): that territory's own items and the organisation's shared ones;
    at the organisation, the organisation's. Checked on every record with lines
    -- quote, sales order, invoice, purchase order, work order, service report,
    scheduled maintenance, asset -- for items NEW to the record; lines already
    on it keep theirs. Only inside a request (`item_place` set); a script that
    decided "everything" is not refused.
    """
    place = item_place.get()
    if place is NOT_SET or place is None:
        return
    if item_fits(item, territory_id, place.root_id):
        return
    raise ItemNotForThisTerritoryError(
        f"{item.name} is not one of the items of the territory this record is filed at.",
        item_id=str(item.pk),
    )


def assert_lines_fit(product_ids, territory_id, *, kept=frozenset()) -> None:
    """
    `assert_item_fits()` for every item a set of lines names that is NEW to the
    record. An item the person cannot see is "not found" (404) -- never named.
    """
    new = {str(pid) for pid in product_ids if pid} - {str(pid) for pid in kept if pid}
    if not new:
        return
    seen = list(ProductCatalog.objects.filter(pk__in=new))
    if len(seen) != len(new):
        raise not_found("Item")
    for item in seen:
        assert_item_fits(item, territory_id)


@tenant_atomic
def create_item(
    *,
    territory_id: uuid.UUID | None,
    actor_user_id: uuid.UUID,
    image=None,
    shared: bool = False,
    **fields,
) -> ProductCatalog:
    """
    New Item. Filed at `territory_id`: None for the organisation, else a
    territory (R3). `shared` only on an organisation item. Its name is free
    where it is filed (`_assert_item_name_free()`).
    """
    cleaned = _clean_item_fields(fields)
    if not cleaned.get("name"):
        raise InvalidInputError(message="An item needs a name.")
    _assert_item_shareable(territory_id, shared)
    _assert_item_name_free(cleaned["name"], territory_id=territory_id, shared=shared)
    item = ProductCatalog(
        territory_id=territory_id, shared=shared, created_by_user_id=actor_user_id, **cleaned
    )
    if "base_price" not in cleaned and item.is_sellable:
        item.base_price = None  # not given: _assert_sold_or_bought says so
    _assert_sold_or_bought(item)
    _assert_goods_have_a_unit(item)
    _apply_inventory(item, was_tracked=False, old_opening_stock=None, cleaned=cleaned)
    _assert_item_code_free(item.item_code)
    if image:
        item.image = image
    try:
        with tenant_atomic():
            item.save()
    except IntegrityError:
        raise ItemCodeTakenError(item.item_code or "") from None
    return item


@tenant_atomic
def update_item(
    *,
    item_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    organisation_level: bool,
    image=None,
    remove_image: bool = False,
    shared: bool | None = None,
    **fields,
) -> ProductCatalog:
    """
    Edit Item. An item the person cannot see is 404; one they may only read, 403.
    `shared` (None: unchanged) only on an organisation item; its territory is
    fixed. The name is re-checked when it or sharing changes (R3).
    """
    item = ProductCatalog.objects.filter(id=item_id).first()
    if not item:
        raise not_found("Item")
    _assert_may_change_item(item, organisation_level=organisation_level)
    cleaned = _clean_item_fields(fields)
    if shared is not None:
        _assert_item_shareable(item.territory_id, shared)
    new_shared = item.shared if shared is None else shared
    new_name = cleaned.get("name", item.name)
    if new_name.lower() != item.name.lower() or (new_shared and not item.shared):
        _assert_item_name_free(
            new_name, territory_id=item.territory_id, shared=new_shared, except_id=item.id
        )
    item.shared = new_shared
    if "item_code" in cleaned:
        _assert_item_code_free(cleaned["item_code"], except_id=item.id)
    was_tracked, old_opening_stock = item.track_inventory, item.opening_stock
    for key, value in cleaned.items():
        setattr(item, key, value)
    _assert_sold_or_bought(item)
    _assert_goods_have_a_unit(item)
    _apply_inventory(
        item, was_tracked=was_tracked, old_opening_stock=old_opening_stock, cleaned=cleaned
    )
    if image:
        item.image = image
    elif remove_image:
        item.image = ""
    item.updated_by_user_id = actor_user_id
    try:
        with tenant_atomic():
            item.save()
    except IntegrityError:
        raise ItemCodeTakenError(cleaned.get("item_code") or "") from None
    return item


@tenant_atomic
def set_item_active(
    *, item_id: uuid.UUID, actor_user_id: uuid.UUID, organisation_level: bool, active: bool
) -> ProductCatalog:
    """
    Mark an item inactive, or active again. There is no delete: quotes and
    store orders keep their link to it. An inactive item is not offered on new
    quote lines; lines already written keep it.
    """
    item = ProductCatalog.objects.filter(id=item_id).first()
    if not item:
        raise not_found("Item")
    _assert_may_change_item(item, organisation_level=organisation_level)
    item.is_active = active
    item.updated_by_user_id = actor_user_id
    item.save(update_fields=["is_active", "updated_by_user_id", "updated_at"])
    return item
