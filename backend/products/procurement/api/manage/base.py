"""Procurement's base view (2026-12-17): every Procurement endpoint inherits it."""

from __future__ import annotations

from typing import ClassVar

from core.api import TenantAPIView
from core.organizations.models import Territory
from core.permissions.models import AppCode
from shared.exceptions import ConflictError


class ProcurementBaseView(TenantAPIView):
    """
    Every Procurement endpoint (2026-12-17). Permissions
    are not built yet: views declare empty `required_permissions` /
    `method_permissions`, the slots for Procurement's own codes. Records file in
    DMS's territory tree for now, as the other apps' do.
    """

    app_code: str = AppCode.DMS
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": [],
        "PUT": [],
        "PATCH": [],
        "DELETE": [],
    }

    def home_for(self, model):
        try:
            return super().home_for(model)
        except ConflictError:
            return Territory.objects.root_for(self.organization).id

    def territory_context(self, records) -> dict:
        ids = {r.territory_id for r in records if r and getattr(r, "territory_id", None)}
        names = dict(
            Territory.objects.filter(organization=self.organization, pk__in=ids).values_list(
                "pk", "name"
            )
        )
        return {"territory_names": names, "organisation_name": self.organization.name}
