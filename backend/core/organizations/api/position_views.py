"""
The Admin panel's Security & Controls -> Position endpoints (the owner,
2026-12-17; moved from DMS settings): the organisation's ONE position chart.
Permission -> deserialise -> call the service or selector -> serialise;
nothing else.

Under `/orgs/<slug>/admin/positions/`. Control plane only.

`admin.position.*` IS ORGANISATION-ONLY (`permissions/0048`): a role holding it
is never given to somebody placed at a territory, so only people at the
organisation reach these. Picking a position when giving somebody an app is
not here: it is `admin/applications/<app>/positions/` (and DMS settings'
`position-choices/`), open to whoever may give the app.
"""

from __future__ import annotations

from typing import ClassVar

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.organizations.api.base import OrgScopedAPIView
from core.organizations.api.position_serializers import (
    PositionPersonSerializer,
    PositionSerializer,
    PositionWriteSerializer,
)
from core.organizations.models import Position
from core.organizations.selectors import position_chart, position_people
from core.organizations.services import add_position, delete_position, edit_position
from shared.exceptions import not_found


def _position(organization, position_id: str) -> Position:
    """
    A position on THIS organisation's chart, or 404 -- paths are unique across
    every organisation, so an id alone would reach another's chart. A malformed
    id is the same 404.
    """
    try:
        return Position.objects.of(organization).get(id=position_id)
    except (Position.DoesNotExist, ValidationError, ValueError):
        raise not_found("Position") from None


def _position_row(organization, position_id) -> dict:
    """The position as the chart draws it, after a change -- so the two cannot disagree."""
    box = next(p for p in position_chart(organization) if str(p.pk) == str(position_id))
    return PositionSerializer(box).data


class PositionsView(OrgScopedAPIView):
    """
    `GET .../admin/positions/` -- the whole chart, the Owner position first,
    every position with whom it reports to and how many people hold it.

    `POST` -- New Position (`add_position()`): name, description, "Share
    records with peers", Reports to (null = the top). 201 with it.
    """

    required_permissions: ClassVar[list[str]] = ["admin.position.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["admin.position.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(PositionSerializer(position_chart(self.organization), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = PositionWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        position = add_position(organization=self.organization, **payload.validated_data)
        return Response(
            _position_row(self.organization, position.pk), status=status.HTTP_201_CREATED
        )


class PositionDetailView(OrgScopedAPIView):
    """
    `PUT .../admin/positions/<id>/` -- Edit (`edit_position()`): the details
    AND Reports to, in one save; a new Reports to moves it and everything under
    it. Never the top (409). Answers with the position.

    `DELETE` -- refused while positions report to it, people hold it (in any
    app), or a pending invitation gives it (409, named). 204.
    """

    required_permissions: ClassVar[list[str]] = ["admin.position.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PUT": ["admin.position.update"],
        "DELETE": ["admin.position.delete"],
    }

    def put(self, request: Request, org_slug: str, position_id: str) -> Response:
        position = _position(self.organization, position_id)
        payload = PositionWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        edit_position(position=position, **payload.validated_data)
        return Response(_position_row(self.organization, position.pk))

    def delete(self, request: Request, org_slug: str, position_id: str) -> Response:
        delete_position(position=_position(self.organization, position_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PositionPeopleView(OrgScopedAPIView):
    """
    `GET .../admin/positions/<id>/people/` -- the People tab: who holds it, one
    row per app they hold it in.
    """

    required_permissions: ClassVar[list[str]] = ["admin.position.view"]

    def get(self, request: Request, org_slug: str, position_id: str) -> Response:
        position = _position(self.organization, position_id)
        return Response(
            PositionPersonSerializer(position_people(self.organization, position), many=True).data
        )
