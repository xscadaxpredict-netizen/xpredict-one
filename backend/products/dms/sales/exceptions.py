"""
Sales-specific failures.

Modules subclass the shared categories rather than inventing their own base:
the category decides the status code, and the `code` is what the frontend
switches on. A new exception here needs no change to the handler.

Keep these named after the *business* situation, not the HTTP outcome ---
`EnquiryAlreadyClosedError`, not `EnquiryConflict`. The category already carries the
outcome; the name should say what actually happened.
"""

from __future__ import annotations

from shared.exceptions import ConflictError, InvalidInputError


class EnquiryAlreadyClosedError(ConflictError):
    """Raised when an already-won or already-lost enquiry is acted on."""

    code = "enquiry_already_closed"
    message = "This enquiry is closed and cannot be modified."


class EnquiryNotAssignableError(ConflictError):
    """The chosen assignee has no active membership at the enquiry's dealer."""

    code = "enquiry_not_assignable"
    message = "That person cannot be assigned work at this dealer."


class DiscountExceedsLimitError(InvalidInputError):
    """A dealer-level discount above the limit the organization set."""

    code = "discount_exceeds_limit"
    message = "The discount exceeds this dealer's limit."


class TerritoryNeedsACodeError(ConflictError):
    """
    A record is being numbered at a territory with no code (2026-11-26). Codes
    are required from then on, but territories made earlier may have none:
    refused here, naming the territory, rather than a number with a hole in it.
    """

    code = "territory_code_missing"

    def __init__(self, name: str) -> None:
        super().__init__(
            message=(
                f"“{name}” has no code yet. Give it one in DMS settings → Territory "
                "Management, then try again: every number carries it (ENQ/DLM/26-27/0001)."
            )
        )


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
