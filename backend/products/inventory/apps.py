from django.apps import AppConfig


class InventoryConfig(AppConfig):
    """Tenant app for catalog items, stock control, packaging, and fulfillment."""

    name = "products.inventory"
    label = "product_inventory"
