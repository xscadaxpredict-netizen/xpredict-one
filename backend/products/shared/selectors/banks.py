"""
Reading our own bank accounts.
"""

from __future__ import annotations

from django.db.models import QuerySet

from products.shared.models import BankAccount, bank_accounts_at_q


def list_banks() -> QuerySet[BankAccount]:
    """The active bank accounts the person may see (`BankAccountManager`), defaults first."""
    return BankAccount.objects.filter(is_active=True).order_by("-is_default", "bank_name")


def list_banks_at(*, territory_id, root_id) -> QuerySet[BankAccount]:
    """
    The active accounts of ONE territory, for a form writing a record filed
    there (R4). The caller checks the person may write there: a regional
    manager quoting for a ticked dealer prints the DEALER's account, though
    Masters -> Bank Accounts never lists it for them.
    """
    return BankAccount.all_territories.filter(
        bank_accounts_at_q(territory_id, root_id), is_active=True
    ).order_by("-is_default", "bank_name")
