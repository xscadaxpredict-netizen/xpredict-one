from __future__ import annotations

from shared.exceptions import ConflictError, DomainError, InvalidInputError, NotFoundError


class AccountsError(DomainError):
    code = "accounts_error"
    http_status = 400


class AccountsRecordNotFoundError(DomainError):
    code = "accounts_record_not_found"
    http_status = 404

    def __init__(self, resource: str = "Record"):
        super().__init__(f"{resource} not found.")


class BillCodeNotThreeError(AccountsError):
    code = "bill_code_not_three"

    def __init__(self, territory_name: str, code: str):
        super().__init__(
            f"Territory {territory_name!r} has code {code!r}; "
            "a 3-letter territory code is required to number bills."
        )


class BillNotFoundError(NotFoundError):
    code = "bill_not_found"

    def __init__(self):
        super().__init__("Bill not found.")


class PurchaseOrderNotBillableError(ConflictError):
    """Only a Sent purchase order can be billed."""

    code = "purchase_order_not_billable"

    def __init__(self, status: str):
        super().__init__(f"Only a sent purchase order can be billed; this one is {status.lower()}.")


class PurchaseOrderAlreadyBilledError(ConflictError):
    """One live bill per purchase order (the owner, 2026-12-15)."""

    code = "purchase_order_already_billed"

    def __init__(self, bill_no: str):
        super().__init__(
            f"This purchase order already has bill {bill_no}. Void it to make another."
        )


class DuplicateVendorBillNumberError(ConflictError):
    code = "duplicate_vendor_bill_no"

    def __init__(self, vendor_bill_no: str):
        super().__init__(f"This vendor's bill {vendor_bill_no} is already entered.")


class BillNotVoidableError(ConflictError):
    code = "bill_not_voidable"

    def __init__(self, message: str):
        super().__init__(message)


class PaymentMadeCodeNotThreeError(AccountsError):
    code = "payment_made_code_not_three"

    def __init__(self, territory_name: str, code: str) -> None:
        super().__init__(
            message=(
                f"{territory_name}'s code is '{code or '(none)'}'. Payments are numbered with a "
                "3-letter territory code: set one in DMS settings first."
            )
        )


class InvalidPaymentMadeError(ConflictError):
    """The bills or amounts of a payment do not add up."""

    code = "invalid_payment_made"

    def __init__(self, message: str) -> None:
        super().__init__(message=message)


class BillNotPayableError(ConflictError):
    code = "bill_not_payable"

    def __init__(self, bill_no: str, status_label: str) -> None:
        super().__init__(message=f"Bill {bill_no} is {status_label}: it cannot be paid.")


class AlreadyVoidError(ConflictError):
    code = "already_void"

    def __init__(self, what: str) -> None:
        super().__init__(message=f"This {what} is already void.")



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
