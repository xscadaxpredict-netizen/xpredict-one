"""Domain exceptions for DMS Purchase."""

from shared.exceptions import ConflictError, DomainError, NotFoundError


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
