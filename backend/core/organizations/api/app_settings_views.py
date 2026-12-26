"""
AN APP'S OWN SETTINGS -> USERS & ROLES, one set of pages for every app that has
them: DMS (2026-11-23) and SMS (the owner, 2026-12-24). They were DMS's views;
SMS showed -- and changed -- DMS's people and roles through them.

Each is mounted once per app by `app_settings_urls(app)`, which writes in the
app and ITS OWN permissions (`AppSettingsView.for_app()`), so the two apps run
the same rules and cannot drift apart.

Permission -> deserialise -> call the service or selector -> serialise; nothing
else (CLAUDE.md, "Where code goes").
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.core.exceptions import ImproperlyConfigured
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
from shared.exceptions import not_found

from .app_settings_serializers import (
    AppInviteSerializer,
    AppUserEditSerializer,
    AppUserSerializer,
    InvitableRoleSerializer,
)


class AppSettingsView(OrgScopedAPIView):
    """
    One page of an app's settings. A page says what it needs WITHOUT the app's
    word ("user.view"), and `for_app("sms")` makes the class that is mounted:
    `app = "sms"`, `required_permissions = ["sms.user.view"]`, ... -- real
    declarations on a real class, so everything that reads them (the guard in
    `OrgScopedAPIView`, the sweeps over every route) sees each app's own.

    MOUNTED WITHOUT `for_app()` IT ANSWERS 500, never everybody: the inherited
    `required_permissions` is still None.

    `OrgScopedAPIView`, NOT `TenantAPIView`: people, roles and positions are
    control-plane rows, so nothing here touches the organisation's own database.
    """

    app: ClassVar[str]

    # `required_permissions`, `required_any_permission` and `method_permissions`,
    # each code without its app.
    needs: ClassVar[list[str] | None] = None
    needs_any: ClassVar[list[str]] = []
    needs_to: ClassVar[dict[str, list[str]]] = {}

    @classmethod
    def for_app(cls, app: str) -> type[AppSettingsView]:
        if cls.needs is None:
            raise ImproperlyConfigured(f"{cls.__name__} must say what it `needs`.")

        def codes(leaves: list[str]) -> list[str]:
            return [f"{app}.{leaf}" for leaf in leaves]

        return type(
            f"{cls.__name__}For{app.capitalize()}",
            (cls,),
            {
                "__doc__": cls.__doc__,
                "__module__": cls.__module__,
                "app": app,
                "required_permissions": codes(cls.needs),
                "required_any_permission": codes(cls.needs_any),
                "method_permissions": {
                    method: codes(leaves) for method, leaves in cls.needs_to.items()
                },
            },
        )


class AppUsersView(AppSettingsView):
    """
    `GET .../<app>/settings/users/` -- Users & Roles -> Users: everybody who
    holds the app, the owner first and always, with each person's role in it,
    places and status (active, inactive or pending).

    `POST` -- Add User: a person and their role (`invite_to_app()`); they get
    the app because they are invited from it. Answers 201 with the new
    row, as the list draws it.

    Held by the app's Owner and Admin roles, and by whatever roles the
    organisation builds with them. A VIEW THAT READS AND WRITES NAMES ITS WRITE
    (C81).
    """

    needs: ClassVar[list[str] | None] = ["user.view"]
    needs_to: ClassVar[dict[str, list[str]]] = {
        "POST": ["user.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        people = app_users(self.organization, self.app, self.membership)
        return Response(AppUserSerializer(people, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AppInviteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        invitation = invite_to_app(
            actor=self.membership,
            organization=self.organization,
            app=self.app,
            **payload.validated_data,
        )

        # The new row as the list would show it, so create and list cannot
        # disagree about the shape -- as the Admin panel's Add User does.
        row = next(
            p
            for p in app_users(self.organization, self.app, self.membership)
            if p.id == invitation.pk
        )
        return Response(AppUserSerializer(row).data, status=status.HTTP_201_CREATED)


class AppUserInviteLinkView(AppSettingsView):
    """
    `GET .../<app>/settings/users/<id>/invite-link/` -- a pending person's link,
    shown again after Add User (C56), for whoever may add the app's users: the
    app's own door (2026-12-16). The Admin panel's needs `admin.user.create`,
    which only the whole organisation may hold, so a territory admin adding
    people from DMS was refused their own invitee's link. Their reach, as
    everywhere (404 outside); only invitations into this app.
    """

    needs: ClassVar[list[str] | None] = ["user.view", "user.create"]

    def get(self, request: Request, org_slug: str, user_id: str) -> Response:
        invitation = invitation_for_link(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=self.app,
        )
        return Response(
            {"link": invitation_link(invitation), "expires_at": invitation.expires_at}
        )


class AppUserResendInvitationView(AppSettingsView):
    """
    `POST .../<app>/settings/users/<id>/resend-invitation/` -- a new link for a
    pending person, killing the old one (C56), from the app's own door
    (2026-12-16): whoever may add its users, within their reach, invitations
    into this app only. 204.
    """

    needs: ClassVar[list[str] | None] = ["user.view", "user.create"]

    def post(self, request: Request, org_slug: str, user_id: str) -> Response:
        resend_invitation(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=self.app,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AppInviteTerritoriesView(AppSettingsView):
    """
    `GET .../<app>/settings/invite-territories/` -- where Add User may place
    somebody (TC1): territories running the app inside the inviter's reach, and
    whether they must choose one. Whoever may invite may read them.
    """

    needs: ClassVar[list[str] | None] = ["user.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        data = invite_territories(self.organization, self.membership, self.app)
        return Response(
            {
                "required": data.required,
                "territories": [
                    {"id": str(t.id), "name": t.name, "kind": t.kind, "depth": t.depth}
                    for t in data.territories
                ],
            }
        )


class AppInviteRolesView(AppSettingsView):
    """
    `GET .../<app>/settings/invite-roles/` -- the roles Add User may give:
    the app's roles the inviter may see (`invitable_roles()`, R2). With
    `?territory=<id>` only those somebody working there may hold;
    `?territory=none`, somebody placed nowhere. Whoever may invite may read
    them.
    """

    needs: ClassVar[list[str] | None] = ["user.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        asked = request.query_params.get("territory")
        if asked is None:
            roles = invitable_roles(self.organization, self.app, self.membership)
        else:
            roles = invitable_roles(
                self.organization, self.app, self.membership, _territory_param(asked)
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


def _row(view: AppSettingsView, person_id) -> dict:
    """The person as the list draws them, after a change -- so the two cannot disagree."""
    person = next(
        p
        for p in app_users(view.organization, view.app, view.membership)
        if str(p.id) == str(person_id)
    )
    return AppUserSerializer(person).data


class AppUserDetailView(AppSettingsView):
    """
    One person on an app's Users page (the owner, 2026-11-24). ALL ON THEIR
    ACCESS TO THIS APP, not their account or another app (the owner's choice):

    - `PUT` -- Edit: first name, last name, email and their role in the app
      (`update_app_user()`). Answers with their row.
    - `DELETE` -- Delete: take the app away (`remove_from_app()`); they stay in the
      organisation. A pending person left with no app is cancelled. 204.

    The page's view, then each act (C81).
    """

    needs: ClassVar[list[str] | None] = ["user.view"]
    needs_to: ClassVar[dict[str, list[str]]] = {
        "PUT": ["user.update"],
        "DELETE": ["user.delete"],
    }

    def put(self, request: Request, org_slug: str, user_id: str) -> Response:
        payload = AppUserEditSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        data = dict(payload.validated_data)
        can_see = data.pop("can_see", None)
        update_app_user(
            actor=self.membership,
            organization=self.organization,
            app=self.app,
            person_id=user_id,
            can_see=can_see,
            **data,
        )
        return Response(_row(self, user_id))

    def delete(self, request: Request, org_slug: str, user_id: str) -> Response:
        remove_from_app(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=self.app,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AppUserStatusView(AppSettingsView):
    """
    Deactivate or Activate the app for somebody: `POST .../users/<id>/deactivate/` or
    `.../activate/` -- the app tile's Disable / Enable (`set_app_status()`).
    Their role and territory are kept, so Activate gives everything back; their
    account and other apps are untouched. One URL per act, as the Admin panel's.
    """

    needs: ClassVar[list[str] | None] = ["user.view", "user.deactivate"]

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
            app=self.app,
            status=self._STATUSES[action],
            inside_app=True,
        )
        return Response(_row(self, user_id))


class AppUserRolesView(AppSettingsView):
    """
    `GET .../users/<id>/roles/` -- the roles Edit may give THIS person: the app's
    roles at the level they are placed (`roles_for_app_person()`), so the
    picker offers exactly what the save accepts.
    """

    needs: ClassVar[list[str] | None] = ["user.view", "user.update"]

    def get(self, request: Request, org_slug: str, user_id: str) -> Response:
        roles = roles_for_app_person(self.organization, self.app, user_id, self.membership)
        return Response(InvitableRoleSerializer(roles, many=True).data)


class AppPositionChoicesView(AppSettingsView):
    """
    `GET .../<app>/settings/position-choices/` -- the positions the Users
    page's Add User and Edit may give (step 5, 2026-11-27): the organisation's
    one chart (2026-12-17) without the Owner position. Whoever may add or edit
    the app's users may read them; the chart itself is the Admin panel's.
    """

    needs: ClassVar[list[str] | None] = []
    needs_any: ClassVar[list[str]] = ["user.create", "user.update"]

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            PositionChoiceSerializer(
                position_choices(self.organization, self.app), many=True
            ).data
        )


# ---------------------------------------------------------------------------
# USERS & ROLES -> ROLES (2026-11-28, "like the Admin panel"): the app's roles
# -- its Owner, the built-in ones, the organisation's own -- and the role
# builder, on the app's own section tree. The same services as the Admin
# panel's Roles tab, with this app's code.
# ---------------------------------------------------------------------------


def _role_row(view: AppSettingsView, code: str):
    rows = app_roles(view.organization, view.app, view.membership)
    return next(row for row in rows if row.code == code)


class AppRolesView(AppSettingsView):
    """
    The Roles list -- the roles the viewer may see (R2); POST is New Role:
    `{"name", "description", "permissions", "territory"?, "shared"?}` (the
    territory is the owner's to choose; anybody else's role goes to their own).
    """

    needs: ClassVar[list[str] | None] = ["role.view"]
    # A VIEW THAT READS AND WRITES NAMES EVERY WRITE (C81).
    needs_to: ClassVar[dict[str, list[str]]] = {"POST": ["role.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            PanelRoleSerializer(
                app_roles(self.organization, self.app, self.membership), many=True
            ).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = NewTerritoryRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = create_app_role(
            actor=self.membership,
            organization=self.organization,
            app=self.app,
            **payload.validated_data,
        )
        return Response(
            PanelRoleSerializer(_role_row(self, role.code)).data,
            status=status.HTTP_201_CREATED,
        )


class AppRoleDetailView(AppSettingsView):
    """
    One of this organisation's own roles for the app: PUT is Edit Role, DELETE is
    Delete Role (refused while anybody holds it). WRITE-ONLY, so the list's
    view sits beside each act (C81). A built-in role or the Owner: 409.
    """

    needs: ClassVar[list[str] | None] = ["role.view"]
    needs_to: ClassVar[dict[str, list[str]]] = {
        "PUT": ["role.update"],
        "DELETE": ["role.delete"],
    }

    def put(self, request: Request, org_slug: str, role_code: str) -> Response:
        payload = EditTerritoryRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = update_app_role(
            actor=self.membership,
            organization=self.organization,
            app=self.app,
            code=role_code,
            **payload.validated_data,
        )
        return Response(
            PanelRoleSerializer(_role_row(self, role.code)).data
        )

    def delete(self, request: Request, org_slug: str, role_code: str) -> Response:
        delete_app_role(
            organization=self.organization,
            app=self.app,
            code=role_code,
            actor=self.membership,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AppRoleMoveView(AppSettingsView):
    """
    Move up / Move down in the order (the owner, 2026-12-23): `POST
    {"direction": "up" | "down"}`. Changing a role is `role.update`, with
    the list's view beside it (C81). Answers with the whole list, renumbered.
    """

    needs: ClassVar[list[str] | None] = ["role.view", "role.update"]

    def post(self, request: Request, org_slug: str, role_code: str) -> Response:
        payload = MoveRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        move_app_role(
            actor=self.membership,
            organization=self.organization,
            app=self.app,
            code=role_code,
            up=payload.validated_data["direction"] == "up",
        )
        rows = app_roles(self.organization, self.app, self.membership)
        return Response(PanelRoleSerializer(rows, many=True).data)


class AppRoleBuilderView(AppSettingsView):
    """
    What New Role's grid draws: the app's section tree with each page's actions
    (DMS's held modules are not on it), and the roles "Copy permissions from"
    offers -- the app's built-in roles and this organisation's own.
    """

    needs: ClassVar[list[str] | None] = ["role.view"]
    needs_any: ClassVar[list[str]] = ["role.create", "role.update"]

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            RoleBuilderSerializer(
                role_builder(self.organization, self.app, viewer=self.membership)
            ).data
        )
