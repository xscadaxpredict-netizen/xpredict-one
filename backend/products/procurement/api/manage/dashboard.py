"""PROCUREMENT'S OWN VIEWS -- its Dashboard (the owner, 2026-12-24)."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response

from products.dms.sales.models import quote_today
from products.procurement import selectors
from products.procurement.api.manage.base import ProcurementBaseView
from shared.query_params import date_param


class ProcurementDashboardView(ProcurementBaseView):
    """`?from=&to=` narrow what was ordered and from whom; the rest is as of today."""

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            selectors.dashboard(
                today=quote_today(),
                date_from=date_param(request, "from"),
                date_to=date_param(request, "to"),
            )
        )
