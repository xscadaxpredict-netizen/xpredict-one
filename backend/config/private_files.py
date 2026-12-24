"""
PRIVATE FILES (Q48, the owner 2026-12-08: fixed for service reports first).
In `config/`, not `shared/`: it reads the bound tenant (`config.routers`), and
`shared/` imports nothing local (import-linter).

Everything under `MEDIA_ROOT` is served publicly -- by Django in development and
by Nginx's `/media/` alias in production -- so anybody holding a file's address
can open it. A customer's signature or a photo of their plant must not work like
that. Private files therefore live in a SEPARATE folder, `PRIVATE_MEDIA_ROOT`,
which nothing serves by address: they are handed out only by an authorised
endpoint (service reports, step 2) after it has decided the person may see them.

AND EVERY PRIVATE FILE SITS UNDER ITS ORGANISATION: `<tenant>/...`, the tenant
being the request's (or task's) bound database. Asked with none bound, it
RAISES -- never a shared folder (fail closed on tenant context, CLAUDE.md).
"""

from __future__ import annotations

import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateFileStorage(FileSystemStorage):
    """
    THE PRIVATE STORE: `PRIVATE_MEDIA_ROOT`, READ ON EVERY USE, and NO ADDRESS.

    Two things the plain `FileSystemStorage` gets wrong here, both found by a
    test (2026-12-08):

    - a field's storage is built ONCE, when the model loads, and the plain
      class keeps the folder it saw then -- so a test's (or anything's) later
      `settings.PRIVATE_MEDIA_ROOT` was ignored and test signatures landed in
      the real folder. `base_location` / `location` are read every time.
    - `base_url=None` does NOT mean "no address": the plain class falls back
      to `MEDIA_URL`, which would hand out a public `/media/...` address for a
      private file. `base_url` here is always None, so `.url` RAISES.
    """

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return None


_PRIVATE_STORAGE = PrivateFileStorage()


def private_storage() -> FileSystemStorage:
    """The private store, for a field's `storage=` (one instance; see the class)."""
    return _PRIVATE_STORAGE


class TenantContextMissingForFileError(RuntimeError):
    """A private file was stored with no organisation bound."""


def tenant_file_path(*parts: str, filename: str) -> str:
    """
    `<tenant>/<parts...>/<random><ext>` -- the original name is NOT kept (it is
    the customer's, and may say anything); the extension is.
    """
    from config.routers import current_tenant_db

    tenant = current_tenant_db.get(None)
    if not tenant:
        raise TenantContextMissingForFileError(
            "A private file was stored with no organisation bound; it would land in a "
            "shared folder."
        )
    ext = os.path.splitext(filename or "")[1].lower()[:10]
    return "/".join([tenant, *parts, f"{uuid.uuid4().hex}{ext}"])


# ---------------------------------------------------------------------------
# What a private file may be, and how a checked one is sent (2026-12-08).
# ---------------------------------------------------------------------------

#: The images a report holds, known by their first bytes -- never by the name
#: or the type the browser claimed. No image library: the bytes are enough.
_IMAGE_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": ("png", "image/png"),
    b"\xff\xd8\xff": ("jpg", "image/jpeg"),
}
_CONTENT_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def image_kind(head: bytes) -> str | None:
    """`png` / `jpg` / `webp` when these first bytes are such an image, else None."""
    for magic, (ext, _type) in _IMAGE_SIGNATURES.items():
        if head.startswith(magic):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def private_file_response(field_file):
    """
    SEND A PRIVATE FILE THE CALLER HAS ALREADY BEEN ALLOWED TO SEE. Never call
    this before the check -- it checks nothing itself.

    Development streams it from Django. Production answers with
    `X-Accel-Redirect` to the internal `PRIVATE_FILES_ACCEL_PREFIX` location and
    Nginx sends the bytes. Either way: shown inline, never cached by anybody
    else, never sniffed into another type, and sandboxed if it is ever opened
    on its own -- a file is a picture, not a page.
    """
    from urllib.parse import quote

    from django.http import FileResponse, HttpResponse

    name = field_file.name
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    content_type = _CONTENT_TYPES.get(ext, "application/octet-stream")
    prefix = settings.PRIVATE_FILES_ACCEL_PREFIX
    if prefix:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = prefix.rstrip("/") + "/" + quote(name)
    else:
        response = FileResponse(field_file.open("rb"), content_type=content_type)
    response["Content-Disposition"] = f'inline; filename="{os.path.basename(name)}"'
    response["Cache-Control"] = "private, no-store"
    # `X-Content-Type-Options: nosniff` is NOT set here: Django's
    # SecurityMiddleware puts it on every response (SECURE_CONTENT_TYPE_NOSNIFF,
    # on by default), and the Nginx `/_private/` block on what Nginx sends. A line
    # here would be a check that cannot fail (found by the revert-check).
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response
