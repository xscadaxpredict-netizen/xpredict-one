"""Business logic for the Procurement product, delegating to shared purchase services."""

from __future__ import annotations

from products.dms.purchase import services as purchase_services

create_purchase_order = purchase_services.create_purchase_order
update_purchase_order = purchase_services.update_purchase_order
send_purchase_order = purchase_services.send_purchase_order
cancel_purchase_order = purchase_services.cancel_purchase_order
delete_purchase_order = purchase_services.delete_purchase_order
create_vendor = purchase_services.create_vendor
update_vendor = purchase_services.update_vendor
