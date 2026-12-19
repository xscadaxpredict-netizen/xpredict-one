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


# `TerritoryNeedsACodeError` lives with the numbers it guards (`products/dms/numbering.py`,
# 2026-12-01); named here too, for the code and tests that import it from Sales.
from products.dms.numbering import TerritoryNeedsACodeError  # noqa: E402, F401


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


class InvoiceCodeNotThreeError(ConflictError):
    """
    An invoice is being issued at a territory whose code is not exactly three
    letters or digits (the owner, 2026-11-30). The code is the middle of the
    invoice number, IN/DLM/2627/0001, and GST caps that at 16 characters; codes
    saved before the rule may be longer or shorter. Refused, naming the
    territory, rather than a number GST would not accept.
    """

    code = "territory_code_not_three"

    def __init__(self, name: str, code: str) -> None:
        super().__init__(
            message=(
                f"“{name}” has the code {code!r}, and an invoice number needs exactly 3 "
                "letters or digits (IN/DLM/2627/0001 is GST's 16 characters). Change its code "
                "in DMS settings → Territory Management, then issue again."
            )
        )


class InvalidStatusMoveError(ConflictError):
    """
    A quote or sales order was asked to move to a status its allowed-moves
    table does not list (2026-11-28) -- a double click, or a screen gone stale.
    """

    code = "invalid_status_move"

    def __init__(self, *, document: str, from_label: str, to_label: str) -> None:
        super().__init__(message=f"A {document} that is {from_label} cannot become {to_label}.")


class InvoiceHasPaymentsError(ConflictError):
    """An invoice with payments applied cannot be voided until those payments are voided."""

    code = "invoice_has_payments"
    message = "This invoice has payments applied. Void its payment(s) first."


class PaymentAlreadyVoidError(ConflictError):
    """Raised when trying to void a payment that is already void."""

    code = "payment_already_void"
    message = "This payment is already void."


class InvoiceNotPayableError(ConflictError):
    """Raised when trying to allocate a payment to a void or already-paid invoice."""

    code = "invoice_not_payable"

    def __init__(self, invoice_no: str, status_label: str) -> None:
        super().__init__(
            message=f"Invoice {invoice_no} is {status_label} and cannot receive payments."
        )


class InvalidPaymentAllocationError(InvalidInputError):
    """Raised when payment allocations do not match the payment amount or exceed balance due."""

    code = "invalid_payment_allocation"


class PaymentCodeNotThreeError(ConflictError):
    """Raised when numbering a payment at a territory whose code is not 3 chars."""

    code = "territory_code_not_three"

    def __init__(self, name: str, code: str) -> None:
        super().__init__(
            message=(
                f"“{name}” has the code {code!r}, and a payment number needs exactly 3 "
                "letters or digits (PAY/DLM/2627/0001). Change its code in DMS settings → "
                "Territory Management, then try again."
            )
        )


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
