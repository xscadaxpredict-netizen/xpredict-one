"""
Research & Development -> Home (2026-12-21). Empty for now: it proves the
app is wired end to end.
"""

from __future__ import annotations

from rest_framework.response import Response

from .base import RndBaseView


class RndDashboardView(RndBaseView):
    """GET dashboard/ -- the app's Home. No figures until Research & Development has records."""

    def get(self, request, *args, **kwargs):
        return Response({"app": "rnd", "organisation_name": self.organization.name})
