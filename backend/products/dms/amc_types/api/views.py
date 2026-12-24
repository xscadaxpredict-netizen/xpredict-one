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

from core.api import TenantAPIView
from products.dms.amc_types.api.serializers import (
    AmcTypeDocumentWriteSerializer,
    AmcTypeRecordSerializer,
    AmcTypeWriteSerializer,
)
from products.shared.item_places import filing_place, item_root
from products.shared.selectors import amc_types as amc_type_selectors
from products.shared.services import amc_types as amc_type_services
from products.shared.services.amc_types import amc_type_use


def _type_out(request: Request, record, many: bool = False):
    context = {"request": request, "amc_type_use": amc_type_use()}
    return AmcTypeRecordSerializer(record, many=many, context=context).data


class _DmsAmcTypeView(TenantAPIView):
    """
    FILED AT A TERRITORY, THE ORGANISATION'S SHARED OR NOT (R4, 2026-12-19): a
    person sees the types of the place they work at and the shared ones, and
    changes only the former; the owner sees and changes all.
    """

    def record(self, pk):
        record = amc_type_selectors.get_amc_type(type_id=pk)
        if not record:
            raise NotFound("AMC type not found.")
        return record


class DmsAmcTypeListView(_DmsAmcTypeView):
    """
    Masters -> AMC Types. GET: the types this person sees, active or not.
    POST: a new one, at the territory chosen (`territory_id`) or their own.
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.amc_type.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        rows = amc_type_selectors.list_amc_types(fits=amc_type_selectors.visible_amc_types_q())
        return Response(_type_out(request, rows, many=True))

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AmcTypeWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        # As a new item (`filing_place()`): the owner chooses, anybody else's goes
        # where they work; a type of the organisation's is filed at the root.
        territory_id = (
            filing_place(self, request, data.pop("territory_id", None), what="an AMC type")
            or item_root()
        )
        made = amc_type_services.create_amc_type(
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
    what is sent); DELETE (refused while a plan, quotation or sales order is on it).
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
        amc_type_services.update_amc_type(type_id=pk, actor_user_id=request.user.id, **data)
        return Response(_type_out(request, self.record(pk)))

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        amc_type_services.delete_amc_type(type_id=pk)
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
        amc_type_services.add_amc_type_document(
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
        amc_type_services.delete_amc_type_document(type_id=pk, document_id=document_id)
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
        places = amc_type_selectors.amc_type_homes(
            organization=self.organization,
            app=self.app_code,
            allowed=None if self.membership.is_owner else frozenset({request.territory_id}),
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
