"""
DMS's OWN AMC TYPES endpoints -- DMS settings -> Masters -> AMC Types (the owner,
2026-12-17: "keep AMC types in DMS too, with its own views, so roles and
permissions fall on that app's views").

SMS has its own copy (`products/sms/api/views.py`, `SmsAmcType*`). Both read and
write the SAME AMC types table through the rules in
`products.sms.site_services` (services / selectors) -- a module never writes
another's tables directly -- but each app's VIEWS check that app's permissions:
these check DMS's `dms.amc_type.*`.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView, home_for
from core.organizations.selectors import (
    resolve_territories_with_ancestors,
)
from products.dms.amc_types.api.serializers import (
    AmcTypeDocumentWriteSerializer,
    AmcTypeRecordSerializer,
    AmcTypeWriteSerializer,
)
from products.sms.site_services import selectors, services
from products.sms.site_services.models import (
    AmcPlanType,
)
from shared.base_models import (
    allowed_territories,
)


def _type_out(request: Request, record, many: bool = False):
    return AmcTypeRecordSerializer(record, many=many, context={"request": request}).data


class _DmsAmcTypeView(TenantAPIView):
    def seen(self) -> frozenset | None:
        return resolve_territories_with_ancestors(self.membership, self.app_code)

    def record(self, pk):
        record = selectors.get_amc_type(type_id=pk, territories=self.seen())
        if not record:
            raise NotFound("AMC type not found.")
        return record

    def new_type_home(self, wanted):
        """
        Where a NEW type is filed: the territory the form chose, if it is a
        place this person may file a type at -- anything else is a 404, as a
        territory they cannot see must be. Nothing chosen: their own place
        (the root for the owner).
        """
        home = home_for(
            AmcPlanType,
            membership=self.membership,
            organization=self.organization,
            requested=str(wanted) if wanted else None,
            app=self.app_code,
        )
        if wanted and home != wanted:
            raise NotFound("Territory not found.")
        return home


class DmsAmcTypeListView(_DmsAmcTypeView):
    """
    Masters -> AMC Types. GET: the types this person sees, active or not.
    POST: a new one, at the territory chosen (`territory_id`) or their own.
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.amc_type.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        rows = selectors.list_amc_types(territories=self.seen())
        return Response(_type_out(request, rows, many=True))

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AmcTypeWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        territory_id = self.new_type_home(data.pop("territory_id", None))
        made = services.create_amc_type(
            territory_id=territory_id, actor_user_id=request.user.id, **data
        )
        record = self.record(made.id)
        return Response(
            _type_out(request, record),
            status=status.HTTP_201_CREATED,
        )


class DmsAmcTypeDetailView(_DmsAmcTypeView):
    """
    One type: GET; PATCH (name, description, covers parts, active, clauses --
    what is sent); DELETE (refused while a plan is on it).
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.amc_type.update"],
        "DELETE": ["dms.amc_type.delete"],
    }

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(_type_out(request, self.record(pk)))

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AmcTypeWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory_id", None)  # a type never moves
        services.update_amc_type(type_id=pk, actor_user_id=request.user.id, **data)
        return Response(_type_out(request, self.record(pk)))

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        services.delete_amc_type(type_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsAmcTypeDocumentListView(_DmsAmcTypeView):
    """
    POST (multipart: `file`, optional `title`): add a document to a type --
    changing the type, so `dms.amc_type.update` beside the page's `view` (C81).
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view", "dms.amc_type.update"]
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AmcTypeDocumentWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.add_amc_type_document(
            type_id=pk, actor_user_id=request.user.id, **payload.validated_data
        )
        record = self.record(pk)
        return Response(
            _type_out(request, record),
            status=status.HTTP_201_CREATED,
        )


class DmsAmcTypeDocumentDetailView(_DmsAmcTypeView):
    """DELETE: take a document (and its file) off a type -- `update`, beside `view`."""

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view", "dms.amc_type.update"]

    def delete(self, request: Request, org_slug: str, pk, document_id) -> Response:
        self.record(pk)
        services.delete_amc_type_document(type_id=pk, document_id=document_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DmsAmcTypeTerritoryChoicesView(TenantAPIView):
    """
    New AMC Type's Territory field (2026-12-08): the open places this person
    may file a type at, in tree order -- `{id, name, kind, depth}`, the root
    named after the organisation. On `dms.amc_type.create`: only who may make
    a type needs it.
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        places = selectors.amc_type_homes(
            organization=self.organization,
            app=self.app_code,
            allowed=allowed_territories.get(),
        )
        return Response(
            [
                {
                    "id": str(place.id),
                    "name": place.display_name,
                    "kind": place.kind,
                    "depth": place.depth,
                }
                for place in places
            ]
        )
