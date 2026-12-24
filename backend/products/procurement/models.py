"""
PROCUREMENT'S OWN TABLES (2026-12-19). Vendors and purchase orders are shared by the
apps (`products/shared`); what is Procurement's alone is how a vendor is judged.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import models

from shared.base_models import TerritoryScopedModel

SCORE_FIELDS = ("quality", "delivery", "price", "service")


class VendorRating(TerritoryScopedModel):
    """
    A VENDOR'S STARS (the owner, 2026-12-19): four 1-5 scores -- quality,
    delivery, price, service -- and their average, given from a bill ("Rate
    vendor" on its panel; one rating per bill, re-rating edits it) or straight
    from the vendor's Ratings tab (no bill). A vendor's stars are the AVERAGE of
    its ratings, worked out when read (`selectors.rating_summary`), never stored
    on the vendor -- so they cannot go stale, and Procurement never writes
    Purchase's `Vendor` table.
    """

    home_follows = ("vendor",)

    vendor = models.ForeignKey("shared.Vendor", on_delete=models.CASCADE, related_name="ratings")
    bill = models.OneToOneField(
        "product_accounts.Bill",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vendor_rating",
    )
    purchase_order = models.ForeignKey(
        "shared.PurchaseOrder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vendor_ratings",
    )
    quality = models.PositiveSmallIntegerField()
    delivery = models.PositiveSmallIntegerField()
    price = models.PositiveSmallIntegerField()
    service = models.PositiveSmallIntegerField()
    overall = models.DecimalField(max_digits=3, decimal_places=2)
    comment = models.TextField(blank=True, default="")

    class Meta:
        db_table = "procurement_vendor_rating"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["territory_id", "vendor", "-created_at"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(**{f"{name}__gte": 1}) & models.Q(**{f"{name}__lte": 5}),
                name=f"procurement_rating_{name}_1_to_5",
            )
            for name in SCORE_FIELDS
        ]

    def work_out_overall(self) -> None:
        total = sum(getattr(self, name) for name in SCORE_FIELDS)
        self.overall = (Decimal(total) / Decimal(len(SCORE_FIELDS))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    def __str__(self) -> str:
        return f"{self.vendor_id}: {self.overall}"
