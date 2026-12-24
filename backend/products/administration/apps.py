from django.apps import AppConfig


class AdministrationConfig(AppConfig):
    """
    Tenant app. Administration (2026-12-21):
    the business's day-to-day running: help desk, reception, visitors, the office.
    """

    name = "products.administration"
    label = "product_administration"
