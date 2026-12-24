"""
The role catalogue endpoint, under /api/v1/orgs/<slug>/admin/roles.

Permission -> deserialize -> call a selector -> serialize. No business rules.

ORGANIZATION-SCOPED, AND SINCE THE ROLE BUILDER ORGANIZATION-SPECIFIC. Built-in
roles are the same for every customer; an organisation's own roles (C72 piece
5) are returned to that organisation only (`roles_for_organization`).
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework.request import Request
from rest_framework.response import Response

from core.organizations.api.base import OrgScopedAPIView
from core.organizations.selectors import roles_seen_q
from core.permissions.api.serializers import RoleSerializer
from core.permissions.selectors import role_catalogue


class RolesView(OrgScopedAPIView):
    """
    Every built-in role: what it is called, which app it belongs to, whether it
    scopes to a dealership, and whether holding it administers that scope.

    THE ROLE PICKERS READ THIS, which is why the requirement is an "any of" and
    not `admin.role.view` alone. (The Admin panel's Roles tab used to read it
    too; since 2026-11-18 it lists the Admin panel's own roles from
    `/admin/panel-roles/` instead, and app roles are not on it.)

    - **The invite and edit forms** need role NAMES to render a picker.
      A dealer admin holds `admin.user.create` and `admin.user.update` and
      deliberately does NOT hold `admin.role.view`: the DMS System
      administrator role grants the `users` module and not the `roles` one.

    Gating on `admin.role.view` alone would therefore have left a dealer admin
    able to invite somebody and unable to say what they would be -- an empty
    select, with no error to explain it. Assigning a role needs its name, which
    `roles.ts` has said in a docstring since before the backend existed.

    THE ALTERNATIVE WAS A DATA MIGRATION adding `admin.role.view` to the DMS
    System administrator role. Not taken: permissions drive module visibility
    (C42), so granting it would put a Roles item in every dealer admin's
    sidebar. That is a product decision about what C23's "narrowed"
    Administration contains, not a side effect to pick up while wiring an
    endpoint. Recorded as Q35.
    """

    # Assign applications and the app tile's Edit are role pickers too (C83,
    # 2026-11-20): without them here, somebody holding only `assign_app` or
    # `edit_app` would open a dialog with an empty role list.
    required_any_permission: ClassVar[list[str]] = [
        "admin.role.view",
        "admin.user.create",
        "admin.user.update",
        "admin.user.assign_app",
        "admin.user.edit_app",
    ]

    # Nothing on top of the "any of" above. Spelled out rather than left to
    # the default, because the base class treats an unanswered
    # `required_permissions` as a configuration error and this is the answer.
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        # R2: only the roles the asker may see -- never another territory's.
        seen = roles_seen_q(self.membership, self.organization)
        return Response(
            RoleSerializer(role_catalogue(self.organization.id, seen), many=True).data
        )
