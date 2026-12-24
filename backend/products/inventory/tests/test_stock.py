"""
INVENTORY STEP 1 (the owner, 2026-12-22): stock lives in a ledger, moves only through
`post_movement()`, is counted in whole numbers, never goes below 0, and is valued at the
item's own cost price. Goods only -- services and AMCs never carry stock.
"""

from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, subscribe
from core.accounts.models import User
from core.organizations.models import ActivationCode, Organization
from core.organizations.services import sign_up
from products.inventory import selectors, services
from products.inventory.exceptions import (
    ItemNotTrackedError,
    NotEnoughStockError,
    TrackedItemNeedsCostError,
)
from products.inventory.models import (
    AdjustmentStatus,
    MovementKind,
    StockBalance,
    StockMovement,
)
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

ACTOR = uuid.uuid4()


@pytest.fixture(autouse=True)
def tenant():
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield
    finally:
        current_tenant_db.reset(token)


def an_item(name="Pump 1HP", *, track=True, opening=10, cost="1000.00", **extra):
    fields = {
        "name": name,
        "item_type": "GOODS",
        "unit": "nos",
        "is_sellable": True,
        "base_price": Decimal("1500.00"),
        "is_purchasable": cost is not None,
        "cost_price": Decimal(cost) if cost is not None else None,
        "track_inventory": track,
        "opening_stock": opening if track else None,
        **extra,
    }
    return services.create_item(territory_id=None, actor_user_id=ACTOR, **fields)


def on_hand(item) -> int:
    return StockBalance.objects.get(item=item).on_hand


def a_reason(name="Count difference", direction="BOTH"):
    return services.create_reason(name=name, direction=direction, actor_user_id=ACTOR)


def adjust(item, quantity, *, reason=None, post=True):
    return services.create_adjustment(
        reason_id=(reason or a_reason(f"R{uuid.uuid4().hex[:6]}")).id,
        lines=[{"item_id": item.id, "quantity": quantity}],
        post=post,
        actor_user_id=ACTOR,
    )


class TestTrackInventory:
    def test_opening_stock_is_the_first_ledger_row_at_cost_price(self):
        item = an_item(opening=10, cost="1000.00")

        assert on_hand(item) == 10
        movement = StockMovement.objects.get(item=item)
        assert movement.kind == MovementKind.OPENING
        assert movement.quantity == 10
        assert movement.value == Decimal("10000.00")

    def test_zero_opening_stock_tracks_with_nothing_moved(self):
        item = an_item(opening=0)

        assert on_hand(item) == 0
        assert not StockMovement.objects.filter(item=item).exists()

    def test_a_tracked_item_needs_a_cost_price(self):
        with pytest.raises(TrackedItemNeedsCostError):
            an_item(cost=None)

    def test_a_service_is_never_stocked(self):
        with pytest.raises(InvalidInputError):
            an_item("AMC Gold", item_type="SERVICE", unit="")

    def test_opening_stock_is_a_whole_number(self):
        with pytest.raises(InvalidInputError):
            an_item(opening=Decimal("2.5"))

    def test_an_untracked_item_has_no_stock(self):
        item = an_item(track=False)

        assert not StockBalance.objects.filter(item=item).exists()
        with pytest.raises(ItemNotTrackedError):
            adjust(item, 5)

    def test_tracking_started_later_on_edit_posts_the_opening_once(self):
        item = an_item(track=False)
        services.update_item(
            item_id=item.id,
            actor_user_id=ACTOR,
            organisation_level=True,
            track_inventory=True,
            opening_stock=4,
        )
        services.update_item(
            item_id=item.id, actor_user_id=ACTOR, organisation_level=True, reorder_point=2
        )

        assert on_hand(item) == 4
        assert StockMovement.objects.filter(item=item).count() == 1


class TestAdjustments:
    def test_a_draft_moves_nothing_until_posted(self):
        item = an_item(opening=10)
        draft = adjust(item, -3, post=False)

        assert on_hand(item) == 10
        services.post_adjustment(adjustment_id=draft.id, actor_user_id=ACTOR)
        assert on_hand(item) == 7
        draft.refresh_from_db()
        assert draft.status == AdjustmentStatus.POSTED

    def test_stock_never_goes_below_zero(self):
        item = an_item(opening=2)

        with pytest.raises(NotEnoughStockError):
            adjust(item, -3)
        assert on_hand(item) == 2

    def test_void_writes_the_reverse(self):
        item = an_item(opening=10)
        posted = adjust(item, -4)
        services.void_adjustment(adjustment_id=posted.id, actor_user_id=ACTOR, reason="typo")

        assert on_hand(item) == 10
        kinds = list(StockMovement.objects.filter(item=item).values_list("kind", flat=True))
        assert sorted(kinds) == sorted(
            [MovementKind.OPENING, MovementKind.ADJUSTMENT, MovementKind.REVERSAL]
        )

    def test_void_of_an_increase_is_refused_once_the_stock_has_gone(self):
        item = an_item(opening=0)
        found = adjust(item, 5)
        adjust(item, -5)

        with pytest.raises(NotEnoughStockError):
            services.void_adjustment(adjustment_id=found.id, actor_user_id=ACTOR)

    def edit(self, posted, *lines, **changes):
        return services.update_adjustment(
            adjustment_id=posted.id,
            reason_id=changes.pop("reason_id", posted.reason_id),
            lines=[{"item_id": item.id, "quantity": quantity} for item, quantity in lines],
            actor_user_id=ACTOR,
            **changes,
        )

    def test_editing_a_posted_adjustment_moves_only_the_difference(self):
        pump, valve = an_item("Pump", opening=20), an_item("Valve", opening=5)
        posted = adjust(pump, -18)

        edited = self.edit(posted, (pump, -8), (valve, -1))  # typed wrong, and one missed
        assert (on_hand(pump), on_hand(valve)) == (12, 4)
        assert edited.status == AdjustmentStatus.POSTED
        assert edited.adjustment_no == posted.adjustment_no
        assert edited.edited_at is not None
        rows = StockMovement.objects.filter(source_id=posted.id, item=pump).order_by("created_at")
        assert [(r.quantity, r.note) for r in rows][1:] == [(10, "Edited: was -18, now -8")]

        self.edit(posted, (valve, -1))  # the pump taken off it altogether
        assert (on_hand(pump), on_hand(valve)) == (20, 4)
        # Void still puts back exactly what it holds now.
        services.void_adjustment(adjustment_id=posted.id, actor_user_id=ACTOR)
        assert (on_hand(pump), on_hand(valve)) == (20, 5)
        with pytest.raises(ConflictError, match="void"):
            self.edit(posted, (valve, -2))

    def test_an_edit_is_judged_by_where_stock_ends(self):
        item = an_item(opening=0)
        found = adjust(item, 5)
        adjust(item, -4)  # 1 left

        self.edit(found, (item, 4))  # taking 5 back first would have gone below 0
        assert on_hand(item) == 0
        with pytest.raises(NotEnoughStockError):
            self.edit(found, (item, 3))
        assert on_hand(item) == 0

    def test_a_new_date_moves_the_stock_to_that_day(self):
        item = an_item(opening=10)
        StockMovement.objects.filter(item=item).update(movement_date=datetime.date(2026, 4, 1))
        posted = adjust(item, -4)
        self.edit(posted, (item, -4), adjustment_date=datetime.date(2026, 5, 1))

        assert on_hand(item) == 6
        in_may = selectors.stock_ledger(item=item, date_to=datetime.date(2026, 5, 31))
        assert in_may["closing"] == 6

    def test_a_new_reason_moves_nothing_and_an_unused_one_may_stay(self):
        item = an_item(opening=10)
        wrong, right = a_reason("Lost", "DECREASE"), a_reason("Damaged", "DECREASE")
        posted = adjust(item, -1, reason=wrong)
        self.edit(posted, (item, -1), reason_id=right.id)
        assert on_hand(item) == 9
        row = StockMovement.objects.get(source_id=posted.id)
        assert row.note == "Damaged"

        services.update_reason(reason_id=right.id, actor_user_id=ACTOR, is_active=False)
        self.edit(posted, (item, -2), reason_id=right.id)
        assert on_hand(item) == 8

    def test_a_reason_that_only_takes_out_refuses_an_increase(self):
        item = an_item(opening=10)
        damaged = a_reason("Damaged", "DECREASE")

        with pytest.raises(InvalidInputError):
            adjust(item, 2, reason=damaged)

    def test_numbers_run_in_one_series(self):
        item = an_item(opening=10)
        first, second = adjust(item, -1), adjust(item, -1)

        assert first.adjustment_no.startswith("ADJ/")
        assert first.adjustment_no.endswith("/0001")
        assert second.adjustment_no.endswith("/0002")


class TestReads:
    def test_stock_on_hand_values_at_cost_price(self):
        item = an_item(opening=6, cost="250.00", reorder_point=6)

        row = next(r for r in selectors.stock_on_hand() if r["item_id"] == item.id)
        assert row["on_hand"] == 6
        assert row["value"] == Decimal("1500.00")
        assert row["status"] == "LOW"

    def test_the_ledger_has_opening_and_closing_for_a_period(self):
        item = an_item(opening=10)
        StockMovement.objects.filter(item=item).update(movement_date=datetime.date(2026, 4, 1))
        adjust(item, -2)

        ledger = selectors.stock_ledger(item=item, date_from=datetime.date(2026, 5, 1))
        assert ledger["opening"] == 10
        assert [m.quantity for m, _ in ledger["rows"]] == [-2]
        assert ledger["closing"] == 8

    def test_every_items_movements_newest_first_with_its_own_balance(self):
        pump, valve = an_item("Pump", opening=10), an_item("Valve", opening=5)
        StockMovement.objects.update(movement_date=datetime.date(2026, 4, 1))
        adjust(pump, -2)
        adjust(valve, -1)

        found = selectors.all_movements()
        assert [(m.item.name, m.quantity, m.balance) for m in found["rows"]] == [
            ("Valve", -1, 4),
            ("Pump", -2, 8),
            ("Valve", 5, 5),
            ("Pump", 10, 10),
        ]
        # A period leaves rows out, never what they were counted from.
        recent = selectors.all_movements(date_from=datetime.date(2026, 5, 1))
        assert [m.balance for m in recent["rows"]] == [4, 8]
        assert not recent["more"]
        assert selectors.all_movements(limit=3)["more"]


# ---- Through the endpoints -------------------------------------------------------------

PASSWORD = "correct horse battery staple"


@pytest.fixture
def org():
    ActivationCode.objects.create(code="CODE-INV")
    result = sign_up(
        activation_code="CODE-INV",
        organization_name="Aqua Works",
        email="owner@inv.test",
        password=PASSWORD,
    )
    Organization.objects.filter(pk=result.organization.pk).update(db_name=TEST_TENANT_ALIAS)
    subscribe(result.organization, "inventory")
    return Organization.objects.get(pk=result.organization.pk)


def test_the_owner_tracks_an_item_and_sees_its_stock(org):
    client = APIClient()
    client.force_authenticate(user=User.objects.get(email="owner@inv.test"))
    base = f"/api/v1/orgs/{org.slug}/inventory"

    made = client.post(
        f"{base}/items/",
        {
            "name": "Blower",
            "item_type": "GOODS",
            "unit": "nos",
            "is_sellable": True,
            "base_price": "900",
            "is_purchasable": True,
            "cost_price": "600",
            "track_inventory": True,
            "opening_stock": 3,
        },
        format="json",
    )
    assert made.status_code == 201, made.content
    assert made.json()["stock_on_hand"] == 3
    assert made.json()["stock_value"] == "1800.00"

    stock = client.get(f"{base}/stock/")
    assert stock.status_code == 200
    assert stock.json()["total_value"] == "1800.00"
    assert stock.json()["items"][0]["on_hand"] == 3

    ledger = client.get(f"{base}/stock/movements/").json()
    assert [(r["item_name"], r["balance"]) for r in ledger["rows"]] == [("Blower", 3)]


def test_a_stranger_cannot_read_the_stock(org):
    User.objects.create_user(email="stranger@inv.test", password=PASSWORD)
    client = APIClient()
    client.force_authenticate(user=User.objects.get(email="stranger@inv.test"))

    assert client.get(f"/api/v1/orgs/{org.slug}/inventory/stock/").status_code == 404
