from __future__ import annotations

from django.db.models import QuerySet

from products.dms.sales import selectors as sales_selectors
from products.dms.sales.models import (
    BankAccount,
    Invoice,
    PaymentReceived,
    SalesOrder,
)


def list_sales_orders() -> QuerySet[SalesOrder]:
    """Return sales orders from the shared DMS sales ledger."""
    return sales_selectors.list_sales_orders()


def list_invoices() -> QuerySet[Invoice]:
    """Return invoices from the shared DMS sales ledger."""
    return sales_selectors.list_invoices()


def list_payments() -> QuerySet[PaymentReceived]:
    """Return payments received from the shared DMS sales ledger."""
    return sales_selectors.list_payments()


def list_commissions():
    """Return agent commissions from the shared DMS sales ledger."""
    return sales_selectors.list_agent_commissions()


def list_bank_accounts() -> QuerySet[BankAccount]:
    """Return organization bank accounts."""
    return sales_selectors.list_banks()
