"""
The Admin panel's Security & Controls -> Geography endpoints (the owner,
2026-12-22): the organisation's map, to which every territory is assigned.
Permission -> deserialise -> call the service or selector -> serialise;
nothing else.

Under `/orgs/<slug>/admin/geography/`. Control plane only. `admin.geography.*`
IS ORGANISATION-ONLY (`permissions/0052`): only people at the organisation
reach these.
"""

from __future__ import annotations

from typing import ClassVar

from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.organizations.api.base import OrgScopedAPIView
from core.organizations.api.geography_serializers import (
    AssignTerritoriesSerializer,
    LocationSerializer,
    LocationTerritorySerializer,
    LocationWriteSerializer,
)
from core.organizations.models import Location
from core.organizations.selectors import location_territories, location_tree
from core.organizations.services import (
    add_location,
    assign_territories_to_location,
    delete_location,
    edit_location,
)
from shared.exceptions import not_found


def _location(organization, location_id: str) -> Location:
    """
    A location on THIS organisation's map, or 404 -- paths are unique across
    every organisation, so an id alone would reach another's map. A malformed
    id is the same 404.
    """
    try:
        return Location.objects.of(organization).get(id=location_id)
    except (Location.DoesNotExist, ValidationError, ValueError):
        raise not_found("Location") from None


def _location_row(organization, location_id) -> dict:
    """The location as the map draws it, after a change -- so the two cannot disagree."""
    box = next(loc for loc in location_tree(organization) if str(loc.pk) == str(location_id))
    return LocationSerializer(box).data


class LocationsView(OrgScopedAPIView):
    """
    `GET .../admin/geography/` -- the whole map, the top first, each location
    with its parent and how many territories are assigned to it.

    `POST` -- New Location (`add_location()`): name and parent (null = the top).
    201 with it.
    """

    required_permissions: ClassVar[list[str]] = ["admin.geography.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["admin.geography.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(LocationSerializer(location_tree(self.organization), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = LocationWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        location = add_location(
            organization=self.organization,
            name=payload.validated_data["name"],
            parent_id=payload.validated_data.get("parent_id"),
        )
        return Response(
            _location_row(self.organization, location.pk), status=status.HTTP_201_CREATED
        )


class LocationDetailView(OrgScopedAPIView):
    """
    `PUT .../admin/geography/<id>/` -- Edit (`edit_location()`): the name AND
    the parent, in one save; a new parent moves it and everything under it.
    Never the top (409). Answers with the location.

    `DELETE` -- refused while locations sit under it or territories are
    assigned to it (409, named). 204.
    """

    required_permissions: ClassVar[list[str]] = ["admin.geography.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PUT": ["admin.geography.update"],
        "DELETE": ["admin.geography.delete"],
    }

    def put(self, request: Request, org_slug: str, location_id: str) -> Response:
        location = _location(self.organization, location_id)
        payload = LocationWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        changes = {"name": payload.validated_data["name"]}
        if "parent_id" in payload.validated_data:
            changes["parent_id"] = payload.validated_data["parent_id"]
        edit_location(location=location, **changes)
        return Response(_location_row(self.organization, location.pk))

    def delete(self, request: Request, org_slug: str, location_id: str) -> Response:
        delete_location(location=_location(self.organization, location_id))
        return Response(status=status.HTTP_204_NO_CONTENT)


class LocationTerritoriesView(OrgScopedAPIView):
    """
    `GET .../admin/geography/<id>/territories/` -- the territories assigned AT
    this location.

    `POST {territories: [ids]}` -- + Assign territories
    (`assign_territories_to_location()`): each is now here, moving from wherever
    it was (one location per territory). Answers with the list.
    """

    required_permissions: ClassVar[list[str]] = ["admin.geography.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["admin.geography.assign_territories"],
    }

    def get(self, request: Request, org_slug: str, location_id: str) -> Response:
        location = _location(self.organization, location_id)
        return Response(self._rows(location))

    def post(self, request: Request, org_slug: str, location_id: str) -> Response:
        location = _location(self.organization, location_id)
        payload = AssignTerritoriesSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        assign_territories_to_location(
            organization=self.organization,
            location=location,
            territory_ids=payload.validated_data["territories"],
        )
        return Response(self._rows(location))

    def _rows(self, location: Location) -> list:
        territories = location_territories(self.organization, location)
        return LocationTerritorySerializer(territories, many=True).data
