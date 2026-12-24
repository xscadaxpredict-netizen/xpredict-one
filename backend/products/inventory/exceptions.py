from __future__ import annotations

from shared.exceptions import ConflictError, InvalidInputError, NotFoundError


class InventoryRecordNotFoundError(NotFoundError):
    code = "inventory_record_not_found"

    def __init__(self, resource: str = "Record"):
        super().__init__(f"{resource} not found.")


class ItemNotTrackedError(ConflictError):
    """Stock moves only for goods with "Track inventory" on (services and AMCs never)."""

    code = "item_not_tracked"

    def __init__(self, item_name: str):
        super().__init__(
            f"“{item_name}” does not track stock. Turn on Track inventory for it first."
        )


class NotEnoughStockError(ConflictError):
    """Stock never goes below 0 (the owner's default, 2026-12-22)."""

    code = "not_enough_stock"

    def __init__(self, item_name: str, on_hand: int, wanted: int):
        super().__init__(
            f"Only {on_hand} of “{item_name}” in stock; {wanted} needed.",
            on_hand=on_hand,
            wanted=wanted,
        )

    @classmethod
    def for_lines(cls, short: list[str]) -> NotEnoughStockError:
        """Every short item in one message (an invoice with several lines)."""
        error = cls.__new__(cls)
        ConflictError.__init__(error, "Not enough stock. " + "; ".join(short) + ".")
        return error


class TrackedItemNeedsCostError(InvalidInputError):
    """Stock is valued at the item's cost price (the owner, 2026-12-22): a tracked item has one."""

    code = "tracked_item_needs_cost_price"

    def __init__(self):
        super().__init__("Give the cost price: stock is valued at it.")


class AdjustmentNotDraftError(ConflictError):
    code = "adjustment_not_draft"

    def __init__(self, number: str, status: str):
        super().__init__(f"{number} is {status.lower()}; only a draft can be posted or deleted.")



class OrderNotPackableError(ConflictError):
    """Raised when trying to pack an AMC, draft, or void sales order."""

    code = "order_not_packable"


class InvalidPackageQuantityError(InvalidInputError):
    """Raised when packed quantities are missing, non-positive, or exceed remaining."""

    code = "invalid_package_quantity"


class PackageAlreadyVoidError(ConflictError):
    """Raised when trying to void a package that is already void."""

    code = "package_already_void"
    message = "This package is already void."


class PackageCodeNotThreeError(ConflictError):
    """Raised when numbering a package at a territory whose code is not 3 chars."""

    code = "territory_code_not_three"

    def __init__(self, name: str, code: str) -> None:
        super().__init__(
            message=(
                f"“{name}” has the code {code!r}, and a package number needs exactly 3 "
                "letters or digits (PKG/DLM/2627/0001). Change its code in DMS settings → "
                "Territory Management, then try again."
            )
        )
