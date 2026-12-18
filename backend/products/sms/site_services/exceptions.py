from shared.exceptions import ConflictError, InvalidInputError, NotFoundError


class AssetSerialTakenError(ConflictError):
    """
    Another asset in the organisation already has this serial number (any
    case). Serial numbers are optional and unique when given (2026-12-01).
    """

    code = "asset_serial_taken"

    def __init__(self, serial_number: str) -> None:
        super().__init__(message=f"Another asset already has the serial number “{serial_number}”.")


def not_found(resource: str) -> NotFoundError:
    return NotFoundError(code="not_found", message=f"{resource} not found.")


def validation_error(msg: str) -> InvalidInputError:
    return InvalidInputError(code="validation_error", message=msg)


def conflict_error(msg: str) -> ConflictError:
    return ConflictError(code="conflict", message=msg)
