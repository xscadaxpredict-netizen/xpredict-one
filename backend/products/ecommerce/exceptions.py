from __future__ import annotations

from shared.exceptions import DomainError


class EmptyCartError(DomainError):
    code = "empty_cart"
    http_status = 400

    def __init__(self):
        super().__init__("Add at least one item to your cart before placing an order.")


class StoreProductNotFoundError(DomainError):
    code = "store_product_not_found"
    http_status = 404

    def __init__(self):
        super().__init__("One or more items in your cart are inactive or no longer available.")
