"""Business logic for the Accounts product, delegating to shared sales/finance services."""

from __future__ import annotations

from products.dms.sales import services as sales_services

create_sales_order = sales_services.create_sales_order
create_invoice = sales_services.create_invoice
record_payment = sales_services.record_payment
create_bank_account = sales_services.create_bank_account
