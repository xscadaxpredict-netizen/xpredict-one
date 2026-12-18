from __future__ import annotations

from shared.exceptions import ConflictError, DomainError, NotFoundError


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
        super().__init__(
            f"This vendor's bill {vendor_bill_no} is already entered."
        )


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


class ExpenseCodeNotThreeError(AccountsError):
    code = "expense_code_not_three"

    def __init__(self, territory_name: str, code: str) -> None:
        super().__init__(
            message=(
                f"{territory_name}'s code is '{code or '(none)'}'. Expenses are numbered with a "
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
