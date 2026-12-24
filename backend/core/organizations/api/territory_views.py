"""
The Admin panel's Security & Controls -> Territory Management endpoints (T2b,
the owner 2026-12-14; moved from DMS settings). Permission -> deserialise ->
call the service or selector -> serialise; nothing else.

Under `/orgs/<slug>/admin/territories/`. Control plane, except Delete's record
transfer, which runs on the organisation's own database (the URL binds it).
"""

from __future__ import annotations

from typing import ClassVar

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.organizations.api.base import OrgScopedAPIView
from core.organizations.api.territory_serializers import (
    AppChoiceSerializer,
    AssignPeopleSerializer,
    CanSeeSerializer,
    DeleteTerritorySerializer,
    RootCodeSerializer,
    TerritoryEditSerializer,
    TerritoryNewSerializer,
    TerritoryPersonSerializer,
    TerritorySerializer,
)
from core.organizations.models import Territory
from core.organizations.selectors import (
    territory_candidates,
    territory_people,
    territory_tree,
)
from core.organizations.services import (
    add_territory,
    apps_in_use_at,
    assert_changes_territory,
    assert_sees_territory,
    assign_to_territory,
    check_territory_deletion,
    close_territory,
    delete_territory,
    edit_territory,
    people_placed_at,
    remove_from_territory,
    reopen_territory,
    set_can_see,
    set_root_code,
    switch_off_app,
    switch_on_app,
    territories_under,
)
from core.organizations.territory_records import (
    count_territory_records,
    count_territory_settings,
    transfer_territory_records,
)
from core.permissions.models import App, AppCode
from shared.exceptions import not_found

# ---------------------------------------------------------------------------
# Security & Controls -> Territory Management (the owner, 2026-11-24).
#
# The organisation's one territory tree: see it, add to it, edit a box (and
# move it), close and reopen it, delete it, switch apps on and off at it, and
# place people at it. `admin.territory.*`, held by the built-in Organisation
# admin role (`permissions/0045`-`0046`); the owner by rule.
# ---------------------------------------------------------------------------


def _territory(organization, territory_id: str, actor=None, *, change: bool = False) -> Territory:
    """
    A box of THIS organisation's tree, or 404. Paths are unique across every
    organisation, so an id alone would reach another customer's tree. A
    malformed id is the same 404, so a 400 cannot confirm the shape of what is
    being looked up.

    `actor` (TB1): a territory admin sees only their own box and what is ticked
    for them (404 otherwise), and with `change` may not touch their own (403).
    """
    try:
        territory = Territory.objects.get(id=territory_id, organization=organization)
    except (Territory.DoesNotExist, ValidationError, ValueError):
        raise not_found("Territory") from None
    if change:
        assert_changes_territory(actor, territory)
    else:
        assert_sees_territory(actor, territory)
    return territory


def _territory_row(organization, territory_id) -> dict:
    """The box as the tree draws it, after a change -- so the two cannot disagree."""
    box = next(t for t in territory_tree(organization) if str(t.pk) == str(territory_id))
    return TerritorySerializer(box).data


class TerritoriesView(OrgScopedAPIView):
    """
    `GET .../admin/territories/` -- the organisation's whole tree, in tree order,
    every box with its details and the people placed at it.

    `POST` -- New Territory: a dealer, branch or warehouse under a
    parent its kind may sit in (`add_territory()`). 201 with the new box.

    Control plane only (`OrgScopedAPIView`): territories are not tenant rows.
    The page's view, and the write named (C81).
    """

    required_permissions: ClassVar[list[str]] = ["admin.territory.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["admin.territory.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        tree = territory_tree(self.organization, self.membership)
        return Response(TerritorySerializer(tree, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = TerritoryNewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        territory = add_territory(
            organization=self.organization, actor=self.membership, **payload.validated_data
        )
        return Response(
            _territory_row(self.organization, territory.pk), status=status.HTTP_201_CREATED
        )


class TerritoryDetailView(OrgScopedAPIView):
    """
    `PUT .../territories/<id>/` -- Edit: name, code, GSTIN, PAN, contact,
    address AND its parent territory (`edit_territory()`; a new parent moves it
    and everything under it -- no separate Move, the owner 2026-11-24). Not the
    kind or the status, and never the root (409: it is the organisation).
    Answers with the box.
    """

    required_permissions: ClassVar[list[str]] = ["admin.territory.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PUT": ["admin.territory.update"],
        "DELETE": ["admin.territory.delete"],
    }

    def delete(self, request: Request, org_slug: str, territory_id: str) -> Response:
        """
        Delete territory (2026-11-24) `{transfer_to}`: its DMS records are
        transferred, its people move to the same territory, then it goes.
        Checked FIRST, so a refused delete transfers nothing. 204.
        """
        territory = _territory(self.organization, territory_id, self.membership, change=True)
        payload = DeleteTerritorySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        target = check_territory_deletion(
            territory=territory,
            transfer_to_id=payload.validated_data["transfer_to"],
            actor=self.membership,
        )

        transfer_territory_records(
            from_id=territory.pk, to_id=target.pk, to_is_root=bool(target.is_root)
        )
        delete_territory(actor=self.membership, territory=territory, transfer_to_id=target.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def put(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id, self.membership, change=True)

        # The organisation's own box takes its code and nothing else (2026-11-26).
        if territory.is_root:
            root = RootCodeSerializer(data=request.data)
            root.is_valid(raise_exception=True)
            set_root_code(territory=territory, code=root.validated_data["code"])
            return Response(_territory_row(self.organization, territory.pk))

        payload = TerritoryEditSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        data = dict(payload.validated_data)
        if "parent_id" in data:
            # A territory admin moves a box only under one they see (TB1).
            parent_id = data.pop("parent_id")
            if parent_id is not None:
                _territory(self.organization, parent_id, self.membership)
            edit_territory(territory=territory, parent_id=parent_id, **data)
        else:
            edit_territory(territory=territory, **data)
        return Response(_territory_row(self.organization, territory.pk))


class TerritoryDeletePreviewView(OrgScopedAPIView):
    """
    `GET .../territories/<id>/delete-preview/` -- what Delete would move: its
    DMS records, its people, and the territories under it (which refuse it);
    and `apps`, the apps those people and records are in -- the target must run
    every one (T3), so the dialog greys the territories that do not.
    """

    required_permissions: ClassVar[list[str]] = ["admin.territory.view", "admin.territory.delete"]

    def get(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id, self.membership, change=True)
        return Response(
            {
                "records": count_territory_records(territory.pk)
                + count_territory_settings(territory.pk),
                "people": people_placed_at(territory),
                "children": territories_under(territory),
                "apps": sorted(apps_in_use_at(territory)),
            }
        )


class TerritoryStatusView(OrgScopedAPIView):
    """
    `POST .../territories/<id>/close/` or `.../reopen/` -- any kind but the
    root (`close_territory()` / `reopen_territory()`). One URL per act, as the
    Dealers screen's; anything else is a URL that does not exist.
    """

    required_permissions: ClassVar[list[str]] = [
        "admin.territory.view",
        "admin.territory.set_status",
    ]

    _ACTIONS: ClassVar[dict[str, object]] = {
        "close": close_territory,
        "reopen": reopen_territory,
    }

    def post(self, request: Request, org_slug: str, territory_id: str, action: str) -> Response:
        if action not in self._ACTIONS:
            raise not_found("Territory")

        territory = _territory(self.organization, territory_id, self.membership, change=True)
        self._ACTIONS[action](territory=territory)
        return Response(_territory_row(self.organization, territory.pk))


# ---------------------------------------------------------------------------
# APPS PER TERRITORY (T3, the owner 2026-12-12): Switch on / Switch off. Part
# of a territory's setup, so `admin.territory.update`. Each answers with the
# box, as the tree draws it.
# ---------------------------------------------------------------------------


class TerritoryAppsView(OrgScopedAPIView):
    """
    `POST .../territories/<id>/apps/` `{app}` -- Switch on: `app` runs here
    from now on, one of its parent's apps (`switch_on_app()`).
    """

    required_permissions: ClassVar[list[str]] = ["admin.territory.view", "admin.territory.update"]

    def post(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id, self.membership, change=True)
        payload = AppChoiceSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        switch_on_app(
            territory=territory,
            app=payload.validated_data["app"],
            actor_id=self.membership.user_id,
        )
        return Response(_territory_row(self.organization, territory.pk))


class TerritoryAppView(OrgScopedAPIView):
    """
    `DELETE .../territories/<id>/apps/<app>/` -- Switch off: refused, with the
    names and counts, while a territory below still runs it or people or
    records are here in it (`switch_off_app()`). Answers with the box.
    """

    required_permissions: ClassVar[list[str]] = ["admin.territory.view", "admin.territory.update"]

    def delete(self, request: Request, org_slug: str, territory_id: str, app: str) -> Response:
        territory = _territory(self.organization, territory_id, self.membership, change=True)
        switch_off_app(territory=territory, app=app)
        return Response(_territory_row(self.organization, territory.pk))


# ---------------------------------------------------------------------------
# A territory's People tab -- PER APP since T3: who works here in one app,
# Assign users and Remove (no Move since 2026-12-15: one territory per person;
# to go elsewhere they are removed, then assigned again). Placing people is the Admin
# panel's own act, `admin.territory.assign_people` (Organisation admin holds
# it), in any app that runs here; the Admin panel's people are placed at the
# organisation only, by Assign Admin.
# ---------------------------------------------------------------------------

_PEOPLE_WRITE = ["admin.territory.view", "admin.territory.assign_people"]


def _app_of(request: Request) -> str:
    """The `?app=` the People tab asks about -- an app that exists, or 404."""
    app = request.query_params.get("app", "")
    if not App.objects.filter(code=app).exists():
        raise not_found("App")
    return app


class TerritoryPeopleView(OrgScopedAPIView):
    """
    `GET .../territories/<id>/people/?app=` -- the people placed AT this
    territory in that app. `POST` `{users: [ids], apps: [{app, role, position,
    can_see}]}` -- Assign users, THE ONE DOOR THROUGH WHICH APPS ARE GIVEN (the
    owner, 2026-12-22): each is seated here and given those apps
    (`assign_to_territory()`), all or nothing. Answers with the people here in
    the tab's app (`?app=`).

    BOTH ACTS' PERMISSIONS (the owner, 2026-12-22 (a)): it places somebody
    (`admin.territory.assign_people`) and gives them apps
    (`admin.user.assign_app`).
    """

    required_permissions: ClassVar[list[str]] = ["admin.territory.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["admin.territory.assign_people", "admin.user.assign_app"],
    }

    def get(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id, self.membership)
        people = territory_people(
            self.organization, territory, _app_of(request), self.membership
        )
        return Response(TerritoryPersonSerializer(people, many=True).data)

    def post(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id, self.membership)
        payload = AssignPeopleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        apps = payload.validated_data["apps"]
        # The list answered is the tab's app (`?app=`), else the first given.
        app = (
            _app_of(request)
            if "app" in request.query_params
            else (apps[0]["app"] if apps else AppCode.DMS)
        )
        assign_to_territory(
            actor=self.membership,
            organization=self.organization,
            territory=territory,
            person_ids=payload.validated_data["users"],
            apps=apps,
        )
        people = territory_people(self.organization, territory, app, self.membership)
        return Response(TerritoryPersonSerializer(people, many=True).data)


class TerritoryCandidatesView(OrgScopedAPIView):
    """
    `GET .../territories/<id>/people/candidates/` -- who Assign users may seat
    here and give apps to (2026-12-22; no longer per app -- a `?app=` is
    ignored).
    """

    required_permissions: ClassVar[list[str]] = _PEOPLE_WRITE

    def get(self, request: Request, org_slug: str, territory_id: str) -> Response:
        territory = _territory(self.organization, territory_id, self.membership)
        people = territory_candidates(self.organization, territory, self.membership)
        return Response(TerritoryPersonSerializer(people, many=True).data)


class TerritoryPersonView(OrgScopedAPIView):
    """
    `DELETE .../territories/<id>/people/<person>/?app=` -- Remove: they work
    nowhere in that app afterwards, and everything ticked for them goes. 204.
    """

    required_permissions: ClassVar[list[str]] = _PEOPLE_WRITE

    def delete(
        self, request: Request, org_slug: str, territory_id: str, person_id: str
    ) -> Response:
        territory = _territory(self.organization, territory_id, self.membership)
        remove_from_territory(
            actor=self.membership,
            organization=self.organization,
            territory=territory,
            person_id=person_id,
            app=_app_of(request),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PersonCanSeeView(OrgScopedAPIView):
    """
    `PUT .../admin/users/<person>/apps/<app>/can-see/` `{territories: [ids]}`
    -- "Can see records of" (T4): EXACTLY these territories beside their places,
    in that app (`set_can_see()`). Each must run the app; their own places are
    seen by rule. Answers with the ticks now stored: `{can_see: [{id, name}]}`.

    Placing people and choosing what they see are one Admin panel act,
    `admin.territory.assign_people`; with the tree's view beside it (C81).
    """

    required_permissions: ClassVar[list[str]] = _PEOPLE_WRITE

    def put(self, request: Request, org_slug: str, user_id: str, app: str) -> Response:
        payload = CanSeeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        person = set_can_see(
            actor=self.membership,
            organization=self.organization,
            person_id=user_id,
            app=app,
            territory_ids=payload.validated_data["territories"],
        )
        grant = person.grants.get(app_id=app)
        ticks = sorted(
            (
                {"id": str(view.territory_id), "name": view.territory.display_name}
                for view in grant.view_territories.select_related("territory__organization")
            ),
            key=lambda row: row["name"],
        )
        return Response({"can_see": ticks})
