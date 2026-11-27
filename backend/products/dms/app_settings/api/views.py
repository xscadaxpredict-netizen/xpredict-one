"""
DMS settings endpoints. Permission -> deserialise -> call the service or
selector -> serialise; nothing else (CLAUDE.md, "Where code goes").
"""

from __future__ import annotations

from typing import ClassVar

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.organizations.api.base import OrgScopedAPIView
from core.organizations.api.serializers import (
    NewPanelRoleSerializer,
    PanelRoleSerializer,
    PositionChoiceSerializer,
    RoleBuilderSerializer,
)
from core.organizations.models import GrantStatus, Position, Territory
from core.organizations.selectors import (
    app_roles,
    app_users,
    invitable_roles,
    position_chart,
    position_choices,
    position_people,
    role_builder,
    roles_for_app_person,
    territory_people,
    territory_tree,
)
from core.organizations.services import (
    add_position,
    add_territory,
    assign_to_territory,
    check_territory_deletion,
    close_territory,
    create_app_role,
    delete_app_role,
    delete_position,
    delete_territory,
    edit_position,
    edit_territory,
    invite_to_app,
    move_to_territory,
    people_placed_at,
    remove_from_app,
    remove_from_territory,
    reopen_territory,
    set_app_status,
    set_root_code,
    territories_under,
    update_app_role,
    update_app_user,
)
from core.permissions.models import AppCode
from shared.exceptions import not_found

from ..services import count_territory_records, transfer_territory_records
from .serializers import (
    AppUserSerializer,
    AssignPeopleSerializer,
    DeleteTerritorySerializer,
    DmsEditSerializer,
    DmsInviteSerializer,
    DmsPositionSerializer,
    DmsPositionWriteSerializer,
    DmsRootCodeSerializer,
    DmsTerritoryEditSerializer,
    DmsTerritoryNewSerializer,
    DmsTerritorySerializer,
    InvitableRoleSerializer,
    MovePersonSerializer,
    PositionPersonSerializer,
    TerritoryPersonSerializer,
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
        people = app_users(self.organization, AppCode.DMS)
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
        row = next(p for p in app_users(self.organization, AppCode.DMS) if p.id == invitation.pk)
        return Response(AppUserSerializer(row).data, status=status.HTTP_201_CREATED)


class DmsInviteRolesView(OrgScopedAPIView):
    """
    `GET .../dms/settings/invite-roles/` -- the roles Add User may give:
    DMS's organisation-level roles, built-in or this organisation's own
    (`invitable_roles()`). Whoever may invite may read them.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        roles = invitable_roles(self.organization, AppCode.DMS)
        return Response(InvitableRoleSerializer(roles, many=True).data)


def _row(organization, person_id) -> dict:
    """The person as the list draws them, after a change -- so the two cannot disagree."""
    person = next(p for p in app_users(organization, AppCode.DMS) if str(p.id) == str(person_id))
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
        territory_ids = data.pop("territories", None)
        update_app_user(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            person_id=user_id,
            territory_ids=territory_ids,
            **data,
        )
        return Response(_row(self.organization, user_id))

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
        )
        return Response(_row(self.organization, user_id))


class DmsUserRolesView(OrgScopedAPIView):
    """
    `GET .../users/<id>/roles/` -- the roles Edit may give THIS person: DMS's
    roles at the level they are placed (`roles_for_app_person()`), so the
    picker offers exactly what the save accepts.
    """

    required_permissions: ClassVar[list[str]] = ["dms.user.view", "dms.user.update"]

    def get(self, request: Request, org_slug: str, user_id: str) -> Response:
        roles = roles_for_app_person(self.organization, AppCode.DMS, user_id)
        return Response(InvitableRoleSerializer(roles, many=True).data)


# ---------------------------------------------------------------------------
# Security & Controls -> Territory Management (the owner, 2026-11-24).
#
# DMS's territory tree: see it, add to it, edit a box's details, close and
# reopen a box. `dms.territory.*`, HELD BY NO ROLE (`permissions/0024`): the
# owner alone, like the rest of DMS settings, until the app-admin role is
# designed (Q63). Moving a box comes in a later step.
# ---------------------------------------------------------------------------


def _territory(organization, territory_id: str) -> Territory:
    """
    A box of THIS organisation's DMS tree, or 404. Paths are unique across
    every organisation, so an id alone would reach another customer's tree;
    another app's root is "no such territory" here too. A malformed id is the
    same 404, so a 400 cannot confirm the shape of what is being looked up.
    """
    try:
        return Territory.objects.get(
            id=territory_id, organization=organization, app_id=AppCode.DMS
        )
    except (Territory.DoesNotExist, ValidationError, ValueError):
        raise not_found("Territory") from None


def _territory_row(organization, territory_id) -> dict:
    """The box as the tree draws it, after a change -- so the two cannot disagree."""
    box = next(t for t in territory_tree(organization) if str(t.pk) == str(territory_id))
    return DmsTerritorySerializer(box).data


class DmsTerritoriesView(OrgScopedAPIView):
    """
    `GET .../dms/settings/territories/` -- DMS's whole tree, in tree order,
    every box with its details and the people placed at it.

    `POST` -- New Territory: a region, dealer, branch or warehouse under a
    parent its kind may sit in (`add_territory()`). 201 with the new box.

    Control plane only (`OrgScopedAPIView`): territories are not tenant rows.
    The page's view, and the write named (C81).
    """

    required_permissions: ClassVar[list[str]] = ["dms.territory.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.territory.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(DmsTerritorySerializer(territory_tree(self.organization), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = DmsTerritoryNewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        territory = add_territory(organization=self.organization, **payload.validated_data)
        return Response(
            _territory_row(self.organization, territory.pk), status=status.HTTP_201_CREATED
        )


class DmsTerritoryDetailView(OrgScopedAPIView):
    """
    `PUT .../territories/<id>/` -- Edit: name, code, GSTIN, PAN, contact,
    address AND its parent territory (`edit_territory()`; a new parent moves it
    and everything under it -- no separate Move, the owner 2026-11-24). Not the
    kind or the status, and never the root (409: it is the organisation).
    Answers with the box.
    """

    required_permissions: ClassVar[list[str]] = ["dms.territory.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PUT": ["dms.territory.update"],
        "DELETE": ["dms.territory.delete"],
    }

    def delete(self, request: Request, org_slug: str, territory_id: str) -> Response:
        """
        Delete territory (2026-11-24) `{transfer_to}`: its DMS records are
        transferred, its people move to the same territory, then it goes.
        Checked FIRST, so a refused delete transfers nothing. 204.
        """
        territory = _territory(self.organization, territory_id)
        payload = DeleteTerritorySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        target = check_territory_deletion(
            territory=territory, transfer_to_id=payload.validated_data["transfer_to"]
        )

        transfer_territory_records(from_id=territory.pk, to_id=target.pk)
        delete_territory(actor=self.membership, territory=territory, transfer_to_id=target.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def put(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id)

        # The organisation's own box takes its code and nothing else (2026-11-26).
        if territory.is_root:
            root = DmsRootCodeSerializer(data=request.data)
            root.is_valid(raise_exception=True)
            set_root_code(territory=territory, code=root.validated_data["code"])
            return Response(_territory_row(self.organization, territory.pk))

        payload = DmsTerritoryEditSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        data = dict(payload.validated_data)
        if "parent_id" in data:
            edit_territory(territory=territory, parent_id=data.pop("parent_id"), **data)
        else:
            edit_territory(territory=territory, **data)
        return Response(_territory_row(self.organization, territory.pk))


class DmsTerritoryDeletePreviewView(OrgScopedAPIView):
    """
    `GET .../territories/<id>/delete-preview/` -- what Delete would move: its
    DMS records, its people, and the territories under it (which refuse it).
    """

    required_permissions: ClassVar[list[str]] = ["dms.territory.view", "dms.territory.delete"]

    def get(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id)
        return Response(
            {
                "records": count_territory_records(territory.pk),
                "people": people_placed_at(territory),
                "children": territories_under(territory),
            }
        )


class DmsTerritoryStatusView(OrgScopedAPIView):
    """
    `POST .../territories/<id>/close/` or `.../reopen/` -- any kind but the
    root (`close_territory()` / `reopen_territory()`). One URL per act, as the
    Dealers screen's; anything else is a URL that does not exist.
    """

    required_permissions: ClassVar[list[str]] = ["dms.territory.view", "dms.territory.set_status"]

    _ACTIONS: ClassVar[dict[str, object]] = {
        "close": close_territory,
        "reopen": reopen_territory,
    }

    def post(self, request: Request, org_slug: str, territory_id: str, action: str) -> Response:
        if action not in self._ACTIONS:
            raise not_found("Territory")

        territory = _territory(self.organization, territory_id)
        self._ACTIONS[action](territory=territory)
        return Response(_territory_row(self.organization, territory.pk))


# ---------------------------------------------------------------------------
# A territory's People tab (the owner, 2026-11-24): who works here, Assign
# users (adds this place), Remove, Move. Placing somebody changes THEIR DMS,
# so it is `dms.user.update` -- the same act as DMS Users -> Edit's Territory
# field. Seeing the tab needs the tree's view and the users' view.
# ---------------------------------------------------------------------------

_PEOPLE_VIEW = ["dms.territory.view", "dms.user.view"]


class DmsTerritoryPeopleView(OrgScopedAPIView):
    """
    `GET .../territories/<id>/people/` -- the people placed AT this territory.
    `POST` `{users: [ids]}` -- Assign users: ADD this territory to where each
    works (`assign_to_territory()`), all or nothing. Answers with the list.
    """

    required_permissions: ClassVar[list[str]] = _PEOPLE_VIEW
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.user.update"],
    }

    def get(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id)
        people = territory_people(self.organization, territory)
        return Response(TerritoryPersonSerializer(people, many=True).data)

    def post(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id)
        payload = AssignPeopleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        assign_to_territory(
            actor=self.membership,
            organization=self.organization,
            territory=territory,
            person_ids=payload.validated_data["users"],
        )
        people = territory_people(self.organization, territory)
        return Response(TerritoryPersonSerializer(people, many=True).data)


class DmsTerritoryPersonView(OrgScopedAPIView):
    """
    `DELETE .../territories/<id>/people/<person>/` -- Remove: this territory
    comes off where they work; their last place may go. 204.
    """

    required_permissions: ClassVar[list[str]] = [*_PEOPLE_VIEW, "dms.user.update"]

    def delete(
        self, request: Request, org_slug: str, territory_id: str, person_id: str
    ) -> Response:
        territory = _territory(self.organization, territory_id)
        remove_from_territory(
            actor=self.membership,
            organization=self.organization,
            territory=territory,
            person_id=person_id,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsTerritoryPersonMoveView(OrgScopedAPIView):
    """
    `POST .../territories/<id>/people/<person>/move/` `{to: id}` -- Move: this
    place swapped for another, their role and other places untouched. 204.
    """

    required_permissions: ClassVar[list[str]] = [*_PEOPLE_VIEW, "dms.user.update"]

    def post(
        self, request: Request, org_slug: str, territory_id: str, person_id: str
    ) -> Response:
        territory = _territory(self.organization, territory_id)
        payload = MovePersonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        move_to_territory(
            actor=self.membership,
            organization=self.organization,
            territory=territory,
            person_id=person_id,
            to_territory_id=payload.validated_data["to"],
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Position and Sharing -> Position (2026-11-27, position chart step 3): DMS's
# reporting chart. Control plane only, like Territory Management.
# `dms.position.*` is held by no role (`permissions/0027`): the owner alone.
# ---------------------------------------------------------------------------


def _position(organization, position_id: str) -> Position:
    """
    A position on THIS organisation's DMS chart, or 404 -- paths are unique
    across every organisation, so an id alone would reach another's chart. A
    malformed id is the same 404.
    """
    try:
        return Position.objects.get(id=position_id, organization=organization, app_id=AppCode.DMS)
    except (Position.DoesNotExist, ValidationError, ValueError):
        raise not_found("Position") from None


def _position_row(organization, position_id) -> dict:
    """The position as the chart draws it, after a change -- so the two cannot disagree."""
    box = next(p for p in position_chart(organization) if str(p.pk) == str(position_id))
    return DmsPositionSerializer(box).data


class DmsPositionsView(OrgScopedAPIView):
    """
    `GET .../dms/settings/positions/` -- DMS's whole chart, the organisation
    first, every position with whom it reports to and how many hold it.

    `POST` -- New Position (`add_position()`): name, description, "Share
    records with peers", Reports to (null = the organisation). 201 with it.
    """

    required_permissions: ClassVar[list[str]] = ["dms.position.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.position.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(DmsPositionSerializer(position_chart(self.organization), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = DmsPositionWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        position = add_position(organization=self.organization, **payload.validated_data)
        return Response(
            _position_row(self.organization, position.pk), status=status.HTTP_201_CREATED
        )


class DmsPositionDetailView(OrgScopedAPIView):
    """
    `PUT .../positions/<id>/` -- Edit (`edit_position()`): the details AND
    Reports to, in one save; a new Reports to moves it and everything under it.
    Never the top (409). Answers with the position.

    `DELETE` -- refused while positions report to it, people hold it, or a
    pending invitation gives it (409, named). 204.
    """

    required_permissions: ClassVar[list[str]] = ["dms.position.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PUT": ["dms.position.update"],
        "DELETE": ["dms.position.delete"],
    }

    def put(self, request: Request, org_slug: str, position_id: str) -> Response:
        position = _position(self.organization, position_id)
        payload = DmsPositionWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        edit_position(position=position, **payload.validated_data)
        return Response(_position_row(self.organization, position.pk))

    def delete(self, request: Request, org_slug: str, position_id: str) -> Response:
        delete_position(position=_position(self.organization, position_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsPositionPeopleView(OrgScopedAPIView):
    """`GET .../positions/<id>/people/` -- the position's People tab: who holds it."""

    required_permissions: ClassVar[list[str]] = ["dms.position.view"]

    def get(self, request: Request, org_slug: str, position_id: str) -> Response:
        position = _position(self.organization, position_id)
        return Response(
            PositionPersonSerializer(position_people(self.organization, position), many=True).data
        )


class DmsPositionChoicesView(OrgScopedAPIView):
    """
    `GET .../dms/settings/position-choices/` -- the positions DMS settings ->
    Users' Add User and Edit may give (step 5, 2026-11-27): DMS's chart without
    the Owner position. Whoever may add or edit DMS's users may read them.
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


def _role_row(organization, code: str):
    return next(row for row in app_roles(organization, AppCode.DMS) if row.code == code)


class DmsRolesView(OrgScopedAPIView):
    """The Roles list; POST is New Role: `{"name", "description", "permissions"}`."""

    required_permissions: ClassVar[list[str]] = ["dms.role.view"]
    # A VIEW THAT READS AND WRITES NAMES EVERY WRITE (C81).
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.role.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            PanelRoleSerializer(app_roles(self.organization, AppCode.DMS), many=True).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = NewPanelRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = create_app_role(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            **payload.validated_data,
        )
        return Response(
            PanelRoleSerializer(_role_row(self.organization, role.code)).data,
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
        payload = NewPanelRoleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        role = update_app_role(
            actor=self.membership,
            organization=self.organization,
            app=AppCode.DMS,
            code=role_code,
            **payload.validated_data,
        )
        return Response(PanelRoleSerializer(_role_row(self.organization, role.code)).data)

    def delete(self, request: Request, org_slug: str, role_code: str) -> Response:
        delete_app_role(organization=self.organization, app=AppCode.DMS, code=role_code)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsRoleBuilderView(OrgScopedAPIView):
    """
    What DMS's New Role grid draws: DMS's section tree with each page's actions
    (the held modules are not on it), and the roles "Copy permissions from"
    offers -- the built-in DMS roles and this organisation's own.
    """

    required_permissions: ClassVar[list[str]] = ["dms.role.view"]
    required_any_permission: ClassVar[list[str]] = ["dms.role.create", "dms.role.update"]

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(RoleBuilderSerializer(role_builder(self.organization, AppCode.DMS)).data)
