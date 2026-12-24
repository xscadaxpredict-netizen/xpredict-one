"""
DMS settings endpoints. Permission -> deserialise -> call the service or
selector -> serialise; nothing else (CLAUDE.md, "Where code goes").
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.organizations.api.base import OrgScopedAPIView
from core.organizations.api.serializers import (
    EditTerritoryRoleSerializer,
    MoveRoleSerializer,
    NewTerritoryRoleSerializer,
    PanelRoleSerializer,
    PositionChoiceSerializer,
    RoleBuilderSerializer,
)
from core.organizations.models import GrantStatus
from core.organizations.selectors import (
    app_roles,
    app_users,
    invitable_roles,
    invite_territories,
    position_choices,
    role_builder,
    roles_for_app_person,
)
from core.organizations.services import (
    create_app_role,
    delete_app_role,
    invitation_for_link,
    invitation_link,
    invite_to_app,
    move_app_role,
    remove_from_app,
    resend_invitation,
    set_app_status,
    update_app_role,
    update_app_user,
)
from core.permissions.models import AppCode
from shared.exceptions import not_found

from .serializers import (
    AppUserSerializer,
    DmsEditSerializer,
    DmsInviteSerializer,
    InvitableRoleSerializer,
)


class DmsUsersView(OrgScopedAPIView):
    """
    `GET .../dms/settings/users/` -- DMS settings -> Users & Roles -> Users:
    everybody who holds DMS, the owner first and always, with each person's
    DMS role, places and status (active, inactive or pending).

    `POST` -- Add User: a person and their DMS role (`invite_to_app()`);
    they get DMS because they are invited from it. Answers 201 with the new
    row, as the list draws it.

    `OrgScopedAPIView`, NOT `TenantAPIView`: the people are control-plane rows,
    so nothing here touches the organisation's own database.

    `dms.user.view` AND `dms.user.create` ARE HELD BY NO ROLE (`permissions/0021`,
    `0022`): the owner has them by rule, so the owner alone reaches this until
    the app-admin role is designed (Q63) -- the same answer the gear and the
    route give in the browser. A VIEW THAT READS AND WRITES NAMES ITS WRITE
    (C81).
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.user.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        people = app_users(self.organization, AppCode.DMS, self.membership)
        return Response(AppUserSerializer(people, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = DmsInviteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        invitation = invite_to_app(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            **payload.validated_data,
        )

        # The new row as the list would show it, so create and list cannot
        # disagree about the shape -- as the Admin panel's Add User does.
        row = next(
            p
            for p in app_users(self.organization, AppCode.DMS, self.membership)
            if p.id == invitation.pk
        )
        return Response(AppUserSerializer(row).data, status=status.HTTP_201_CREATED)


class DmsUserInviteLinkView(OrgScopedAPIView):
    """
    `GET .../dms/settings/users/<id>/invite-link/` -- a pending person's link,
    shown again after Add User (C56), for whoever may add DMS users: the DMS
    side's own door (2026-12-16). The Admin panel's needs `admin.user.create`,
    which only the whole organisation may hold, so a territory admin adding
    people from DMS was refused their own invitee's link. Their reach, as
    everywhere (404 outside); only invitations into DMS.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.view", "dms.user.create"]

    def get(self, request: Request, org_slug: str, user_id: str) -> Response:
        invitation = invitation_for_link(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=AppCode.DMS,
        )
        return Response(
            {"link": invitation_link(invitation), "expires_at": invitation.expires_at}
        )


class DmsUserResendInvitationView(OrgScopedAPIView):
    """
    `POST .../dms/settings/users/<id>/resend-invitation/` -- a new link for a
    pending person, killing the old one (C56), from DMS's own door
    (2026-12-16): whoever may add DMS users, within their reach, invitations
    into DMS only. 204.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.view", "dms.user.create"]

    def post(self, request: Request, org_slug: str, user_id: str) -> Response:
        resend_invitation(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=AppCode.DMS,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsInviteTerritoriesView(OrgScopedAPIView):
    """
    `GET .../dms/settings/invite-territories/` -- where Add User may place
    somebody (TC1): territories running DMS inside the inviter's reach, and
    whether they must choose one. Whoever may invite may read them.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        data = invite_territories(self.organization, self.membership, AppCode.DMS)
        return Response(
            {
                "required": data.required,
                "territories": [
                    {"id": str(t.id), "name": t.name, "kind": t.kind, "depth": t.depth}
                    for t in data.territories
                ],
            }
        )


class DmsInviteRolesView(OrgScopedAPIView):
    """
    `GET .../dms/settings/invite-roles/` -- the roles Add User may give:
    DMS's roles the inviter may see (`invitable_roles()`, R2). With
    `?territory=<id>` only those somebody working there may hold;
    `?territory=none`, somebody placed nowhere. Whoever may invite may read
    them.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        asked = request.query_params.get("territory")
        if asked is None:
            roles = invitable_roles(self.organization, AppCode.DMS, self.membership)
        else:
            roles = invitable_roles(
                self.organization, AppCode.DMS, self.membership, _territory_param(asked)
            )
        return Response(InvitableRoleSerializer(roles, many=True).data)


def _territory_param(asked: str) -> uuid.UUID | None:
    """`?territory=`: `none` is placed nowhere; anything not an id finds nothing (404)."""
    if asked == "none":
        return None
    try:
        return uuid.UUID(asked)
    except ValueError:
        raise not_found("Territory") from None


def _row(organization, person_id, viewer) -> dict:
    """The person as the list draws them, after a change -- so the two cannot disagree."""
    person = next(
        p
        for p in app_users(organization, AppCode.DMS, viewer)
        if str(p.id) == str(person_id)
    )
    return AppUserSerializer(person).data


class DmsUserDetailView(OrgScopedAPIView):
    """
    One person on DMS settings -> Users (the owner, 2026-11-24). ALL ON THEIR
    DMS, not their account (the owner's choice):

    - `PUT` -- Edit: first name, last name, email and DMS role
      (`update_app_user()`). Answers with their row.
    - `DELETE` -- Delete: take DMS away (`remove_from_app()`); they stay in the
      organisation. A pending person left with no app is cancelled. 204.

    The page's view, then each act (C81). All held by no role: the owner alone.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PUT": ["dms.user.update"],
        "DELETE": ["dms.user.delete"],
    }

    def put(self, request: Request, org_slug: str, user_id: str) -> Response:
        payload = DmsEditSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        data = dict(payload.validated_data)
        can_see = data.pop("can_see", None)
        update_app_user(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            person_id=user_id,
            can_see=can_see,
            **data,
        )
        return Response(_row(self.organization, user_id, self.membership))

    def delete(self, request: Request, org_slug: str, user_id: str) -> Response:
        remove_from_app(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=AppCode.DMS,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsUserStatusView(OrgScopedAPIView):
    """
    Deactivate or Activate somebody's DMS: `POST .../users/<id>/deactivate/` or
    `.../activate/` -- the app tile's Disable / Enable (`set_app_status()`).
    Their role and territory are kept, so Activate gives everything back; their
    account and other apps are untouched. One URL per act, as the Admin panel's.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.view", "dms.user.deactivate"]

    # The whole vocabulary; anything else is a URL that does not exist.
    _STATUSES: ClassVar[dict[str, str]] = {
        "activate": GrantStatus.ACTIVE,
        "deactivate": GrantStatus.DISABLED,
    }

    def post(self, request: Request, org_slug: str, user_id: str, action: str) -> Response:
        if action not in self._STATUSES:
            raise not_found("User")

        set_app_status(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=AppCode.DMS,
            status=self._STATUSES[action],
            inside_app=True,
        )
        return Response(_row(self.organization, user_id, self.membership))


class DmsUserRolesView(OrgScopedAPIView):
    """
    `GET .../users/<id>/roles/` -- the roles Edit may give THIS person: DMS's
    roles at the level they are placed (`roles_for_app_person()`), so the
    picker offers exactly what the save accepts.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.view", "dms.user.update"]

    def get(self, request: Request, org_slug: str, user_id: str) -> Response:
        roles = roles_for_app_person(self.organization, AppCode.DMS, user_id, self.membership)
        return Response(InvitableRoleSerializer(roles, many=True).data)


class DmsPositionChoicesView(OrgScopedAPIView):
    """
    `GET .../dms/settings/position-choices/` -- the positions DMS settings ->
    Users' Add User and Edit may give (step 5, 2026-11-27): the organisation's
    one chart (2026-12-17) without the Owner position. Whoever may add or edit
    DMS's users may read them; the chart itself is the Admin panel's.
    """

    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = ["dms.user.create", "dms.user.update"]

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            PositionChoiceSerializer(
                position_choices(self.organization, AppCode.DMS), many=True
            ).data
        )


# ---------------------------------------------------------------------------
# DMS SETTINGS -> USERS & ROLES -> ROLES (2026-11-28, "like the Admin panel"):
# DMS's roles -- the Owner, the built-in ones, the organisation's own -- and
# the role builder, on DMS's section tree (`permissions/0029`). The same
# services as the Admin panel's Roles tab, with `app=AppCode.DMS`.
# `dms.role.*`: held by no role, the owner alone, like the rest of the gear.
# ---------------------------------------------------------------------------


def _role_row(organization, code: str, viewer):
    return next(row for row in app_roles(organization, AppCode.DMS, viewer) if row.code == code)


class DmsRolesView(OrgScopedAPIView):
    """
    The Roles list -- the roles the viewer may see (R2); POST is New Role:
    `{"name", "description", "permissions", "territory"?, "shared"?}` (the
    territory is the owner's to choose; anybody else's role goes to their own).
    """

    required_permissions: ClassVar[list[str]] = ["dms.role.view"]
    # A VIEW THAT READS AND WRITES NAMES EVERY WRITE (C81).
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.role.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            PanelRoleSerializer(
                app_roles(self.organization, AppCode.DMS, self.membership), many=True
            ).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = NewTerritoryRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = create_app_role(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            **payload.validated_data,
        )
        return Response(
            PanelRoleSerializer(_role_row(self.organization, role.code, self.membership)).data,
            status=status.HTTP_201_CREATED,
        )


class DmsRoleDetailView(OrgScopedAPIView):
    """
    One of this organisation's own DMS roles: PUT is Edit Role, DELETE is
    Delete Role (refused while anybody holds it). WRITE-ONLY, so the list's
    view sits beside each act (C81). A built-in role or the Owner: 409.
    """

    required_permissions: ClassVar[list[str]] = ["dms.role.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PUT": ["dms.role.update"],
        "DELETE": ["dms.role.delete"],
    }

    def put(self, request: Request, org_slug: str, role_code: str) -> Response:
        payload = EditTerritoryRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = update_app_role(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            code=role_code,
            **payload.validated_data,
        )
        return Response(
            PanelRoleSerializer(_role_row(self.organization, role.code, self.membership)).data
        )

    def delete(self, request: Request, org_slug: str, role_code: str) -> Response:
        delete_app_role(
            organization=self.organization,
            app=AppCode.DMS,
            code=role_code,
            actor=self.membership,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsRoleMoveView(OrgScopedAPIView):
    """
    Move up / Move down in the order (the owner, 2026-12-23): `POST
    {"direction": "up" | "down"}`. Changing a role is `dms.role.update`, with
    the list's view beside it (C81). Answers with the whole list, renumbered.
    """

    required_permissions: ClassVar[list[str]] = ["dms.role.view", "dms.role.update"]

    def post(self, request: Request, org_slug: str, role_code: str) -> Response:
        payload = MoveRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        move_app_role(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            code=role_code,
            up=payload.validated_data["direction"] == "up",
        )
        rows = app_roles(self.organization, AppCode.DMS, self.membership)
        return Response(PanelRoleSerializer(rows, many=True).data)


class DmsRoleBuilderView(OrgScopedAPIView):
    """
    What DMS's New Role grid draws: DMS's section tree with each page's actions
    (the held modules are not on it), and the roles "Copy permissions from"
    offers -- the built-in DMS roles and this organisation's own.
    """

    required_permissions: ClassVar[list[str]] = ["dms.role.view"]
    required_any_permission: ClassVar[list[str]] = ["dms.role.create", "dms.role.update"]

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            RoleBuilderSerializer(
                role_builder(self.organization, AppCode.DMS, viewer=self.membership)
            ).data
        )
