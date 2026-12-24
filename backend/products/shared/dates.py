"""
Today, in India: what a date on a quote, an order or a warranty is counted from.
"""

from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo

from django.utils import timezone

#: India: a quote's send date and its last valid day are India's days (the
#: financial-year numbering uses the same zone).
QUOTE_ZONE = ZoneInfo("Asia/Kolkata")


def quote_today() -> datetime.date:
    """Today, in India. The ONE clock validity is measured by (server side)."""
    return timezone.now().astimezone(QUOTE_ZONE).date()
