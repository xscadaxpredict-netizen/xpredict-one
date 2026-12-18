from __future__ import annotations

from shared.exceptions import DomainError


class SmsError(DomainError):
    code = "sms_error"
    http_status = 400
