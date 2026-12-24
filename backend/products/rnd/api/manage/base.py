"""
Research & Development's base view (2026-12-21): every Research & Development endpoint
inherits it.
"""

from __future__ import annotations

from typing import ClassVar

from core.api import TenantAPIView
from core.permissions.models import AppCode


class RndBaseView(TenantAPIView):
    """
    Every Research & Development endpoint (2026-12-21). Its OWN app code, so
    the roles and permissions Research & Development gets later fall on
    Research & Development's views, not another app's.

    Permissions are not built yet (the owner, 2026-12-16: none for any app but
    DMS): views declare empty `required_permissions` / `method_permissions`,
    the slots for Research & Development's own codes.
    """

    app_code: str = AppCode.RND
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": [],
        "PUT": [],
        "PATCH": [],
        "DELETE": [],
    }
