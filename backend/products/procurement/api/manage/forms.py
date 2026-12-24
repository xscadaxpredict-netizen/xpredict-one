"""
PROCUREMENT'S OWN VIEWS -- the purchase-order form's helpers (owner, item presets, your
company) (the owner, 2026-12-17: every app on its own views). Permissions not built yet:
empty `required_permissions` / `method_permissions`, the slots for Procurement's own
codes. The rules stay with the module that owns the data.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework.request import Request
from rest_framework.response import Response

from core.organizations.models import Territory
from products.dms.sales.models import Enquiry
from products.procurement.api.manage.base import ProcurementBaseView
from products.shared.api.serializers import ProductPresetReadSerializer
from products.shared.item_places import picker_fit
from products.shared.owners import owner_choices
from products.shared.selectors import items as item_selectors
from shared.exceptions import ConflictError


class ProcurementProductPresetListView(ProcurementBaseView):
    """
    The quote form's item picker: active items the person may see, on
    `dms.enquiry.view` (quoting needs no Items permission). Read only: items
    are added and edited in DMS -> Items (`ProcurementItemListCreateView`, 2026-11-27).
    """

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        products = item_selectors.list_products()
        # R3: `?territory=<id>` -- only items that fit a record filed there.
        fits = picker_fit(self.organization, request)
        if fits is not None:
            products = products.filter(fits)
        return Response(
            ProductPresetReadSerializer(products, many=True, context={"request": request}).data
        )


class ProcurementCurrentDealerProfileView(ProcurementBaseView):
    """
    Returns the current business unit (dealership) profile for the requesting user,
    or organization fallback if the user is org-scoped.
    """

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:

        territory_id = request.territory_id
        if territory_id:
            unit = Territory.objects.using("default").filter(id=territory_id).first()
            if unit:
                address_parts = [p for p in [unit.city, unit.state, unit.postal_code] if p]
                return Response(
                    {
                        "id": str(unit.id),
                        "company_name": unit.name,
                        "address": ", ".join(address_parts),
                        "city": unit.city or "",
                        "state": unit.state or "",
                        "postal_code": unit.postal_code or "",
                        "contact_person": unit.contact_person or "",
                        "email": unit.email or "",
                        "phone": unit.phone or "",
                        "gstin": unit.gstin or "",
                        "pan": unit.pan or "",
                        "is_dealer": True,
                    }
                )

        return Response(
            {
                "id": None,
                "company_name": self.organization.name,
                "address": "",
                "city": "",
                "state": "",
                "postal_code": "",
                "contact_person": "",
                "email": "",
                "phone": "",
                "gstin": "",
                "pan": "",
                "is_dealer": False,
            }
        )


class ProcurementOwnerChoicesView(ProcurementBaseView):
    """
    GET: who a Sales form's OWNER picker offers (the owner, 2026-12-09) -- the
    people who can see the record's territory, by name. For anybody who may make or change a
    Sales record. The owner is one of the record's people in the people test.
    """

    # Nothing required on its own: any one of the Sales writes below opens it.
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        # WHO MAY OWN IT (2026-12-09): people who can see the record's territory
        # -- the one it is filed at (`territory_id`: an existing record's, or its
        # parent's), else where a new one of yours would be filed. Unsure where
        # (several places, none chosen): every DMS person; the save checks.
        territory_id = request.query_params.get("territory_id") or None
        if territory_id is None:
            try:
                territory_id = self.home_for(Enquiry)
            except ConflictError:
                territory_id = None
        return Response(owner_choices(self.organization, territory_id))
