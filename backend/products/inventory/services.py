"""Business logic for the Inventory product, delegating to shared catalog & packaging services."""

from __future__ import annotations

from products.dms.sales import services as sales_services

create_item = sales_services.create_item
update_item = sales_services.update_item
set_item_active = sales_services.set_item_active
create_package = sales_services.create_package
