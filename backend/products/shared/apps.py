from django.apps import AppConfig


class SharedConfig(AppConfig):
    name = "products.shared"
    label = "shared"
    verbose_name = "Shared records"
