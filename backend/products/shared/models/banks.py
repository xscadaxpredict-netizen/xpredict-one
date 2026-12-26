"""
OUR OWN BANK ACCOUNTS -- shared: added in DMS's and Accounts' settings, printed on quotes and
invoices.
"""

from __future__ import annotations

from django.db import models

from products.shared.source import SourceAppRecord
from shared.base_models import (
    NOT_SET,
    BaseModel,
    TerritoryScopeMissingError,
    allowed_territories,
    item_place,
)

# ============================================================================
# BankAccount
# ============================================================================

def bank_accounts_at_q(territory_id, root_id) -> models.Q:
    """
    THE BANK ACCOUNTS OF ONE TERRITORY (R4, the owner 2026-12-19), as a filter:
    its own and nobody else's -- nothing is shared, nothing comes from above or
    below. The organisation's have no territory (NULL; `main` filed a few at
    the root itself, which is the same place). Nowhere (None): none.
    """
    if territory_id is None:
        return models.Q(pk__in=[])
    if territory_id == root_id:
        return models.Q(territory_id__isnull=True) | models.Q(territory_id=root_id)
    return models.Q(territory_id=territory_id)


class BankAccountManager(models.Manager):
    """
    WHICH BANK ACCOUNTS THE PERSON ASKING SEES (R4): the owner every one;
    anybody else those of the territory they work at -- ticks never widen them.
    """

    def get_queryset(self):
        allowed = allowed_territories.get()
        if allowed is NOT_SET:
            raise TerritoryScopeMissingError(
                f"{self.model.__name__} was queried with no dealership scope decided."
            )
        qs = super().get_queryset()
        place = item_place.get()
        if place is NOT_SET:
            # Nobody said where they work: only "everything, on purpose" reads.
            if allowed is None:
                return qs
            raise TerritoryScopeMissingError(
                f"{self.model.__name__} was queried with no work place decided (item_scope)."
            )
        if place is None or place.sees_everything:
            return qs
        return qs.filter(bank_accounts_at_q(place.territory_id, place.root_id))


class BankAccount(BaseModel, SourceAppRecord):
    """
    A bank account printed on quotes and invoices, and paid into.

    ITS TERRITORY'S ONLY (R4, the owner 2026-12-19): `territory_id` NULL is the
    organisation's own. See `bank_accounts_at_q()`.

    Frontend ref: BankAccount interface — bank_name, account_no, ifsc_code.
    """

    territory_id = models.UUIDField(null=True, blank=True, db_index=True)
    bank_name = models.CharField(max_length=255)
    account_no = models.CharField(max_length=30)
    ifsc_code = models.CharField(max_length=15)
    branch_name = models.CharField(max_length=255, blank=True, default="")
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    objects = BankAccountManager()
    all_territories = models.Manager()

    class Meta:
        db_table = "shared_bank_account"
        indexes = [
            models.Index(fields=["territory_id", "is_default"]),
            models.Index(fields=["territory_id", "is_active"]),
        ]

    # DELETE TERRITORY takes these along (R4; `territory_records.py` finds every
    # model with `moves_with_territory`). `to_id` None is the organisation.
    moves_with_territory = True

    @classmethod
    def assert_may_move(cls, *, from_id, to_id) -> None:
        """Any number of accounts may sit at one territory: nothing to refuse."""

    @classmethod
    def move_territory(cls, *, from_id, to_id) -> int:
        """The target keeps its own default; the arriving ones stop being one."""
        moving = cls.all_territories.filter(territory_id=from_id)
        if cls.all_territories.filter(territory_id=to_id, is_default=True).exists():
            moving.update(is_default=False)
        return moving.update(territory_id=to_id)

    def __str__(self) -> str:
        return f"{self.bank_name} — {self.account_no}"

    @property
    def is_org_bank(self) -> bool:
        return self.territory_id is None
