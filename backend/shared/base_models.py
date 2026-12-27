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
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import ClassVar, Final

from django.db import models
from django.db.models.signals import pre_delete, pre_save

from shared.exceptions import ConflictError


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


# RECORD TYPES THIS REQUEST SHOWS BY TERRITORY ALONE, whoever made them, as
# model labels ("dms_sales.customer"). The people test above is an app's own
# rule, and two apps can show one table: a customer is its creator's in DMS,
# but in SMS everybody's at the territories they see (the owner, 2026-12-24).
# `TenantAPIView` sets it from the view's `by_territory_only`. EMPTY means the
# people test applies to everything, so forgetting it shows less, never more.
by_territory_only: ContextVar[frozenset[str]] = ContextVar(
    "by_territory_only", default=frozenset()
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


@contextmanager
def whole_deal() -> Iterator[None]:
    """
    READ A DEAL (OR A JOB) WHOLE -- every territory, everybody's.

    For the checks that keep a deal consistent (one live order per enquiry, an
    enquiry's status from all its quotes and orders, what a delete would
    touch), which must count records the caller cannot see: a rep acting on
    their own quote must still be stopped by an order on the same enquiry kept
    from them by the territory wall or the people test. And for what a job
    moves by itself (a work order following its visits, filed at another
    territory). Use it ONLY around queries limited by the deal's own keys
    (`enquiry=...`, `quotation=...`) -- never around a lookup by an id the
    caller sent, which would then reach any territory.
    """
    with territory_scope(None), people_scope(None):
        yield


# ---------------------------------------------------------------------------
# WHICH APP THE REQUEST CAME TO (the owner, 2026-12-24): `/orgs/<slug>/<app>/...`.
# A record several apps share remembers the app it was made in, and some lists
# show only the open app's (`products/shared/source.py`). Set by the tenant
# middleware for the one request and reset after it, like the scopes above.
# NOT_SET until somebody decides: a script or a task says it with `app_scope()`.
# ---------------------------------------------------------------------------

current_app: ContextVar[str | _NotSet] = ContextVar("current_app", default=NOT_SET)


class AppNotKnownError(RuntimeError):
    """
    Code made, or listed, a record that says which app it belongs to, with no app
    decided. A programming mistake, and refused rather than guessed.
    """


def app_now() -> str:
    app = current_app.get()
    if app is NOT_SET:
        raise AppNotKnownError(
            "No app was decided for this code. Under a request the address decides; "
            "anywhere else, wrap it in `app_scope(...)`."
        )
    return app


@contextmanager
def app_scope(app: str) -> Iterator[None]:
    """Run a block of code as `app`: a task, a command, a test."""
    token = current_app.set(app)
    try:
        yield
    finally:
        current_app.reset(token)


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
        allowed = allowed_territories.get()
        if allowed is NOT_SET:
            raise TerritoryScopeMissingError(
                f"{self.model.__name__} was queried with no dealership scope decided. "
                "Inside a DMS request `TenantAPIView` sets it; anywhere else wrap the "
                "code in `territory_scope(...)` -- `territory_scope(None)` for every dealership, "
                "on purpose."
            )
        qs = super().get_queryset()
        if allowed is None:
            return qs
        return qs.filter(territory_id__in=allowed)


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

    def get_queryset(self):
        qs = super().get_queryset()
        people = visible_people.get()
        if people is NOT_SET:
            raise PeopleScopeMissingError(
                f"{self.model.__name__} was queried with nobody deciding whose records "
                "it may show. Inside a DMS request `TenantAPIView` sets it; anywhere else "
                "wrap the code in `people_scope(...)` -- `people_scope(None)` for everybody's, "
                "on purpose."
            )
        if people is None or self.model._meta.label_lower in by_territory_only.get():
            return qs
        fields = self.model.people_fields
        if not fields:
            raise PeopleScopeMissingError(f"{self.model.__name__} names no `people_fields`.")
        test = models.Q()
        for field in fields:
            test |= models.Q(**{f"{field}__in": people})
        return qs.filter(test)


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
      `("organisation", "dealer", "branch")` for an enquiry. A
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
            # `None` for a link nobody set: a required one RAISES when it is read empty.
            parent = getattr(self, name, None)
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


# ---------------------------------------------------------------------------
# WHERE THE PERSON ASKING WORKS -- for what belongs to ONE territory and is
# never widened by ticks: DMS items (R3, the owner 2026-12-18). Three states,
# like the others:
# - an `ItemPlace`: the territory they work at (None: nowhere), the
#   organisation's root, and whether they see everything (the owner);
# - None: everything, on purpose (a script, a test building rows);
# - NOT_SET: nobody decided. A reader with the territory wall also undecided
#   refuses already; one with the wall deciding "everything" (None) reads all.
# `TenantAPIView` decides per request; the tenant middleware resets it.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ItemPlace:
    territory_id: uuid.UUID | None
    root_id: uuid.UUID
    sees_everything: bool = False


item_place: ContextVar[ItemPlace | _NotSet | None] = ContextVar("item_place", default=NOT_SET)


@contextmanager
def item_scope(place: ItemPlace | None) -> Iterator[None]:
    """Decide where the code inside works, for items (R3), then put it back."""
    token = item_place.set(place)
    try:
        yield
    finally:
        item_place.reset(token)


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
