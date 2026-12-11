from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Tenant app for billing, receivables, payables, banking, and accounting."""

    name = "products.accounts"
    label = "product_accounts"
