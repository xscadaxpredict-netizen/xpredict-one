"""
A PURCHASE ORDER'S BODY WITH ITS FILES (the owner, 2026-12-18). The form sends
JSON when no file goes with it; with files it sends a multipart form whose
`payload` field is that same JSON and whose `attachments` are the files -- so a
nested `items` list and a null date survive unchanged. One save, one request.

Shared by every app's purchase-order views (DMS, Accounts, E-commerce, Procurement).
"""

from __future__ import annotations

import json

from rest_framework.request import Request

from shared.exceptions import InvalidInputError


def body_and_files(request: Request) -> tuple[dict, list, list]:
    """(the body, the new files, the ids of kept files to remove)."""
    raw = request.data
    files = request.FILES.getlist("attachments") if hasattr(request, "FILES") else []
    if "payload" in raw and isinstance(raw.get("payload"), str):
        try:
            body = json.loads(raw.get("payload"))
        except ValueError as exc:
            raise InvalidInputError("The form could not be read.") from exc
    elif hasattr(raw, "getlist"):
        body = {key: raw.get(key) for key in raw.keys() if key != "attachments"}
    else:
        body = dict(raw)
    if not isinstance(body, dict):
        raise InvalidInputError("The form could not be read.")
    remove = body.pop("remove_attachment_ids", None) or []
    return body, files, [str(r) for r in remove]
