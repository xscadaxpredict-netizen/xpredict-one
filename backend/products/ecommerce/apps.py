from django.apps import AppConfig


class EcommerceConfig(AppConfig):
    """Tenant app for online storefront, catalog, and customer orders."""

    name = "products.ecommerce"
    label = "product_ecommerce"
