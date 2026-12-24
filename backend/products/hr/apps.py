from django.apps import AppConfig


class HrConfig(AppConfig):
    """
    Tenant app. HR (2026-12-21):
    people: employees, attendance, leave, payroll.
    """

    name = "products.hr"
    label = "product_hr"
