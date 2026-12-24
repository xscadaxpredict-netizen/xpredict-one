"""
HR -> Home (2026-12-21). Empty for now: it proves the
app is wired end to end.
"""

from __future__ import annotations

from rest_framework.response import Response

from .base import HrBaseView


class HrDashboardView(HrBaseView):
    """GET dashboard/ -- the app's Home. No figures until HR has records."""

    def get(self, request, *args, **kwargs):
        return Response({"app": "hr", "organisation_name": self.organization.name})
