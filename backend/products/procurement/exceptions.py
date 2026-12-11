from __future__ import annotations

from shared.exceptions import DomainError


class ProcurementError(DomainError):
    code = "procurement_error"
    http_status = 400


class ProcurementRecordNotFoundError(DomainError):
    code = "procurement_record_not_found"
    http_status = 404

    def __init__(self, resource: str = "Record"):
        super().__init__(f"{resource} not found.")
