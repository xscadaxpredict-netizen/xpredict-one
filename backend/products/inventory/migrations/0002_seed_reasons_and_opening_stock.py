"""
Inventory Step 1 (2026-12-22), data:

1. The default adjustment reasons (Settings -> Adjustment reasons; renameable after).
2. Items tracked BEFORE the ledger existed (DMS's old Track inventory, 2026-11-27) get their
   balance and an "Opening stock" movement from their `opening_stock`, so on hand matches
   what they showed. Valued at the item's cost price (0 when it has none).
"""

from decimal import Decimal

from django.db import migrations
from django.utils import timezone

REASONS = [
    ("Opening stock", "INCREASE"),
    ("Damaged", "DECREASE"),
    ("Lost / stolen", "DECREASE"),
    ("Found", "INCREASE"),
    ("Count difference", "BOTH"),
    ("Expired", "DECREASE"),
    ("Sample / own use", "DECREASE"),
]


def forwards(apps, schema_editor):
    db = schema_editor.connection.alias
    Reason = apps.get_model("product_inventory", "AdjustmentReason")
    for order, (name, direction) in enumerate(REASONS, start=1):
        Reason.objects.using(db).get_or_create(
            name=name, defaults={"direction": direction, "sort_order": order}
        )

    Item = apps.get_model("dms_sales", "ProductCatalog")
    Balance = apps.get_model("product_inventory", "StockBalance")
    Movement = apps.get_model("product_inventory", "StockMovement")
    today = timezone.localdate()
    for item in Item.objects.using(db).filter(track_inventory=True):
        if Balance.objects.using(db).filter(item_id=item.id).exists():
            continue
        qty = int(item.opening_stock or 0)
        Balance.objects.using(db).create(item_id=item.id, on_hand=qty)
        if qty:
            rate = item.cost_price or Decimal("0")
            Movement.objects.using(db).create(
                item_id=item.id,
                movement_date=today,
                kind="OPENING",
                quantity=qty,
                rate=rate,
                value=rate * qty,
                balance_after=qty,
                source_type="item",
                source_id=item.id,
                source_number=item.item_code or "",
                note="Opening stock",
            )


class Migration(migrations.Migration):
    dependencies = [
        ("product_inventory", "0001_stock_ledger"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
