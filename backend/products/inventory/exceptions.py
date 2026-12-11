from __future__ import annotations

from shared.exceptions import DomainError


class InventoryError(DomainError):
    code = "inventory_error"
    http_status = 400


class InventoryRecordNotFoundError(DomainError):
    code = "inventory_record_not_found"
    http_status = 404

    def __init__(self, resource: str = "Record"):
        super().__init__(f"{resource} not found.")
