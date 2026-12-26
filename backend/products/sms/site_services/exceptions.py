from shared.exceptions import (
    AuthorizationError,
    ConflictError,
    InvalidInputError,
    NotFoundError,
)


class AssetSerialTakenError(ConflictError):
    """
    Another asset in the organisation already has this serial number (any
    case). Serial numbers are optional and unique when given (2026-12-01).
    """

    code = "asset_serial_taken"

    def __init__(self, serial_number: str) -> None:
        super().__init__(message=f"Another asset already has the serial number “{serial_number}”.")


class SeenOnlyByVisitError(AuthorizationError):
    """
    The person sees this work order or asset only because of a visit they (or
    somebody below them) go on, which is to read, never to change (the owner,
    2026-12-26). Not "not found": they are looking at it.
    """

    code = "seen_only_by_visit"

    def __init__(self, what: str) -> None:
        super().__init__(message=f"You see this {what} because of a visit. You cannot change it.")


def not_found(resource: str) -> NotFoundError:
    return NotFoundError(code="not_found", message=f"{resource} not found.")


def validation_error(msg: str) -> InvalidInputError:
    return InvalidInputError(code="validation_error", message=msg)


def conflict_error(msg: str) -> ConflictError:
    return ConflictError(code="conflict", message=msg)
