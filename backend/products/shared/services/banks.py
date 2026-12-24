"""
The rules for our own bank accounts.
"""

from __future__ import annotations

import uuid

from django.db.models import Q

from config.transactions import tenant_atomic
from products.shared.models import BankAccount, bank_accounts_at_q
from shared.base_models import NOT_SET, item_place
from shared.exceptions import field_error, not_found


def bank_for_record(bank_id, *territories, field: str, kept_id=None) -> BankAccount | None:
    """
    THE ACCOUNT A RECORD NAMES IS ONE OF ITS OWN TERRITORY'S (R4, the owner
    2026-12-19), checked on every save that names one: quote, invoice, payment.
    `kept_id`: the one it already has, which it may keep whatever happened to
    it since. An unknown account and another territory's are refused in the
    same words. A script that decided no place is not held to the territory.

    `territories`: the record's own; for a PAYMENT its invoices' too, as it is
    filed where its recorder works and the money lands in the invoice's account.
    """
    if not bank_id:
        return None
    if kept_id and str(bank_id) == str(kept_id):
        return BankAccount.all_territories.filter(id=bank_id).first()
    banks = BankAccount.all_territories.filter(is_active=True)
    place = item_place.get()
    if place is not NOT_SET and place is not None:
        fits = Q(pk__in=[])
        for territory_id in territories:
            fits |= bank_accounts_at_q(territory_id, place.root_id)
        banks = banks.filter(fits)
    bank = banks.filter(id=bank_id).first()
    if bank is None:
        raise field_error(
            field,
            "not_for_this_territory",
            "Choose one of the bank accounts of the territory this record is filed at.",
        )
    return bank


def _only_default(bank: BankAccount) -> None:
    """One default per territory: this account's neighbours stop being it."""
    BankAccount.all_territories.filter(territory_id=bank.territory_id, is_default=True).exclude(
        pk=bank.pk
    ).update(is_default=False)


def _get_bank_account(bank_id) -> BankAccount:
    """One the person may change: the manager already hides every other territory's."""
    bank = BankAccount.objects.filter(id=bank_id).first()
    if bank is None:
        raise not_found("Bank account")
    return bank


@tenant_atomic
def create_bank_account(
    *,
    territory_id: uuid.UUID | None,
    actor_user_id: uuid.UUID,
    bank_name: str,
    account_no: str,
    ifsc_code: str,
    branch_name: str = "",
    is_default: bool = False,
    is_active: bool = True,
) -> BankAccount:
    """A new account of `territory_id` (None: the organisation's)."""
    bank = BankAccount.all_territories.create(
        territory_id=territory_id,
        created_by_user_id=actor_user_id,
        bank_name=bank_name,
        account_no=account_no,
        ifsc_code=ifsc_code,
        branch_name=branch_name,
        is_default=is_default,
        is_active=is_active,
    )
    if is_default:
        _only_default(bank)
    return bank


@tenant_atomic
def update_bank_account(
    *, bank_id: uuid.UUID, actor_user_id: uuid.UUID, **updates
) -> BankAccount:
    """Edit one. Its territory is fixed once made."""
    bank = _get_bank_account(bank_id)
    for key, value in updates.items():
        setattr(bank, key, value)
    bank.updated_by_user_id = actor_user_id
    bank.save()
    if updates.get("is_default"):
        _only_default(bank)
    return bank


@tenant_atomic
def delete_bank_account(*, bank_id: uuid.UUID) -> None:
    _get_bank_account(bank_id).delete()
