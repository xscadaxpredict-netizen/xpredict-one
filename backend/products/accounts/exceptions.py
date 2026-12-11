from __future__ import annotations

from shared.exceptions import DomainError


class AccountsError(DomainError):
    code = "accounts_error"
    http_status = 400


class AccountsRecordNotFoundError(DomainError):
    code = "accounts_record_not_found"
    http_status = 404

    def __init__(self, resource: str = "Record"):
        super().__init__(f"{resource} not found.")
