"""
Administration's base view (2026-12-21): every Administration endpoint
inherits it.
"""

from __future__ import annotations

from typing import ClassVar

from core.api import TenantAPIView
from core.permissions.models import AppCode


class AdministrationBaseView(TenantAPIView):
    """
    Every Administration endpoint (2026-12-21). Its OWN app code, so
    the roles and permissions Administration gets later fall on
    Administration's views, not another app's.

    Permissions are not built yet (the owner, 2026-12-16: none for any app but
    DMS): views declare empty `required_permissions` / `method_permissions`,
    the slots for Administration's own codes.
    """

    app_code: str = AppCode.ADMINISTRATION
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": [],
        "PUT": [],
        "PATCH": [],
        "DELETE": [],
    }
