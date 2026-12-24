"""
ITEMS (goods and services) -- shared: one list for every app that sells, buys, stocks or services.
"""

from __future__ import annotations

from django.db import models

from products.shared.source import SourceAppRecord
from shared.base_models import (
    NOT_SET,
    BaseModel,
    TerritoryScopeMissingError,
    allowed_territories,
    item_place,
)

# ============================================================================
# ProductCatalog
# ============================================================================

class ItemType(models.TextChoices):
    """Goods or a service (Zoho's split; decides HSN vs SAC on screen)."""

    GOODS = "GOODS", "Goods"
    SERVICE = "SERVICE", "Service"


#: The units an item is sold in (Items, 2026-11-27). A list, so quotes and
#: reports read the same words; add one here when a customer needs it.
ITEM_UNITS = ("nos", "set", "kg", "litre", "metre", "hour", "visit", "year")


def items_fitting_q(territory_id, root_id) -> models.Q:
    """
    THE ITEMS THAT FIT ONE TERRITORY (R3, the owner 2026-12-18), as a filter:
    at the organisation (its root), the organisation's own (`territory_id`
    NULL), shared or not; at a territory, its own and the organisation's
    SHARED ones; nowhere (None), the shared ones only. Never another
    territory's, above or below -- ticks do not widen items.
    """
    shared = models.Q(territory_id__isnull=True, shared=True)
    if territory_id is None:
        return shared
    if territory_id == root_id:
        return models.Q(territory_id__isnull=True)
    return models.Q(territory_id=territory_id) | shared


def item_fits(item, territory_id, root_id) -> bool:
    """`items_fitting_q()` for one item already loaded."""
    if item.territory_id is None:
        return bool(item.shared) or territory_id == root_id
    return territory_id is not None and item.territory_id == territory_id


class ProductCatalogManager(models.Manager):
    """
    WHICH ITEMS THE PERSON ASKING SEES (R3, the owner 2026-12-18): the owner
    every one; anybody else those that fit where they work
    (`items_fitting_q()`) -- NOT the territory wall, which ticks widen.
    """

    def get_queryset(self):
        allowed = allowed_territories.get()
        # FAIL CLOSED like `TerritoryScopedManager` (merge, 2026-11-23): this
        # branch's scope has a third state, NOT_SET, meaning nobody decided --
        # `main`'s manager would have filtered on it as if it were a list.
        if allowed is NOT_SET:
            raise TerritoryScopeMissingError(
                f"{self.model.__name__} was queried with no dealership scope decided."
            )
        qs = super().get_queryset()
        place = item_place.get()
        if place is NOT_SET:
            # Nobody said where they work: only "everything, on purpose" reads.
            if allowed is None:
                return qs
            raise TerritoryScopeMissingError(
                f"{self.model.__name__} was queried with no item place decided (item_scope)."
            )
        if place is None or place.sees_everything:
            return qs
        return qs.filter(items_fitting_q(place.territory_id, place.root_id))


class ProductCatalog(BaseModel, SourceAppRecord):
    """
    AN ITEM (DMS -> Items, 2026-11-27), in what was the Product Catalog.

    As in Zoho: the item itself (name, optional code, goods or service, unit,
    HSN/SAC, image), then SALES INFORMATION (selling price, tax, sales
    description) and PURCHASE INFORMATION (cost price, purchase description),
    each switched on or off -- at least one, a database check. Only a sellable
    item is offered on quotes. No category and no specs (`0028`).

    Filed at the organisation (territory_id NULL) or at a territory (R3, the
    owner 2026-12-18): a territory's item is seen and picked there only; the
    organisation's at the organisation -- and everywhere when SHARED. See
    `items_fitting_q()`.
    """

    territory_id = models.UUIDField(null=True, blank=True, db_index=True)
    # "Shared with territories" (R3): only on the organisation's own items.
    # Switching it off stops new picking; records already using it keep it.
    shared = models.BooleanField(default=False)

    # ITEMS (the owner, 2026-11-27): this table IS the item list. Its own
    # code (optional; unique when given -- NULL when not, which MySQL lets
    # repeat), Goods or Service, and the unit it is sold in.
    item_code = models.CharField(max_length=40, null=True, blank=True, unique=True)
    item_type = models.CharField(max_length=10, choices=ItemType.choices, default=ItemType.GOODS)
    # Required for GOODS, optional for a SERVICE ("" = none; the owner,
    # 2026-11-27) -- the services' rule.
    unit = models.CharField(max_length=20, blank=True, default="nos")

    name = models.CharField(max_length=255)
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    image = models.FileField(upload_to="products/images/", blank=True, default="")
    is_active = models.BooleanField(default=True)

    # SALES INFORMATION: offered on quotes when switched on.
    is_sellable = models.BooleanField(default=True)
    base_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # selling price
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)  # the tax
    sales_description = models.TextField(blank=True, default="")

    # PURCHASE INFORMATION: what it costs us, when switched on.
    is_purchasable = models.BooleanField(default=False)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    purchase_description = models.TextField(blank=True, default="")

    # INVENTORY (the owner, 2026-11-27, `0029`): "Track inventory for this
    # item", as in Zoho -- GOODS only, and NO accounts (no inventory account,
    # no valuation). Once on it stays on; the opening stock is set when
    # tracking starts and is FIXED after (the owner). One count per item, not
    # per territory. What raises or lowers stock is not decided yet, so stock
    # on hand is the opening stock (`stock_on_hand`).
    track_inventory = models.BooleanField(default=False)
    opening_stock = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    reorder_point = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    # The STORE's shelf name ("Filters"), kept for E-commerce until it is
    # reworked; not on the Items screen.
    category = models.CharField(max_length=100, blank=True, default="")

    objects = ProductCatalogManager()
    all_territories = models.Manager()

    # DELETE TERRITORY takes these along (R4), as `BankAccount`.
    moves_with_territory = True

    @classmethod
    def assert_may_move(cls, *, from_id, to_id) -> None:
        """Item names are unique at a territory: refused, naming the item."""
        from products.shared.exceptions import ItemNameClashAtTargetError

        there = {
            name.lower()
            for name in cls.all_territories.filter(territory_id=to_id).values_list(
                "name", flat=True
            )
        }
        for name in cls.all_territories.filter(territory_id=from_id).values_list(
            "name", flat=True
        ):
            if name.lower() in there:
                raise ItemNameClashAtTargetError(
                    f"The chosen territory already has an item named {name}. Rename one of "
                    "them first, or choose another territory."
                )

    @classmethod
    def move_territory(cls, *, from_id, to_id) -> int:
        """They arrive unshared: the organisation shares an item on purpose."""
        return cls.all_territories.filter(territory_id=from_id).update(territory_id=to_id)

    class Meta:
        db_table = "shared_item"
        indexes = [
            models.Index(fields=["territory_id", "is_active"]),
        ]
        constraints = [
            # Sales or purchase information, or both: an item with neither is nothing.
            models.CheckConstraint(
                condition=models.Q(is_sellable=True) | models.Q(is_purchasable=True),
                name="item_is_sold_or_bought",
            ),
            # Stock is tracked for goods only, and a tracked item has an
            # opening stock; an untracked one has no stock figures at all.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        track_inventory=True,
                        item_type=ItemType.GOODS,
                        opening_stock__isnull=False,
                        opening_stock__gte=0,
                    )
                    | models.Q(
                        track_inventory=False,
                        opening_stock__isnull=True,
                        reorder_point__isnull=True,
                    )
                ),
                name="item_inventory_is_goods_with_opening_stock",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_global(self) -> bool:
        return self.territory_id is None

    @property
    def stock_on_hand(self):
        """The opening stock, until stock movements are decided; None when untracked."""
        return self.opening_stock if self.track_inventory else None
