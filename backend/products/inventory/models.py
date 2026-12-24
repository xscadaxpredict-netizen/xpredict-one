"""
INVENTORY -- where stock lives (the owner, 2026-12-22; plan `context/21-INVENTORY-BUILD-STEPS.md`).

Stock is ONE count per item for the organisation (no warehouses yet), whole numbers only,
and it is VALUED AT THE ITEM'S OWN COST PRICE (the owner: no average cost):
value = on hand x `ProductCatalog.cost_price`.

THE ONE RULE: only `services.post_movement()` writes `StockMovement` or `StockBalance`.
A movement is never edited or deleted; voiding a document writes the reverse.

Services and AMCs are Service items and never carry stock (`track_inventory` is goods only).
Stock is the organisation's, not a territory's: these are `BaseModel`, not territory-scoped.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models import (
    Customer,
    ProductCatalog,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesOrder,
    SalesOrderItem,
    Vendor,
)
from shared.base_models import BaseModel, TerritoryScopedModel


class MovementKind(models.TextChoices):
    OPENING = "OPENING", "Opening stock"
    ADJUSTMENT = "ADJUSTMENT", "Adjustment"
    RECEIVE = "RECEIVE", "Received"
    PACKAGE = "PACKAGE", "Packed"
    SALE = "SALE", "Sold (invoice)"
    SALES_RETURN = "SALES_RETURN", "Sales return"
    VENDOR_RETURN = "VENDOR_RETURN", "Return to vendor"
    REVERSAL = "REVERSAL", "Reversal"


class StockBalance(BaseModel):
    """How many of an item are in stock now. Kept by `post_movement()` only."""

    item = models.OneToOneField(
        ProductCatalog, on_delete=models.PROTECT, related_name="stock_balance"
    )
    on_hand = models.IntegerField(default=0)

    class Meta:
        db_table = "inventory_stock_balance"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(on_hand__gte=0), name="stock_on_hand_not_negative"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_id}: {self.on_hand}"


class StockMovement(BaseModel):
    """THE STOCK LEDGER: one row per stock in (+) or out (-). Never edited."""

    item = models.ForeignKey(
        ProductCatalog, on_delete=models.PROTECT, related_name="stock_movements"
    )
    movement_date = models.DateField(default=timezone.localdate)
    kind = models.CharField(max_length=20, choices=MovementKind.choices)
    quantity = models.IntegerField()  # + in, - out; never 0
    # The item's cost price when it moved, and quantity x that rate.
    rate = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    balance_after = models.IntegerField()
    # The document that moved it: "item" (opening), "adjustment", later "receive", "package"...
    source_type = models.CharField(max_length=30)
    source_id = models.UUIDField(null=True, blank=True)
    source_number = models.CharField(max_length=40, blank=True, default="")
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "inventory_stock_movement"
        indexes = [
            models.Index(fields=["item", "movement_date", "created_at"]),
            models.Index(fields=["source_type", "source_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.quantity:+d} ({self.item_id})"


class ReasonDirection(models.TextChoices):
    INCREASE = "INCREASE", "Increase"
    DECREASE = "DECREASE", "Decrease"
    BOTH = "BOTH", "Both"


class AdjustmentReason(BaseModel):
    """Why stock was adjusted (Settings -> Adjustment reasons). Defaults seeded by `0002`."""

    name = models.CharField(max_length=80, unique=True)
    direction = models.CharField(
        max_length=10, choices=ReasonDirection.choices, default=ReasonDirection.BOTH
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "inventory_adjustment_reason"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class AdjustmentStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    POSTED = "POSTED", "Posted"
    VOID = "VOID", "Void"


class StockAdjustment(BaseModel):
    """
    Damage, loss, found, count difference... Posting moves stock; editing it after that
    moves the difference; voiding reverses it.
    """

    adjustment_no = models.CharField(max_length=24, unique=True)
    adjustment_date = models.DateField(default=timezone.localdate)
    reason = models.ForeignKey(
        AdjustmentReason, on_delete=models.PROTECT, related_name="adjustments"
    )
    reference = models.CharField(max_length=80, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=10, choices=AdjustmentStatus.choices, default=AdjustmentStatus.DRAFT
    )
    posted_at = models.DateTimeField(null=True, blank=True)
    # Last corrected after it was posted (2026-12-24); the ledger has what changed.
    edited_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "inventory_adjustment"
        indexes = [models.Index(fields=["-adjustment_date", "-created_at"])]

    def __str__(self) -> str:
        return self.adjustment_no


class StockAdjustmentLine(BaseModel):
    adjustment = models.ForeignKey(StockAdjustment, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(
        ProductCatalog, on_delete=models.PROTECT, related_name="stock_adjustment_lines"
    )
    quantity = models.IntegerField()  # the change: + found / - damaged

    class Meta:
        db_table = "inventory_adjustment_line"

    def __str__(self) -> str:
        return f"{self.item_id} {self.quantity:+d}"


# ============================================================================
# Goods receives: stock IN from vendors (Step 2, 2026-12-23)
# ============================================================================


class GoodsReceiveStatus(models.TextChoices):
    RECEIVED = "RECEIVED", "Received"
    VOID = "VOID", "Void"


class GoodsReceive(TerritoryScopedModel):
    """
    GOODS ARRIVING FROM A VENDOR (GRN/26-27/0001) -- the one way bought goods come
    into stock, so nothing is counted twice:

    - against a SENT PURCHASE ORDER, by the store (one order, any number of receives);
    - made by the BILL itself when goods were billed and nobody had received them
      (`bill_id` set). Voiding that bill voids it.

    ACCEPTED goes into stock; REJECTED is only noted, and stays pending on the order
    until its replacement arrives. Filed where its order (or bill) is.
    """

    home_kinds = DEALERSHIP_RECORD

    receive_no = models.CharField(max_length=24, unique=True)
    status = models.CharField(
        max_length=10, choices=GoodsReceiveStatus.choices, default=GoodsReceiveStatus.RECEIVED
    )
    receive_date = models.DateField(default=timezone.localdate)
    purchase_order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="goods_receives",
    )
    vendor = models.ForeignKey(
        Vendor, on_delete=models.PROTECT, null=True, blank=True, related_name="goods_receives"
    )
    vendor_name = models.CharField(max_length=255, blank=True, default="")
    # The vendor's delivery challan, as printed on what came with the goods.
    challan_no = models.CharField(max_length=80, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    # The Accounts bill that brought these goods in, when no one received them first.
    bill_id = models.UUIDField(null=True, blank=True, db_index=True)
    bill_no = models.CharField(max_length=24, blank=True, default="")
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "inventory_receive"
        indexes = [models.Index(fields=["territory_id", "-receive_date", "-created_at"])]

    def __str__(self) -> str:
        return self.receive_no


class GoodsReceiveLine(TerritoryScopedModel):
    """One item that arrived: how many were taken in, how many were turned away and why."""

    home_follows = ("receive",)

    receive = models.ForeignKey(GoodsReceive, on_delete=models.CASCADE, related_name="lines")
    purchase_order_item = models.ForeignKey(
        PurchaseOrderItem,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="receive_lines",
    )
    item = models.ForeignKey(ProductCatalog, on_delete=models.PROTECT, related_name="receive_lines")
    accepted = models.PositiveIntegerField(default=0)
    rejected = models.PositiveIntegerField(default=0)
    reject_reason = models.CharField(max_length=255, blank=True, default="")
    # What the order / bill pays per unit, for reference. Stock is valued at the
    # item's own cost price (the owner, 2026-12-22).
    rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        db_table = "inventory_receive_line"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(accepted__gt=0) | models.Q(rejected__gt=0),
                name="receive_line_has_a_quantity",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.item_id} +{self.accepted} (rejected {self.rejected})"


# ============================================================================
# Packaging (package slips created from non-AMC won sales orders)
# ============================================================================


class PackageStatus(models.TextChoices):
    """Packed -> Void (Shipped / Delivered will be added with Shipments)."""

    PACKED = "PACKED", "Packed"
    VOID = "VOID", "Void"


class Package(TerritoryScopedModel):
    """
    A physical package slip (`PKG/<CODE>/<FY4>/<NNNN>`) created from a won
    non-AMC SalesOrder. Supports partial packing across multiple packages.
    """

    home_follows = ("sales_order",)

    sales_order = models.ForeignKey(
        SalesOrder, on_delete=models.PROTECT, related_name="packages"
    )
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="packages"
    )
    package_no = models.CharField(max_length=32)
    status = models.CharField(
        max_length=20, choices=PackageStatus.choices, default=PackageStatus.PACKED
    )
    package_date = models.DateField(default=timezone.localdate)
    shipping_address = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")

    packed_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "inventory_package"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-package_date", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["package_no"], name="uq_package_no"),
        ]

    def __str__(self) -> str:
        return f"{self.package_no} ({self.status})"


class PackageItem(TerritoryScopedModel):
    """A packed line item referencing its SalesOrderItem and packed quantity."""

    home_follows = ("package",)

    package = models.ForeignKey(Package, on_delete=models.CASCADE, related_name="items")
    order_item = models.ForeignKey(
        SalesOrderItem, on_delete=models.PROTECT, related_name="package_items"
    )
    description = models.CharField(max_length=500)
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    quantity = models.PositiveIntegerField()

    class Meta:
        db_table = "inventory_package_line"
        indexes = [
            models.Index(fields=["territory_id", "package_id"]),
            models.Index(fields=["territory_id", "order_item_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["package", "order_item"],
                name="uq_package_item_package_order_item",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="package_item_quantity_positive",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


# ============================================================================
# Shipments: a package on its way (Step 3, 2026-12-23). Moves NO stock -- the
# invoice already took it out.
# ============================================================================


class ShipmentStatus(models.TextChoices):
    SHIPPED = "SHIPPED", "Shipped"
    DELIVERED = "DELIVERED", "Delivered"
    # Kept with its challan number, which is never used again (GST Rule 55).
    CANCELLED = "CANCELLED", "Cancelled"


class TransportReason(models.TextChoices):
    """Why the goods move, as the delivery challan says it."""

    SUPPLY = "SUPPLY", "Supply"
    APPROVAL = "APPROVAL", "Supply on approval"
    JOB_WORK = "JOB_WORK", "Job work"
    REPAIR = "REPAIR", "Repair or replacement"
    EXHIBITION = "EXHIBITION", "Exhibition or demonstration"
    OWN_USE = "OWN_USE", "For own use"
    OTHER = "OTHER", "Others"

    @classmethod
    def supplies(cls) -> tuple[str, ...]:
        """The ones whose challan shows tax: the goods go out as a sale."""
        return (cls.SUPPLY,)


class TransportMode(models.TextChoices):
    """As the e-way bill names them."""

    ROAD = "ROAD", "Road"
    RAIL = "RAIL", "Rail"
    AIR = "AIR", "Air"
    SHIP = "SHIP", "Ship"


class Shipment(TerritoryScopedModel):
    """
    How a package went out, when it reached, and its DELIVERY CHALLAN
    (DC/SIM/2627/0001, `challan.py`). One live shipment per package; a cancelled one
    keeps its number and the package may be shipped again under a new one.
    """

    home_follows = ("package",)

    package = models.ForeignKey(Package, on_delete=models.PROTECT, related_name="shipments")
    status = models.CharField(
        max_length=10, choices=ShipmentStatus.choices, default=ShipmentStatus.SHIPPED
    )
    shipped_on = models.DateField(default=timezone.localdate)

    # NULL only on a shipment made before challans were numbered (2026-12-23).
    challan_no = models.CharField(max_length=16, unique=True, null=True, blank=True)
    # What the challan says, frozen when the goods left (`challan.work_out`).
    challan = models.JSONField(default=dict, blank=True)
    reason = models.CharField(
        max_length=12, choices=TransportReason.choices, default=TransportReason.SUPPLY
    )

    mode = models.CharField(max_length=6, choices=TransportMode.choices, default=TransportMode.ROAD)
    transporter = models.CharField(max_length=120, blank=True, default="")
    # The transporter's GSTIN or e-way bill enrolment number (TRANSIN).
    transporter_id = models.CharField(max_length=15, blank=True, default="")
    vehicle_no = models.CharField(max_length=20, blank=True, default="")
    lr_no = models.CharField(max_length=60, blank=True, default="")
    lr_date = models.DateField(null=True, blank=True)
    eway_bill_no = models.CharField(max_length=20, blank=True, default="")
    boxes = models.PositiveIntegerField(null=True, blank=True)
    weight = models.CharField(max_length=40, blank=True, default="")  # "120 kg", as weighed
    notes = models.TextField(blank=True, default="")

    delivered_on = models.DateField(null=True, blank=True)
    received_by = models.CharField(max_length=120, blank=True, default="")
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "inventory_shipment"
        indexes = [models.Index(fields=["territory_id", "-shipped_on", "-created_at"])]

    def __str__(self) -> str:
        return self.challan_no or f"{self.package_id} {self.status}"
