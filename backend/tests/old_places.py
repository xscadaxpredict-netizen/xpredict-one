"""
FOR THE TESTS OF MIGRATIONS WRITTEN BEFORE THE TABLES MOVED (2026-12-24). They call a
migration's step with today's models; the step asks for one at the app it was in then
(`dms_sales.SalesOrder`). A real migration run is not affected: Django keeps the models of every
past moment itself.
"""

from __future__ import annotations

from django.apps import apps as today
from django.core.exceptions import ImproperlyConfigured

from core.organizations.tenancy import tenant_app_labels


class AppsBeforeTheMove:
    @staticmethod
    def get_model(label: str, name: str):
        try:
            return today.get_model(label, name)
        except LookupError:
            for now in tenant_app_labels():
                if name.lower() in today.all_models[now]:
                    return today.all_models[now][name.lower()]
            raise ImproperlyConfigured(f"No model is called {name} any more.") from None


apps_before_the_move = AppsBeforeTheMove()
