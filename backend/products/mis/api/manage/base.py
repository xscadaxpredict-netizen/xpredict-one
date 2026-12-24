"""
MIS's base view (2026-12-21): every MIS endpoint
inherits it.
"""

from __future__ import annotations

from typing import ClassVar

from core.api import TenantAPIView
from core.permissions.models import AppCode


class MisBaseView(TenantAPIView):
    """
    Every MIS endpoint (2026-12-21). Its OWN app code, so
    the roles and permissions MIS gets later fall on
    MIS's views, not another app's.

    Permissions are not built yet (the owner, 2026-12-16: none for any app but
    DMS): views declare empty `required_permissions` / `method_permissions`,
    the slots for MIS's own codes.
    """

    app_code: str = AppCode.MIS
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": [],
        "PUT": [],
        "PATCH": [],
        "DELETE": [],
    }
