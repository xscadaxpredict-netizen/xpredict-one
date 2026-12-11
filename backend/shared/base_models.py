"""
Base model and mixins shared by every module.

Rules these encode, from CLAUDE.md:

- UUID primary keys everywhere.
- No foreign keys across databases. Tenant rows reference control-plane rows
  (users, territories) with plain UUID fields, never a ForeignKey.
- Unit-scoped models filter by the `allowed_territories` contextvar, which is
  resolved per app --- meaningless in CRM, load-bearing in DMS (C5, C7).

Everything here is abstract: `shared` is not a Django app, owns no tables and
has no migrations. It is the bottom of the dependency graph --- no business
logic, and no imports from core/, products/ or config/, enforced by
import-linter.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from types import MappingProxyType
from typing import ClassVar, Final

from django.db import models
from django.db.models.signals import pre_delete, pre_save

from shared.exceptions import AuthorizationError, ConflictError


class _NotSet:
    """The type of `NOT_SET`. One instance exists; compare with `is`."""

    def __repr__(self) -> str:
        return "<allowed_territories: NOT_SET>"


NOT_SET: Final = _NotSet()
"""
"NOBODY HAS DECIDED WHICH DEALERSHIPS THIS CODE MAY SEE" --- the sentinel.

`allowed_territories` has THREE states, and the third is the point:

- a frozenset: somebody decided, and it is these dealerships (empty = none);
- None: somebody decided, and it is every dealership;
- NOT_SET: nobody decided, and `TerritoryScopedManager` REFUSES to query.

Before this, None meant both "everything, on purpose" and "nobody set it", so
any code path that forgot --- a view not built on `TenantAPIView`, a Celery
task, a management command --- silently read every dealership's records. That
is fail-open, the one thing CLAUDE.md's tenancy rules forbid. Now forgetting is
an exception on the first query, noticed by whoever wrote the code rather than
by a dealer looking at another dealer's enquiries.
"""


class TerritoryScopeMissingError(RuntimeError):
    """
    A dealership-scoped model was queried with `allowed_territories` never set.

    The sibling of `config.routers.TenantContextMissingError`: that one says
    "which DATABASE?" was never answered, this one says "which DEALERSHIPS?"
    was not. A programming error, so a 500 --- never a guess.
    """


class HomeMissingError(RuntimeError):
    """
    A child record was saved with no parent to take its home from.

    Every `home_follows` record hangs off a parent (a follow-up off an
    enquiry, a complaint off a site), so this is a programming error --- a
    500, never a guess at where the record should live.
    """


# NOT_SET until somebody decides. `TenantAPIView` decides per request from
# `resolve_allowed_territories(membership, app)`; anything else says so explicitly
# with `territory_scope()`. The middleware resets it to NOT_SET at the start of
# every org-scoped request and restores it in a `finally`.
allowed_territories: ContextVar[frozenset[uuid.UUID] | _NotSet | None] = ContextVar(
    "allowed_territories", default=NOT_SET
)


@contextmanager
def territory_scope(territories: frozenset[uuid.UUID] | None) -> Iterator[None]:
    """
    Decide which dealerships the code inside may see, then put it back.

    `territory_scope(None)` is "every dealership, on purpose" --- a fleet-wide
    report, a data fix, a test building rows. Writing it is the point: the
    choice is visible in the code, the way `required_permissions = []` is,
    instead of being what happens when nobody set anything.

    Restores the previous value in a `finally`, so a nested scope or an
    exception cannot leak a wider one outwards.
    """
    token = allowed_territories.set(territories)
    try:
        yield
    finally:
        allowed_territories.reset(token)


# ---------------------------------------------------------------------------
# WHOSE RECORDS -- THE PEOPLE TEST (C72 piece 4, C77; built for Sales
# 2026-11-28). The territory wall asks "is this record filed somewhere you
# cover?"; this asks "is it yours, or somebody's below you on the reporting
# chart?". A record is seen only when BOTH say yes.
#
# THE SAME THREE STATES AS `allowed_territories`, for the same reason:
# - a frozenset of user ids: these people's records (yourself included);
# - None: everybody's, on purpose (the owner; an app with no chart);
# - NOT_SET: nobody decided, and `PeopleScopedManager` REFUSES to query.
#
# `TenantAPIView` decides per request from `resolve_visible_people()`; the
# tenant middleware resets it to NOT_SET around every request. Anything else
# (a test, a script) says so with `people_scope(...)`.
# ---------------------------------------------------------------------------

visible_people: ContextVar[frozenset[uuid.UUID] | _NotSet | None] = ContextVar(
    "visible_people", default=NOT_SET
)


class PeopleScopeMissingError(RuntimeError):
    """
    A people-scoped model was queried with `visible_people` never set. The
    sibling of `TerritoryScopeMissingError`: a programming error, so a 500 --
    never a guess at whose records to show.
    """


@contextmanager
def people_scope(people: frozenset[uuid.UUID] | None) -> Iterator[None]:
    """
    Decide whose records the code inside may see, then put it back.
    `people_scope(None)` is "everybody's, on purpose", like `territory_scope(None)`.
    """
    token = visible_people.set(people)
    try:
        yield
    finally:
        visible_people.reset(token)


# ---------------------------------------------------------------------------
# DATA SHARING DOWN (who-sees-what step 2, piece 2b-1, the owner 2026-12-11).
# A territory may share a sub-module with the people placed BELOW it, at a
# level: read, read + write, read + write + delete. Beside "where you sit" and
# "whose records", a request knows a third thing -- which territories above
# the person share each sub-module with them, and how far.
#
# `shared_territories`: sub-module code -> {territory id: rank}, rank 1 read,
# 2 read + write, 3 read + write + delete. `sharing_need`: the rank THIS
# request needs -- reading 1, saving 2, deleting 3 (`TenantAPIView` sets both
# from the HTTP method). So a request that writes does not even find a record
# shared to it read only: it is not found (404), the first lock.
#
# THE DEFAULT IS NOTHING SHARED, not "nobody decided": unlike the territory
# wall, forgetting to set it can only show FEWER records, never more. Shell,
# tasks and tests see no sharing unless they say so (`sharing_scope()`).
#
# `shared` knows nothing about the levels' names or the territory table --
# `shared` is the bottom layer; `core` turns its answers into these numbers.
# ---------------------------------------------------------------------------

SHARE_READ: Final = 1
SHARE_WRITE: Final = 2
SHARE_DELETE: Final = 3

# A read-only empty mapping: a ContextVar default is shared by every context.
NOTHING_SHARED: Final[Mapping[str, Mapping[uuid.UUID, int]]] = MappingProxyType({})
shared_territories: ContextVar[Mapping[str, Mapping[uuid.UUID, int]]] = ContextVar(
    "shared_territories", default=NOTHING_SHARED
)
sharing_need: ContextVar[int] = ContextVar("sharing_need", default=SHARE_READ)


def shared_ids(section: str | None, need: int | None = None) -> frozenset[uuid.UUID]:
    """
    The territories sharing `section` with this request at `need` or above
    (default: what the request needs). Empty for a record type that is not
    shared (`sharing_section` None).
    """
    if not section:
        return frozenset()
    need = sharing_need.get() if need is None else need
    return frozenset(
        territory_id
        for territory_id, rank in shared_territories.get().get(section, {}).items()
        if rank >= need
    )


def shared_rank(record) -> int | None:
    """
    How far `record` is shared down to this request, as a rank (1 read, 2 +
    write, 3 + delete) -- or None: it is in the caller's own area, or not a
    shared record. For the "shared by ..., read only" marker on screens.
    """
    section = getattr(record, "sharing_section", None)
    allowed = allowed_territories.get()
    if not section or allowed is NOT_SET or allowed is None or record.territory_id in allowed:
        return None
    return shared_territories.get().get(section, {}).get(record.territory_id)


@contextmanager
def sharing_scope(
    shared: Mapping[str, Mapping[uuid.UUID, int]], need: int = SHARE_READ
) -> Iterator[None]:
    """Decide what is shared down to the code inside, then put it back (tests, scripts)."""
    shared_token = shared_territories.set(shared)
    need_token = sharing_need.set(need)
    try:
        yield
    finally:
        sharing_need.reset(need_token)
        shared_territories.reset(shared_token)


@contextmanager
def whole_deal() -> Iterator[None]:
    """
    READ A DEAL WHOLE -- every territory, everybody's, nothing shared-filtered.

    For the checks that keep a deal consistent (one live order per enquiry, an
    enquiry's status from all its quotes and orders, what a delete would
    touch), which must count records the caller cannot see: a Delhi rep allowed
    to convert North's shared quote must still be stopped by North's order
    hidden from them. Use it ONLY around queries limited by the deal's own keys
    (`enquiry=...`, `quotation=...`) -- never around a lookup by an id the
    caller sent, which would then reach any territory.
    """
    with territory_scope(None), people_scope(None), sharing_scope(NOTHING_SHARED):
        yield


class TimestampMixin(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditMixin(models.Model):
    """
    Who created and last changed this row.

    Plain UUIDs, not ForeignKeys: the User table lives in the control database
    and this row may live in a tenant database. A ForeignKey here would be a
    cross-database relation, which the router refuses.
    """

    created_by_user_id = models.UUIDField(null=True, blank=True, editable=False)
    updated_by_user_id = models.UUIDField(null=True, blank=True, editable=False)

    class Meta:
        abstract = True


class OwnedRecord(models.Model):
    """
    A RECORD'S OWNER (the owner, 2026-12-09): the person a record belongs to,
    beside who created it. Set to the creator when the record is first saved
    unless a form named somebody else, and changed by editing the record.

    A plain UUID, as `created_by_user_id`: the User table is in the control
    database. FOR NOW IT IS A FIELD ONLY -- it decides nothing about who sees a
    record (the owner is to set those rules later); the people test still reads
    each model's `people_fields`.

    Listed AFTER the record's base (`class Customer(TerritoryScopedModel,
    OwnedRecord)`), so the base's Meta and managers stay the record's.
    """

    owner_user_id = models.UUIDField(null=True, blank=True)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.owner_user_id is None and self.created_by_user_id:
            self.owner_user_id = self.created_by_user_id
        super().save(*args, **kwargs)


class BaseModel(TimestampMixin, AuditMixin, models.Model):
    """Default base for every model in the project."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TerritoryScopedManager(models.Manager):
    """
    Manager for models belonging to a territory (a dealership, today).

    Only used by unit-aware apps. `allowed_territories` of None means unrestricted,
    which is the correct value both for an org-level person and for any request
    into an app that has no units at all. NOT_SET raises (see `NOT_SET`).

    THIS IS ALSO THE MANAGER BEHIND `.objects.create()` AND REVERSE RELATIONS
    (`enquiry.followups.all()`), so those refuse too when nobody has decided.
    Following a ForeignKey upwards (`quotation.enquiry`) and `Model.save()` use
    Django's plain base manager and are not affected.
    """

    def get_queryset(self):
        return self._scoped(with_shared=True)

    def own(self):
        """
        ONLY the records reached through the caller's own area (and, for a
        people-scoped type, the people test) -- NOT those shared down to them
        (who-sees-what step 2). For "may see it through its parent" rules,
        where a parent seen only by sharing must not bring its children along:
        each sub-module's sharing stands alone (the owner, 2026-12-09).
        """
        return self._scoped(with_shared=False)

    def _allowed(self):
        allowed = allowed_territories.get()
        if allowed is NOT_SET:
            raise TerritoryScopeMissingError(
                f"{self.model.__name__} was queried with no dealership scope decided. "
                "Inside a DMS request `TenantAPIView` sets it; anywhere else wrap the "
                "code in `territory_scope(...)` -- `territory_scope(None)` for every dealership, "
                "on purpose."
            )
        return allowed

    def _shared(self, with_shared: bool) -> frozenset[uuid.UUID]:
        if not with_shared:
            return frozenset()
        return shared_ids(getattr(self.model, "sharing_section", None))

    def _scoped(self, *, with_shared: bool):
        allowed = self._allowed()
        qs = super().get_queryset()
        if allowed is None:
            return qs
        test = models.Q(territory_id__in=allowed)
        shared = self._shared(with_shared)
        if shared:
            # SHARED DOWN TO THEM (step 2): the records filed AT a territory
            # above that shares this sub-module at the level this request needs.
            test |= models.Q(territory_id__in=shared)
        return qs.filter(test)


class PeopleScopedManager(TerritoryScopedManager):
    """
    The territory wall AND the people test (C77): the records filed inside
    your places whose person -- any of the model's `people_fields` -- is
    somebody in `visible_people`.

    `people_fields` names the user-id columns that make a record somebody's:
    an enquiry is its creator's and its assignee's. Since `visible_people` is
    you and everybody below you, "the assignee is in it" means you are the
    assignee or above them -- C77's "above any of them".

    Like the territory manager, this is behind `.objects.create()` and reverse
    relations too; following a ForeignKey upwards (`enquiry.customer`) uses the
    plain base manager and is not filtered. `all_territories` skips both tests.
    """

    def _scoped(self, *, with_shared: bool):
        allowed = self._allowed()
        people = visible_people.get()
        if people is NOT_SET:
            raise PeopleScopeMissingError(
                f"{self.model.__name__} was queried with nobody deciding whose records "
                "it may show. Inside a DMS request `TenantAPIView` sets it; anywhere else "
                "wrap the code in `people_scope(...)` -- `people_scope(None)` for everybody's, "
                "on purpose."
            )
        qs = models.Manager.get_queryset(self)
        if allowed is None and people is None:
            return qs
        own = models.Q()
        if allowed is not None:
            own &= models.Q(territory_id__in=allowed)
        if people is not None:
            fields = self.model.people_fields
            if not fields:
                raise PeopleScopeMissingError(f"{self.model.__name__} names no `people_fields`.")
            whose = models.Q()
            for field in fields:
                whose |= models.Q(**{f"{field}__in": people})
            own &= whose
        shared = self._shared(with_shared)
        if shared:
            # SHARING SKIPS THE PEOPLE TEST (Q129 a): a record shared down is
            # seen whoever owns it -- else sharing would show almost nothing.
            return qs.filter(own | models.Q(territory_id__in=shared))
        return qs.filter(own)


class TerritoryScopedModel(BaseModel):
    """
    Base for operational records owned by a dealer.

    `territory_id` is a plain UUID referencing Territory in the control database.

    Accessing another dealer's record must return 404, not 403 --- the default
    manager filtering the row out of existence is what produces that, so views
    should use `objects` and let get_object_or_404 do the rest. `all_territories` is
    the deliberate escape hatch for fleet-wide reporting, and every use of it
    needs to be justified.

    WHERE A RECORD LIVES --- ITS HOME (C72 piece 3 step 3a, C76). Every
    concrete subclass declares EXACTLY ONE of these, and
    `tests/test_record_homes.py` fails for a model that declares neither:

    - `home_kinds`: the kinds of territory this record may be filed at, e.g.
      `("organisation", "region", "dealer", "branch")` for an enquiry. A
      person files it, and `core.api.home_for()` offers only these kinds
      inside the person's subtree. Product structure, decided by us, not a
      per-customer setting.
    - `home_follows`: the parent ForeignKey(s) whose home this record takes
      --- a follow-up lives wherever its enquiry lives, whoever adds it.
      Several names when a record hangs off one of several parents; the
      first that is set wins. `save()` copies the parent's `territory_id`
      every time, so a caller's own place can never leak into a child
      (the bug this replaced: a regional manager's follow-up on a Delhi
      East enquiry was filed at Delhi, the first dealership in their region,
      where Delhi East's people could not see it).
    """

    territory_id = models.UUIDField(db_index=True)

    home_kinds: ClassVar[tuple[str, ...] | None] = None
    home_follows: ClassVar[tuple[str, ...] | None] = None
    # THE SUB-MODULE A RECORD IS SHARED AS (who-sees-what step 2): the code of an
    # `AppSection` leaf, e.g. "enquiry". A child names its parent's -- a
    # follow-up is shared with its enquiry. None: never shared down.
    sharing_section: ClassVar[str | None] = None

    objects = TerritoryScopedManager()
    # ruff reads `models.Manager()` as a field declaration and flags the
    # ordering; it is a manager, and the Django style order is correct here.
    all_territories = models.Manager()  # noqa: DJ012

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.home_follows:
            self.territory_id = self._parent_home()
        super().save(*args, **kwargs)

    def _parent_home(self) -> uuid.UUID:
        # Following a ForeignKey upwards uses Django's base manager, so this
        # works whatever `allowed_territories` says (see the manager above).
        for name in self.home_follows or ():
            parent = getattr(self, name)
            if parent is not None:
                return parent.territory_id
        raise HomeMissingError(
            f"{type(self).__name__} takes its home from {self.home_follows}, and none is set."
        )


# ---------------------------------------------------------------------------
# A CLOSED TERRITORY'S RECORDS ARE READ-ONLY (C63, built 2026-11-25 at the
# owner's word): "the records stay, and stay visible ... what stops is
# writing". Closing already shuts out the people placed only there; this stops
# everybody else who can see the records -- the owner too -- from changing
# them until the territory is reopened. Reading is untouched.
#
# PER REQUEST, LIKE `allowed_territories`: `TenantAPIView` sets the ids of the
# organisation's closed DMS territories; the tenant middleware clears it to
# "none" around every request, so nothing leaks to the next one. Outside a
# request (shell, tasks, Delete's record transfer) nothing is closed here.
#
# CHECKED ON EVERY SAVE AND DELETE of a territory record, through Django's
# signals -- so `Model.save()`, `objects.create()`, `instance.delete()` AND
# `queryset.delete()` are all covered. A queryset's `.update()` fires no
# signal and is NOT covered: no DMS service changes a record's content that
# way today (only flags like `is_active`, after a save on its parent that this
# refuses first).
# ---------------------------------------------------------------------------

closed_territories: ContextVar[frozenset[uuid.UUID]] = ContextVar(
    "closed_territories", default=frozenset()
)


class TerritoryClosedError(ConflictError):
    """A record at a closed territory was created, changed or deleted. 409."""

    code = "territory_closed"
    message = (
        "This territory is closed, so its records are read-only. Reopen it to change them."
    )


def _refuse_closed(sender, instance, **kwargs) -> None:
    if isinstance(instance, TerritoryScopedModel) and (
        instance.territory_id in closed_territories.get()
    ):
        raise TerritoryClosedError


pre_save.connect(_refuse_closed, dispatch_uid="territory_closed_refuses_saves")
pre_delete.connect(_refuse_closed, dispatch_uid="territory_closed_refuses_deletes")


# ---------------------------------------------------------------------------
# THE SECOND LOCK ON SHARED RECORDS (who-sees-what step 2, piece 2b-1). The
# first is the manager: a request that saves does not find a record shared to
# it read only. This refuses, on every save and delete, a record that IS
# shared down to the caller at a level too low for it -- Read only for a save,
# anything but Read / Write / Delete for a delete (a LINE of its parent, only
# Read / Write: it goes with an edit, 2b-2c) -- whatever code path got hold of
# it. A record inside the caller's own area, or not shared to them at all, is
# not this lock's business. Like the closed-territory lock, a
# queryset's `.update()` fires no signal and is not covered.
# ---------------------------------------------------------------------------


class SharedRecordReadOnlyError(AuthorizationError):
    """A record shared down below the level this change needs. 403: it may be seen."""

    code = "shared_record_read_only"
    message = "This record is shared with you, but not to change in that way."


def _shared_rank_short(instance, need: int) -> bool:
    if not isinstance(instance, TerritoryScopedModel) or not instance.sharing_section:
        return False
    allowed = allowed_territories.get()
    if allowed is NOT_SET or allowed is None or instance.territory_id in allowed:
        return False
    rank = shared_territories.get().get(instance.sharing_section, {}).get(instance.territory_id)
    return rank is not None and rank < need


def _refuse_shared_save(sender, instance, **kwargs) -> None:
    if _shared_rank_short(instance, SHARE_WRITE):
        raise SharedRecordReadOnlyError


def _refuse_shared_delete(sender, instance, **kwargs) -> None:
    # A CHILD'S LINE GOES WITH AN EDIT OF ITS PARENT (2b-2c): a quote's, a work
    # order's or a purchase order's lines are replaced when it is saved, so
    # removing one needs only what CHANGING the parent needs (Read / Write).
    # Deleting a child on its own still needs Read / Write / Delete: that
    # request does not even find it below that level (the first lock).
    need = SHARE_WRITE if _is_a_line(instance) else SHARE_DELETE
    if _shared_rank_short(instance, need):
        raise SharedRecordReadOnlyError


def _is_a_line(instance) -> bool:
    """
    A PART OF ITS PARENT: it follows a parent (`home_follows`) that is shared
    under the SAME sub-module -- a quote's line, a work order's line. A report
    or a schedule follows a parent too, but has a switch of its own: not a line.
    """
    section = getattr(instance, "sharing_section", None)
    for name in getattr(instance, "home_follows", None) or ():
        parent = instance._meta.get_field(name).related_model
        if section and getattr(parent, "sharing_section", None) == section:
            return True
    return False


pre_save.connect(_refuse_shared_save, dispatch_uid="shared_record_refuses_saves")
pre_delete.connect(_refuse_shared_delete, dispatch_uid="shared_record_refuses_deletes")
