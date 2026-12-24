"""
What the shared records refuse, by business situation.
"""

from __future__ import annotations

from shared.exceptions import ConflictError, DomainError, NotFoundError


class CustomerNameTakenError(ConflictError):
    """
    Another customer at the same territory already has this name (any case).
    One customer per name per territory is the owner's rule -- an enquiry that
    types the name again links to the existing customer -- so the Customers
    screen refuses a second one instead of making the rule untrue.
    """

    code = "customer_name_taken"

    def __init__(self, name: str) -> None:
        super().__init__(message=f"A customer named “{name}” already exists here.")


class ItemCodeTakenError(ConflictError):
    """Another item already has this code (any case). Codes are optional, unique when given."""

    code = "item_code_taken"

    def __init__(self, item_code: str) -> None:
        super().__init__(message=f"Another item already has the code “{item_code}”.")


class InvalidStatusMoveError(ConflictError):
    """
    A quote or sales order was asked to move to a status its allowed-moves
    table does not list (2026-11-28) -- a double click, or a screen gone stale.
    """

    code = "invalid_status_move"

    def __init__(self, *, document: str, from_label: str, to_label: str) -> None:
        super().__init__(message=f"A {document} that is {from_label} cannot become {to_label}.")


# --- R3: items belong to a territory (the owner, 2026-12-18) -----------------


class ItemNameTakenError(ConflictError):
    """
    New / Edit Item: the name is used by another item of the same territory (the
    organisation counts as one), by a SHARED organisation item (use that one),
    or -- sharing an organisation item -- by a territory's item.
    """

    code = "item_name_taken"
    message = "Another item already has that name."


class ItemNameClashAtTargetError(ConflictError):
    """Delete territory: an item going to the target has the name of one already there (R4)."""

    code = "item_name_clash_at_target"
    message = "The chosen territory already has an item of the same name."


class ItemNotForThisTerritoryError(ConflictError):
    """
    A line picks an item that does not fit the record's territory: another
    territory's, or the organisation's unshared item away from the organisation.
    Lines already on the record keep their item.
    """

    code = "item_not_for_this_territory"
    message = "That item is not one of this territory's items."


class DuplicateVendorNameError(ConflictError):
    code = "duplicate_vendor_name"

    def __init__(self, name: str):
        super().__init__(f"A vendor named {name!r} already exists.")


class VendorNotFoundError(NotFoundError):
    # A NotFoundError, so it IS a 404 (2026-12-11): as a bare DomainError the
    # handler answered 400, whatever `http_status` said -- and a record out of the
    # caller's reach must be indistinguishable from one that does not exist.
    code = "vendor_not_found"
    http_status = 404

    def __init__(self):
        super().__init__("Vendor not found.")


class PurchaseOrderNotFoundError(NotFoundError):
    # A NotFoundError, so it IS a 404 (2026-12-11): as a bare DomainError the
    # handler answered 400, whatever `http_status` said -- and a record out of the
    # caller's reach must be indistinguishable from one that does not exist.
    code = "purchase_order_not_found"
    http_status = 404

    def __init__(self):
        super().__init__("Purchase order not found.")


class PurchaseOrderNotEditableError(ConflictError):
    code = "purchase_order_not_editable"

    def __init__(self, status: str):
        super().__init__(f"Cannot edit a purchase order in {status} status.")


class PurchaseOrderInvalidTransitionError(ConflictError):
    code = "purchase_order_invalid_transition"

    def __init__(self, message: str):
        super().__init__(message)


class PurchaseOrderEmptyLinesError(DomainError):
    code = "purchase_order_empty_lines"
    http_status = 400

    def __init__(self):
        super().__init__("Add at least one item to the purchase order.")


class PurchaseOrderCodeNotThreeError(DomainError):
    code = "purchase_code_not_three"
    http_status = 400

    def __init__(self, territory_name: str, code: str):
        super().__init__(
            f"Territory {territory_name!r} has code {code!r}; "
            "a 3-letter territory code is required to number purchase orders."
        )
