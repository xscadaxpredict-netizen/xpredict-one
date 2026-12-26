"""
Keeping files with a record (`RecordFile`).
"""

from __future__ import annotations

import uuid

from products.shared.models import RecordFile
from shared.exceptions import InvalidInputError

MAX_BYTES = 10 * 1024 * 1024
KINDS = ("application/pdf", "image/")


def keep_files(
    files, *, actor_user_id: uuid.UUID | None, any_kind: bool = False, **record
) -> list[RecordFile]:
    """
    Keep `files` with one record: `keep_files(files, actor_user_id=..., bill=bill)`. PDFs and images
    up to 10 MB each, unless `any_kind`. Lives where the record does.
    """
    kept = []
    for file in files or []:
        name = getattr(file, "name", "") or "attachment"
        size = getattr(file, "size", 0) or 0
        mime = getattr(file, "content_type", "") or ""
        if not any_kind and size > MAX_BYTES:
            raise InvalidInputError(f"{name} is larger than 10 MB.")
        if not any_kind and not mime.startswith(KINDS):
            raise InvalidInputError(f"{name}: attach a PDF or an image.")
        kept.append(
            RecordFile.objects.create(
                created_by_user_id=actor_user_id,
                file=file,
                file_name=name[:255],
                file_size=size,
                mime_type=mime[:100],
                **record,
            )
        )
    return kept
