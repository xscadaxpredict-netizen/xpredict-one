"""
Read logic for memberships, unit scope, and the `/me` payload.

`resolve_allowed_territories()` is the one function that turns "where does this
person's grant for this app place them" into "which dealerships may this query
see" (C7, C72) --- one place to be right, one place to test.

`me()` builds the whole answer to "who am I and what may I open". It is the
endpoint that lets the frontend delete its fakes, so the shape here is the
contract: `apps/web/src/shell/api/auth.ts` declares the matching TypeScript by
hand, because C43 removed the generated client. When the two disagree, THIS is
the source and the types are the bug.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime
from types import SimpleNamespace

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, IntegerField, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import (
    GrantStatus,
    Invitation,
    InvitationAppGrant,
    Location,
    Membership,
    MembershipAppAccess,
    MembershipAppRole,
    MembershipAppTerritory,
    MembershipAppViewTerritory,
    MembershipRole,
    MembershipStatus,
    Organization,
    Position,
    Territory,
    TerritoryApp,
    TerritoryKind,
    UnitStatus,
)
from core.permissions.models import (
    OWNER_ROLE_CODES,
    TERRITORY_ROLE_APPS,
    VIEW_ACTION,
    App,
    AppCode,
    AppSection,
    Permission,
    Role,
    RoleLevel,
    roles_for_organization,
)
from core.permissions.registry import is_unit_aware
from shared.exceptions import not_found

# WHAT EVERY READER OF A MEMBERSHIP'S ACCESS PREFETCHES (C72 step 2b): its
# per-app grants, each grant's role with that role's permissions, and each
# grant's territories. One definition, so `/me`, the permission check and the
# users list cannot drift into fetching different things.
#
# FOUR QUERIES, WHATEVER THE NUMBER OF GRANTS: the grants; their roles WITH the
# role row joined in; those roles' permissions; their territories WITH the
# territory row joined in. Plain lookups ("grants__roles__role") would spend a
# query on each join, on every request that checks a permission.
GRANTS_PREFETCH: tuple[str | Prefetch, ...] = (
    # The grants themselves with their POSITION (2026-11-27, `/me`), first so
    # the lookups below hang off this queryset.
    Prefetch("grants", queryset=MembershipAppAccess.objects.select_related("position")),
    Prefetch("grants__roles", queryset=MembershipAppRole.objects.select_related("role")),
    "grants__roles__role__permissions",
    # The territory's organisation too: the organisation's own box is named
    # after it (`display_name`), and `/me` names where somebody works (TB2).
    Prefetch(
        "grants__territories",
        queryset=MembershipAppTerritory.objects.select_related("territory__organization"),
    ),
    # The territories ticked for them (T4): ids only, for the territory wall.
    Prefetch("grants__view_territories", queryset=MembershipAppViewTerritory.objects.all()),
)


def resolve_allowed_territories(membership: Membership, app: str) -> frozenset[uuid.UUID] | None:
    """
    Which dealerships this membership may see inside this app.

    `None` MEANS UNRESTRICTED AND IS NOT THE SAME AS AN EMPTY SET. None says
    "do not filter"; an empty set would say "restricted to nothing", which
    matches no rows at all. `TerritoryScopedManager` reads this distinction
    directly, so returning the wrong one is the difference between a fleet
    manager seeing everything and seeing nothing.

    Two reasons to be unrestricted, and both are normal:

    - **The app has no dealerships** (CRM, E-commerce). A unit-scoped person's
      CRM queries must not be filtered by a column CRM does not have (C5).
    - **The owner**, everywhere by rule (C72).

    EXACTLY THEIR PLACES + THE TERRITORIES TICKED FOR THEM (T4, the manager's
    review, the owner 2026-12-12/14) -- read from the per-app grant. A tick
    gives that territory only, never what is under it; a territory added later
    is seen by nobody but the owner until it is ticked. This REPLACES "each
    place and everything below it" (C72 piece 3 step 2) and "the root means
    everything": somebody placed at the organisation sees the organisation's
    own records and what is ticked, like anybody else (exact ticks for
    everybody). `organizations/0036` ticked everything below each place at
    switch-over, so nobody lost sight that day.

    NO GRANT FOR THIS APP IS AN EMPTY SET, never None: restricted to nothing,
    so a missing grant fails closed. (The permission layer refuses such a
    request first; this is the second lock.)
    """
    if not is_unit_aware(app):
        return None
    if membership.is_owner:
        # THE OWNER IS EVERYWHERE, BY RULE (C72), whatever their grant for this
        # app says -- or whether they hold one at all. The permission layer
        # still stops them at an app the organisation has not bought (C55).
        return None
    # A DISABLED GRANT SEES NOTHING: restricted to nothing, like no grant.
    grant = next((g for g in membership.grants.all() if g.app_id == app and g.is_active), None)
    if grant is None:
        return frozenset()
    placed = {placement.territory_id for placement in grant.territories.all()}
    ticked = {view.territory_id for view in grant.view_territories.all()}
    return frozenset(placed | ticked)


def with_subtrees(
    organization_id: uuid.UUID, territories: list[Territory]
) -> frozenset[uuid.UUID]:
    """
    These territories AND EVERYTHING BELOW THEM, as ids (C72 piece 3 step 2).

    ONE QUERY, however many places: treebeard stores a box's position as a
    path that grows by one step per level ("0001" root, "00010001" North,
    "000100010001" Delhi), so everything under North is every box whose path
    STARTS WITH North's. Read on every call, never stored, so moving a box in
    the tree changes who sees what on the very next request.

    FILTERED BY ORGANISATION, ALWAYS. Every organisation's root shares one
    path sequence (CLAUDE.md), and an unfiltered tree question is a
    cross-tenant leak. Today two organisations' paths never share a prefix,
    so no test can make this filter fail -- it is the rule that keeps that
    true if the tree's numbering ever changes.

    No territories is an EMPTY set, never everything: fails closed.
    """
    if not territories:
        return frozenset()
    below = Q()
    for territory in territories:
        below |= Q(path__startswith=territory.path)
    return frozenset(
        Territory.objects.filter(organization_id=organization_id)
        .filter(below)
        .values_list("id", flat=True)
    )


# THE APPS WHOSE RECORDS ARE SOMEBODY'S: DMS's, and SMS's since it reads its
# own grant (the owner, 2026-12-24). An app here should be one that uses
# territories too (`App.unit_aware`); `products/sms/tests/test_own_grant.py` holds the
# two together, because either one alone would show everybody everything.
_APPS_WITH_A_PEOPLE_TEST = frozenset({AppCode.DMS, AppCode.SMS})


def resolve_visible_people(membership: Membership, app: str) -> frozenset[uuid.UUID] | None:
    """
    WHOSE RECORDS this membership sees in this app -- the people test (C72
    piece 4, C77; the owner's rules for Sales, 2026-11-27). User ids:

    - yourself;
    - everybody holding a position BELOW yours on the app's reporting chart
      (the whole subtree, not one level);
    - the others holding YOUR position, when it shares records with peers.

    `None` means everybody's, and is NOT the same as an empty set, exactly as
    in `resolve_allowed_territories()`: the owner (by rule), and an app with
    no chart. No active grant for the app is an empty set: fails closed.

    WHO IS ON THE CHART IS WHO HOLDS A GRANT THERE, active or disabled: a
    manager keeps seeing a deactivated rep's records. Somebody REMOVED from the
    organisation holds no grant, so their records are the owner's to see only
    (until reassigning exists -- the owner, 2026-11-28).

    Read on every request, never stored: moving a position, or a person to
    another, changes who sees what on the very next request. One query.
    """
    if app not in _APPS_WITH_A_PEOPLE_TEST:
        # Every app but the Admin panel holds a position on the one chart
        # (2026-12-17), but only these have records filed to people so far: the
        # other apps get their people test with their own records.
        return None
    if membership.is_owner:
        return None
    grant = next((g for g in membership.grants.all() if g.app_id == app and g.is_active), None)
    if grant is None:
        return frozenset()
    people = {membership.user_id}
    position = grant.position
    if position is None:
        # Nobody holds an app without one after `organizations/0041`; if somebody
        # does, they see their own records and nobody else's.
        return frozenset(people)
    below = Q(position__path__startswith=position.path) & ~Q(position_id=position.id)
    if position.share_with_peers:
        below |= Q(position_id=position.id)
    people.update(
        MembershipAppAccess.objects.filter(
            app_id=app,
            membership__organization_id=membership.organization_id,
            position__organization_id=membership.organization_id,
        )
        .filter(below)
        .values_list("membership__user_id", flat=True)
    )
    return frozenset(people)


# ---------------------------------------------------------------------------
# Where a person sits, ACROSS ALL THEIR GRANTS (C72 step 2c, commit 3).
#
# `resolve_allowed_territories()` answers a per-app question -- which dealerships does
# a DMS request see. These answer the organisation's questions -- whose people
# may this person administer, are they shut out by a closure, what does `/me`
# call them -- which used to be read from `Membership.role` and
# `Membership.unit`. Callers prefetch `GRANTS_PREFETCH`, so they walk memory.
# ---------------------------------------------------------------------------


def _placements(membership: Membership) -> list[Territory]:
    return [
        placement.territory
        for grant in membership.grants.all()
        for placement in grant.territories.all()
    ]


def placements_for(membership: Membership, app: str) -> list[Territory]:
    """Where this person's grant for ONE app places them -- not expanded."""
    return [
        placement.territory
        for grant in membership.grants.all()
        if grant.app_id == app
        for placement in grant.territories.all()
    ]


# ---------------------------------------------------------------------------
# APPS PER TERRITORY (T3, the owner 2026-12-12): which apps run where.
# The organisation (the root) runs every app the organisation subscribes to,
# by rule, with no rows; every other territory runs exactly the apps switched
# on there (`TerritoryApp`) -- nothing passes down by itself.
# ---------------------------------------------------------------------------


def subscribed_apps(organization_id: uuid.UUID) -> set[str]:
    """The apps this organisation subscribes to -- what its root runs."""
    return set(
        AppSubscription.objects.filter(
            organization_id=organization_id, status=SubscriptionStatus.ACTIVE
        ).values_list("app", flat=True)
    )


def apps_running_at(territory: Territory) -> set[str]:
    """
    The apps that run at this territory, by code. The organisation runs every
    app it subscribes to, and the Admin panel (never sold) -- so a region may
    switch the Admin panel on for its territory admins (TB1, 2026-12-16).
    """
    if territory.is_root:
        return subscribed_apps(territory.organization_id) | {AppCode.ADMIN}
    return set(TerritoryApp.objects.filter(territory=territory).values_list("app", flat=True))


def runs_at(territory: Territory, app: str) -> bool:
    """Does `app` run at this territory? The Admin panel runs at the organisation only."""
    if territory.is_root:
        return app == AppCode.ADMIN or app in subscribed_apps(territory.organization_id)
    return TerritoryApp.objects.filter(territory=territory, app_id=app).exists()


def territories_running(organization: Organization, app: str):
    """
    This organisation's territories where `app` runs: the root, and every
    territory it is switched on at. The root is in it whatever the
    subscription -- the request has already checked the person may open the
    app at all (C16).
    """
    return Territory.objects.of(organization).filter(
        Q(depth=1) | Q(apps__app_id=app)
    ).distinct()


def reach(membership: Membership) -> frozenset[uuid.UUID] | None:
    """
    Where in the organisation this person sits. `None` MEANS EVERYWHERE.

    - **The owner**: everywhere, by rule (C72).
    - **Any grant placed at the root**: everywhere -- every Organisation admin
      (their Administration grant), and organisation-wide app users such as a
      Fleet viewer, exactly as `Membership.unit IS NULL` used to say.
    - **Otherwise**: exactly the territories their grants place them at -- a
      dealer admin's dealership(s).
    - **No grants at all**: an EMPTY set, never None. Fails closed.

    WHERE THEY ARE PLACED, NOT WHAT IS BELOW. For "whose people may they
    administer", which covers everything below their places, ask
    `administers_within()`.
    """
    if membership.is_owner:
        return None
    placed = _placements(membership)
    if any(territory.is_root for territory in placed):
        return None
    return frozenset(territory.id for territory in placed)


def administers_within(
    membership: Membership, app: str | None = None
) -> frozenset[uuid.UUID] | None:
    """
    The territories whose people this person may administer. `None` means
    everywhere, exactly as `reach()`.

    TERRITORY ADMINS (TB1, the owner 2026-12-16), from their ACTIVE Admin panel
    grant:
    - placed at the organisation (Organisation admin always is) -> everywhere,
      as any Admin panel role there always was (C89);
    - placed below it -> THEIR TERRITORY + THE TERRITORIES TICKED FOR THEM on
      that grant, exactly (like records, T4) -- never what is merely below;
    - placed nowhere -> NOBODY, so removing a territory admin from their
      territory can never make them organisation-wide.

    Without an Admin panel role -- somebody managing an app's people through
    that app's role (an app's settings -> Users, `sms.user.*`): THEIR TERRITORY +
    WHAT IS TICKED FOR THEM, exactly, AT THE ORGANISATION TOO (the owner,
    2026-12-28, Q170): the same rule as the records they see. (It was "at the
    organisation -> everybody", Q140 item 6, 2026-12-16.)
    IN `app`, THAT APP'S TICKS ONLY (2026-12-24, when SMS got a Users page of its
    own): ticks are per app, so a branch ticked for somebody in DMS does not
    let them manage its people in SMS. WITHOUT `app` IT IS THE ADMIN PANEL ASKING:
    every app's ticks, and at the organisation everybody, as before.

    One query. Callers checking many people -- the users list -- ask this
    ONCE and compare each person against it, never once per person.
    """
    if membership.is_owner:
        return None
    admin = active_admin_grant(membership)
    if admin is not None:
        places = [placement.territory for placement in admin.territories.all()]
        if not places:
            return frozenset()
        if any(place.is_root for place in places):
            return None
        return frozenset(
            {place.pk for place in places}
            | {view.territory_id for view in admin.view_territories.all()}
        )
    if app is None and reach(membership) is None:
        return None
    return frozenset(
        {territory.pk for territory in _placements(membership)}
        | {
            view.territory_id
            for grant in membership.grants.all()
            if grant.status == GrantStatus.ACTIVE and app in (None, grant.app_id)
            for view in grant.view_territories.all()
        }
    )


def active_admin_grant(membership: Membership) -> MembershipAppAccess | None:
    """Their Admin panel grant if it is switched on (a disabled grant permits nothing)."""
    return next(
        (
            grant
            for grant in membership.grants.all()
            if grant.app_id == AppCode.ADMIN and grant.status == GrantStatus.ACTIVE
        ),
        None,
    )


def role_rank(role: Role) -> tuple:
    """
    WHERE A ROLE STANDS IN ITS APP (the owner, 2026-12-23; the Admin panel's and
    DMS's): the smaller, the higher. The built-ins first (Organization Admin;
    DMS Owner, DMS Admin), then the organisation's own in the order Move up /
    Move down keeps (`display_order`); the oldest first where two share a
    number, so no two roles are ever equal. ONE ORDER PER ORGANISATION, a
    territory's own DMS roles among the organisation's.
    """
    if role.is_built_in:
        return (0, role.display_order, role.code)
    return (1, role.display_order, role.created_at, str(role.pk))


def ordered_own_roles(organization: Organization, app: str) -> list[Role]:
    """The organisation's OWN roles for one app, highest first (permissions prefetched)."""
    roles = Role.objects.filter(
        organization_id=organization.id, app_id=app
    ).prefetch_related("permissions")
    return sorted(roles, key=role_rank)


def roles_below(membership: Membership, app: str):
    """
    A test for one app's roles: is this role BELOW the one this person holds
    there -- never equal (the owner, 2026-12-23)? Every role is below the
    owner; somebody with no role in the app, or whose access to it is switched
    off, is above nothing. Their own role is read once, so a list asks this once.
    """
    if membership.is_owner:
        return lambda role: True
    own = next(
        (
            held.role
            for grant in membership.grants.all()
            if grant.app_id == app and grant.status == GrantStatus.ACTIVE
            for held in grant.roles.all()
        ),
        None,
    )
    if own is None:
        return lambda role: False
    mine = role_rank(own)
    return lambda role: role_rank(role) > mine


def is_below_own_role(membership: Membership, role: Role) -> bool:
    """`roles_below()` for one role, in that role's own app."""
    return roles_below(membership, role.app_id)(role)


# Why somebody may not act on a person from the Admin panel (`why_not_act_on()`).
ACT_SELF = "self"
ACT_PEER = "peer"
ACT_NOT_BELOW = "not_below"
ACT_MORE_THAN_YOU = "more_than_you"


def _sits_at(membership: Membership) -> uuid.UUID | None:
    """The one territory somebody works at, from their (prefetched) grants."""
    return next(
        (place.territory_id for g in membership.grants.all() for place in g.territories.all()),
        None,
    )


def is_peer_admin(actor: Membership, person: Membership) -> bool:
    """
    PEERS (TB1, Q140): another admin at a territory admin's OWN territory --
    changed only from above, whatever their roles' order.
    """
    return (
        person.pk != actor.pk
        and is_territory_admin(actor)
        and active_admin_grant(person) is not None
        and _sits_at(person) is not None
        and _sits_at(person) == _sits_at(actor)
    )


def why_not_act_on(actor: Membership):
    """
    THE ADMIN PANEL'S RULE FOR PEOPLE (the owner, 2026-12-23): the Users page's
    Edit, Deactivate and Delete, the Applications tab's Edit, Disable and
    Unassign, and Manage Roles / Unassign on the Admins tab reach only somebody
    whose Admin panel role is BELOW the actor's own. Returns a test giving the
    reason not, or None when they may:

    - `self`: their own row (each act decides what that means);
    - `peer`: `is_peer_admin()`;
    - `not_below`: an equal or higher Admin panel role, and the owner;
    - `more_than_you`: a lower role holding something the actor does not.

    Somebody with NO Admin panel role is under everybody who has one. The owner
    may act on anybody. A switched-off Admin panel role still counts for the
    person holding it: it can be switched back on.

    The service refuses by this and the Users list greys by it, so the two
    cannot disagree. The actor is read once, so a list asks this once.
    """
    if actor.is_owner:
        return lambda person: None
    below = roles_below(actor, AppCode.ADMIN)
    mine = permissions_for(actor)

    def reason(person: Membership | Invitation) -> str | None:
        if isinstance(person, Invitation):
            return None  # pending: no Admin panel role before they join (C83)
        if person.pk == actor.pk:
            return ACT_SELF
        if person.is_owner:
            return ACT_NOT_BELOW
        if is_peer_admin(actor, person):
            return ACT_PEER
        role = admin_panel_role(person)
        if role is None:
            return None
        if not below(role):
            return ACT_NOT_BELOW
        if not {p.code for p in role.permissions.all()} <= mine:
            return ACT_MORE_THAN_YOU
        return None

    return reason


def is_territory_admin(membership: Membership) -> bool:
    """Holds an active Admin panel role placed below the organisation, or nowhere (TB1)."""
    return (
        not membership.is_owner
        and active_admin_grant(membership) is not None
        and administers_within(membership) is not None
    )


def standing(membership: Membership) -> str:
    """
    `owner`, `admin` or `member` -- READ FROM `is_owner` AND THE GRANTS (C72
    step 2c), no longer from `Membership.role`. Kept as these three words
    because `/me` and the users list still send them to a frontend that reads
    them, until piece 7.

    `admin` IS THE BUILT-IN ORGANISATION ADMIN ROLE ONLY (C89, answering Q70).
    It used to be ANY Administration grant, which was the same thing while that
    role was the only one; once an organisation's own Admin panel roles can be
    held (C88), somebody given "Application Admin" would have been labelled,
    counted and treated as a full Organization Admin. They are `member` here,
    and what they hold is `admin_role_of()`.
    """
    if membership.is_owner:
        return MembershipRole.OWNER
    role = admin_panel_role(membership)
    if role is not None and role.code == ORGANISATION_ADMIN_ROLE:
        return MembershipRole.ADMIN
    return MembershipRole.MEMBER


def admin_panel_role(membership: Membership) -> Role | None:
    """
    The role on this person's Administration grant -- Organisation admin or one
    of the organisation's own -- or None (C89). One role per grant
    (`grant_one_role_per_grant`). Callers prefetch `GRANTS_PREFETCH`.
    """
    for grant in membership.grants.all():
        if grant.app_id == AppCode.ADMIN:
            for held in grant.roles.all():
                return held.role
    return None


@dataclass(frozen=True)
class AdminRoleData:
    """
    The Admin panel role somebody holds, AS THE ROLES TAB NAMES IT (C89):
    `code` is the Roles tab row's code, so a role's Users tab finds its holders
    by it. The owner is `"owner"`, a rule rather than a role row.
    """

    code: str
    name: str


# What the Roles tab calls the two built-ins. "Organization Admin" is not the
# role row's own name ("Organisation admin"): the owner's spelling, from Zoho.
OWNER_ROLE_NAME = "Organization Owner"
ORGANISATION_ADMIN_NAME = "Organization Admin"


def admin_role_of(membership: Membership) -> AdminRoleData | None:
    """
    WHAT THIS PERSON IS IN THE ADMIN PANEL, by the role they actually hold
    (C89): Organization Owner, Organization Admin, one of the organisation's
    own roles by its name -- or None. Every label and count reads this, never
    "holds Administration at all".
    """
    if membership.is_owner:
        return AdminRoleData(code="owner", name=OWNER_ROLE_NAME)
    role = admin_panel_role(membership)
    if role is None:
        return None
    name = ORGANISATION_ADMIN_NAME if role.code == ORGANISATION_ADMIN_ROLE else role.name
    return AdminRoleData(code=role.code, name=name)


def dealership_of(membership: Membership) -> Territory | None:
    """
    The ONE place a dealership-scoped person sits, for `/me`'s `unit_id` and
    `unit_name` and the launcher's DMS summary -- or None.

    None for anybody who sits everywhere, and ALSO for somebody placed at
    several dealerships (C72, Q10): `/me` has one field, and naming one of two
    would be wrong. Nothing in the product can place a person at two yet; the
    frontend learns about several in piece 7.
    """
    if reach(membership) is None:
        return None
    places = {territory.id: territory for territory in _placements(membership)}
    return next(iter(places.values())) if len(places) == 1 else None


def is_shut_out_by_closure(membership: Membership) -> bool:
    """
    C63, READ FROM THE GRANTS: true when EVERY place this person sits is a
    closed dealership.

    With one placement that is exactly the old rule ("your dealership is
    closed"). With several (C72, Q10), closing one of them must not lock
    somebody out of the other -- they go on working at the one still open.
    (Whether they should still see the closed one's records is C63's
    read-only question, Q21, and belongs to piece 3's wall.)

    Anybody who sits everywhere is never shut out: closing a dealership does
    not touch organisation-level people. Nobody with no placements is "closed"
    either -- they are refused by having nothing, not by this.
    """
    if reach(membership) is None:
        return False
    places = {territory.id: territory for territory in _placements(membership)}.values()
    return bool(places) and all(territory.status == UnitStatus.DISABLED for territory in places)


@dataclass(frozen=True)
class SubModuleData:
    """A sub-module the person may see, with its visible tabs (C79)."""

    code: str
    tabs: list[str]


@dataclass(frozen=True)
class ModuleData:
    """A module the person may see, with its visible sub-modules (C79)."""

    code: str
    sub_modules: list[SubModuleData]


@dataclass(frozen=True)
class AppAccessData:
    """One app's availability for one membership. Mirrors `AppAccess` in auth.ts."""

    key: str
    subscribed: bool
    accessible: bool
    summary: str | None

    modules: list[ModuleData]
    """
    WHAT THE PERSON MAY SEE, AS THE APP'S OWN TREE (C79, the owner 2026-11-19):
    module -> sub-module -> tab, only the parts they may see, in menu order.
    See `module_tree()`. Every app has this shape; DMS's modules have no
    sub-modules until DMS moves onto the section tree.
    """

    permissions: list[str]

    role: AppRoleData | None
    """
    THE ROLE THEY HOLD IN THIS APP (the owner, 2026-11-24: "each app will have
    their own role"). The admin app's is their Admin panel role (C89) -- what
    `MembershipData.admin_role` used to say before it was removed. Any
    other app's is their grant's role; the owner's is "Owner" in every app,
    held by rule. None where they hold no role -- a dealer admin reaches the
    Admin panel through a DMS role, not an Admin panel one -- and for an app
    they cannot open, which reports nothing about itself (C22).
    """

    places: list[str]
    """
    Where this app places them, by name (the root shows the organisation's).
    Empty for the owner (everywhere), for the Admin panel (organisation-wide
    by nature) and for an app they cannot open.
    """

    position: AppPositionData | None = None
    """
    THEIR PLACE ON THIS APP'S REPORTING CHART (2026-11-27, position chart step
    3). None for the owner (above the chart by rule), for an app with no chart,
    for an app they cannot open, and for a DMS grant given before positions
    were required (step 5).
    """


@dataclass(frozen=True)
class MembershipData:
    """One organization this person belongs to. Mirrors `Membership` in auth.ts."""

    org_id: uuid.UUID
    org_name: str
    org_slug: str
    role: str
    unit_id: uuid.UUID | None
    unit_name: str | None
    apps: list[AppAccessData]

    """
    WHETHER THIS ORGANIZATION'S DATABASE EXISTS YET (C50).

    Per membership, not per user: somebody can belong to two organizations with
    only one of them provisioned, and the launcher has to be right about which
    one it is about to open.

    False is normal for a few seconds after signup and permanent if
    provisioning failed for good. Either way the launcher refuses to open an
    app, because the first business query would hit a database that is not
    there -- today that is nothing, since no tenant app has models, and the
    moment DMS has one it is a 500 on every page.
    """
    is_ready: bool

    """
    WHETHER THIS PERSON'S DEALERSHIP HAS BEEN CLOSED (C63).

    Always False for somebody organisation-wide -- they have no dealership to
    close, and closing one does not touch them.

    THE MEMBERSHIP IS STILL RETURNED, which is the point of having this field
    at all. Dropping it would be easier and would produce the screen C58 was
    written to remove: zero memberships, and a sign-in page saying access was
    removed when the person is perfectly entitled and their branch simply shut.
    Every app comes back inaccessible, so there is nothing to open -- and this
    says why, so the shell can tell them instead of showing an empty launcher.
    """
    unit_closed: bool

    territory: PlaceData | None = None
    """The one territory they work at, in every app (2026-12-16); None when nowhere."""

    territory_admin: bool = False
    """
    Their Admin panel role sits below the organisation (TB1): they manage that
    territory and what is ticked for them, and their own box is read-only.
    """


@dataclass(frozen=True)
class MeData:
    """Mirrors `Me` in auth.ts."""

    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    memberships: list[MembershipData]


def me(user) -> MeData:
    """
    Everything the shell needs to render itself for this person.

    ONLY ACTIVE MEMBERSHIPS. An `invited` membership has not been accepted and
    a `disabled` one has been switched off; either appearing here would put an
    organization in the launcher that the person cannot use.

    Organization SUSPENSION is deliberately not filtered here. This endpoint
    answers "where do you belong"; refusing a suspended organization's requests
    is the tenant middleware's job, and doing it in both places means two rules
    that have to agree.
    """
    memberships = list(
        Membership.objects.filter(user=user, status=MembershipStatus.ACTIVE)
        .select_related("organization")
        .prefetch_related(*GRANTS_PREFETCH)
        .order_by("organization__name")
    )

    # The whole catalogue, fetched once rather than per membership: an owner
    # holds all of it (C72). It is the same list for every organization,
    # because the catalogue is platform-wide (C28).
    catalogue = list(Permission.objects.all())

    # Every app's section tree, fetched once for the same reason: tens of rows,
    # platform-wide, and walked in memory for each membership (C79).
    sections = {section.id: section for section in AppSection.objects.all()}

    active_subscriptions = set(
        AppSubscription.objects.filter(
            organization_id__in=[m.organization_id for m in memberships],
            status=SubscriptionStatus.ACTIVE,
        ).values_list("organization_id", "app")
    )

    return MeData(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        memberships=[
            _membership_data(membership, catalogue, sections, active_subscriptions)
            for membership in memberships
        ],
    )


def _membership_data(
    membership: Membership,
    catalogue: list[Permission],
    sections: dict[uuid.UUID, AppSection] | None,
    active_subscriptions: set[tuple[uuid.UUID, str]],
) -> MembershipData:
    # Every permission this person holds here, from BOTH sources -- the
    # owner rule and their grants -- bucketed by the app the permission belongs
    # to, which is not always the app of the role that granted it. The DMS
    # System administrator role grants `admin.user.*`, and that is how a
    # dealer admin reaches Administration (C40).
    #
    # NO STANDING SOURCE SINCE C72 STEP 2c: an organisation admin holds
    # Administration through their "Organisation admin" grant (Q60), and
    # `Membership.role` confers nothing.
    held: dict[str, set[Permission]] = {}
    granted_apps: set[str] = set()

    if membership.is_owner:
        # THE OWNER HOLDS EVERYTHING, BY RULE (C72 step 2c) -- every permission
        # of every app, as though granted every app. It is NOT a way round
        # billing: `_app_data()` still requires the subscription, so an owner
        # is not let into an app the organisation has not bought (C55).
        #
        # By rule rather than by rows because rows would need topping up every
        # time an app, a role or a permission is added, and the first one
        # forgotten leaves the one account that must never be locked out
        # short of something.
        for permission in catalogue:
            held.setdefault(permission.app_id, set()).add(permission)
        granted_apps.update(AppCode)

    # FROM THE PER-APP GRANTS (C72 step 2b), not `AppAccess`. Callers prefetch
    # `GRANTS_PREFETCH`, so this walks memory rather than the database.
    for grant in membership.grants.all():
        if not grant.is_active:
            # DISABLED (the app tile's Disable): it opens nothing and permits
            # nothing, while keeping its role and places for Enable.
            continue
        granted_apps.add(grant.app_id)
        for held_role in grant.roles.all():
            for permission in held_role.role.permissions.all():
                held.setdefault(permission.app_id, set()).add(permission)

    # FROM THE GRANTS SINCE C72 STEP 2c, not `Membership.role` / `.unit`.
    unit_closed = is_shut_out_by_closure(membership)
    dealership = dealership_of(membership)

    return MembershipData(
        org_id=membership.organization_id,
        org_name=membership.organization.name,
        org_slug=membership.organization.slug,
        role=standing(membership),
        unit_id=dealership.id if dealership else None,
        unit_name=dealership.name if dealership else None,
        # `organization` is select_related in `me()`, so this costs no query.
        is_ready=membership.organization.is_ready,
        unit_closed=unit_closed,
        territory=(
            PlaceData(place.pk, place.display_name)
            if (place := next(iter(_placements(membership)), None))
            else None
        ),
        territory_admin=is_territory_admin(membership),
        apps=[
            _app_data(
                app, membership, held, sections, granted_apps, active_subscriptions, unit_closed
            )
            for app in AppCode
        ],
    )


def _app_data(
    app: str,
    membership: Membership,
    held: dict[str, set[Permission]],
    sections: dict[uuid.UUID, AppSection] | None,
    granted_apps: set[str],
    active_subscriptions: set[tuple[uuid.UUID, str]],
    unit_closed: bool = False,
) -> AppAccessData:
    permissions = held.get(app, set())

    if unit_closed:
        # A CLOSED DEALERSHIP OPENS NOTHING (C63) -- including Administration,
        # which a dealer admin would otherwise still reach. Every org-scoped
        # endpoint refuses them anyway (`OrgScopedAPIView`), so a tile that
        # looked clickable would lead straight to a 403; this is the launcher
        # agreeing with the backend rather than discovering it on the way in.
        #
        # `subscribed` is still reported honestly: the organisation's billing
        # is not this person's business but it is not a secret either, and
        # saying False would describe the organisation wrongly.
        return AppAccessData(
            key=app,
            subscribed=app == AppCode.ADMIN
            or (membership.organization_id, app) in active_subscriptions,
            accessible=False,
            summary=None,
            modules=[],
            permissions=[],
            role=None,
            places=[],
        )

    if app == AppCode.ADMIN:
        # Administration is never bought and never granted a row: it comes with
        # the platform, and holding any `admin.*` permission is what opens it
        # (C40, C44). Reported as subscribed so the launcher needs no special
        # case for it.
        subscribed = True
        accessible = bool(permissions)
    else:
        subscribed = (membership.organization_id, app) in active_subscriptions
        # BOTH facts are required, which is the whole of C16. A grant left
        # behind on a cancelled subscription must open nothing --- the grant is
        # not revoked when billing lapses, so this is where that is caught.
        accessible = subscribed and app in granted_apps

    if not accessible:
        # An app they cannot open reports nothing about itself. Returning its
        # modules or permissions anyway would tell the browser what the person
        # would have been able to do, which is the hiding undone (C22).
        return AppAccessData(
            key=app,
            subscribed=subscribed,
            accessible=False,
            summary=None,
            modules=[],
            permissions=[],
            role=None,
            places=[],
        )

    # ONLY FOR `/me`, like the tree: `permissions_for()` (sections None) runs on
    # every request and never reads a role, so it is not made to look them up.
    role, places, position = (
        _role_in_app(app, membership) if sections is not None else (None, [], None)
    )
    return AppAccessData(
        key=app,
        subscribed=subscribed,
        accessible=True,
        summary=_summary(app, membership),
        # None from `permissions_for()`, which never reads the tree (see there).
        modules=module_tree(app, permissions, sections) if sections is not None else [],
        permissions=sorted(permission.code for permission in permissions),
        role=role,
        places=places,
        position=position,
    )


OWNER_APP_ROLE = ("owner", "Owner")


def _role_in_app(
    app: str, membership: Membership
) -> tuple[AppRoleData | None, list[str], AppPositionData | None]:
    """
    The role this person holds in `app`, where it places them (2026-11-24), and
    their position on its chart (2026-11-27).

    THE ADMIN APP'S IS `admin_role_of()` -- the Admin panel role (C89), which
    `/me` sends nowhere else. Every other app's comes from
    its ACTIVE grant (a disabled one opens nothing, so it never gets here); the
    owner's is "Owner" everywhere, by rule (C72 step 2c).

    Walks prefetched grants (`GRANTS_PREFETCH`): no query per app. The root's
    name is the organisation's (`Territory.display_name`), read from the
    membership's own organisation rather than once more per place.
    """
    if app == AppCode.ADMIN:
        admin = admin_role_of(membership)
        return (AppRoleData(code=admin.code, name=admin.name) if admin else None), [], None
    if membership.is_owner:
        # The owner holds the top of the chart, the Owner position (2026-11-27),
        # in every app that takes a position -- all but the Admin panel, which
        # returned above.
        top = Position.objects.root_for(membership.organization)
        position = AppPositionData(id=top.pk, name=top.display_name)
        return AppRoleData(*OWNER_APP_ROLE), [], position

    for grant in membership.grants.all():
        if grant.app_id != app or not grant.is_active:
            continue
        held = next(iter(grant.roles.all()), None)
        places = sorted(
            membership.organization.name
            if placement.territory.is_root
            else placement.territory.name
            for placement in grant.territories.all()
        )
        position = (
            AppPositionData(id=grant.position.pk, name=grant.position.name)
            if grant.position
            else None
        )
        role = AppRoleData(code=held.role.code, name=held.role.name) if held else None
        return role, places, position
    return None, [], None


def module_tree(
    app: str, permissions: set[Permission], sections: dict[uuid.UUID, AppSection]
) -> list[ModuleData]:
    """
    The parts of `app` these permissions let somebody SEE, as the app's own
    tree: modules, each with its sub-modules, each with its tabs (C79; the
    shape the owner chose for `/me`, 2026-11-19).

    AN APP ON THE SECTION TREE (the Admin panel) is answered from it, by
    `_visible_section_ids()`'s rules, in the menu's own order (`display_order`).
    A permission with no section -- the Admin panel's Dealers and Territories
    (Q64) -- shows nothing here.

    AN APP PARTLY ON IT (DMS since `permissions/0029`, 2026-11-28: Home, Items,
    Sales and the gear are on the tree; Site Services, Tech Support, E-Commerce
    and Tools are held) gets BOTH: its tree's modules, then -- for permissions
    with no section -- the old `module` words as modules with no sub-modules,
    sorted, skipping a word the tree already sent. So the held modules' screens
    keep appearing exactly as before. An app with no sections at all is the
    same rule with an empty tree.
    """
    tree = _tree_modules(app, permissions, sections)
    on_the_tree = any(section.app_id == app for section in sections.values())
    if on_the_tree and app not in _APPS_WITH_HELD_MODULES:
        # Wholly on the tree (the Admin panel): a permission with no section
        # shows nothing.
        return tree
    on_tree = {module.code for module in tree}
    old_words = sorted(
        {p.module for p in permissions if p.section_id is None and p.module not in on_tree}
    )
    return [*tree, *(ModuleData(code=code, sub_modules=[]) for code in old_words)]


# APPS PARTLY ON THE SECTION TREE: some modules on it, some still answered by
# their permissions' old `module` words. DMS from `permissions/0029` until the
# held modules (Site Services, Tech Support, E-Commerce, Tools) join the tree.
_APPS_WITH_HELD_MODULES = frozenset({AppCode.DMS})


def _tree_modules(
    app: str, permissions: set[Permission], sections: dict[uuid.UUID, AppSection]
) -> list[ModuleData]:
    """The modules of `app`'s section tree these permissions let somebody see."""
    if not any(section.app_id == app for section in sections.values()):
        return []

    children: dict[uuid.UUID | None, list[AppSection]] = {}
    for section_id in _visible_section_ids(permissions, sections):
        section = sections[section_id]
        children.setdefault(section.parent_id, []).append(section)

    def under(parent_id: uuid.UUID | None) -> list[AppSection]:
        return sorted(children.get(parent_id, []), key=lambda s: (s.display_order, s.code))

    return [
        ModuleData(
            code=module.code,
            sub_modules=[
                SubModuleData(code=sub.code, tabs=[tab.code for tab in under(sub.id)])
                for sub in under(module.id)
            ],
        )
        for module in under(None)
    ]


def _visible_section_ids(
    permissions: set[Permission], sections: dict[uuid.UUID, AppSection]
) -> set[uuid.UUID]:
    """
    The sections these permissions let somebody SEE (C79, "what shows").

    A LEAF SHOWS IF THEY HOLD ITS `view`, and only its view: holding another
    action of a leaf without its view opens nothing (C79 rule 5) -- you cannot
    act on a page you cannot see.

    A SUB-MODULE OR MODULE SHOWS IF ANYTHING UNDER IT DOES. Nobody is granted
    a container, so each visible leaf brings every section above it, which is
    what lets a menu draw the path down to it.
    """
    visible: set[uuid.UUID] = set()
    for permission in permissions:
        if permission.action_id != VIEW_ACTION or permission.section_id is None:
            continue
        section_id: uuid.UUID | None = permission.section_id
        # Stop at a section already added: everything above it is in too.
        while section_id is not None and section_id not in visible:
            visible.add(section_id)
            section_id = sections[section_id].parent_id
    return visible


def _summary(app: str, membership: Membership) -> str | None:
    """
    A line of FACT the server knows and the browser cannot.

    Static wording belongs in the frontend catalog --- "Dealership management"
    is copy, not data, and shipping copy from Django means a backend release to
    fix a typo. So this returns a count or a name, or nothing.

    The fake's DMS line, "Sales - Service - Tech support across 12 dealers",
    mixed the two: the module names are copy the frontend already has, and only
    the dealer count was ever a server fact. Only the count is sent.
    """
    if app != AppCode.DMS:
        return None

    dealership = dealership_of(membership)
    if dealership is not None:
        return dealership.name

    # DEALERS ONLY: regions, branches and warehouses are territories too (C72),
    # and "4 dealerships" must not count the region they sit in -- nor one of
    # `main`'s head offices until they are retired (`is_head_office`).
    count = Territory.objects.filter(
        organization_id=membership.organization_id,
        kind=TerritoryKind.DEALER,
        is_head_office__isnull=True,
        status=UnitStatus.ACTIVE,
    ).count()
    return f"{count} dealership" if count == 1 else f"{count} dealerships"


# ---------------------------------------------------------------------------
# The authorization chain, links two and three (C49).
#
# `OrgScopedAPIView` is link one: it answers "do you belong to this
# organization". These two answer "may you do this" and "to whom".
#
# THEY DELIBERATELY REUSE `_membership_data()` RATHER THAN RE-DERIVING. The
# launcher and the guards have to agree about what somebody holds, and the
# cheap way to write `permissions_for()` would have been a fresh loop over
# `app_access` -- which is the same shape as the CSRF header and the token
# denylist: two implementations of one rule, where the drift is invisible until
# it matters. Here the dangerous direction is a guard believing in a permission
# the launcher never granted, so there is one derivation and both callers go
# through it.
# ---------------------------------------------------------------------------


def apps_open_to(membership: Membership) -> frozenset[str]:
    """
    The apps this membership may open right now: the ones the launcher shows.

    THE SAME DERIVATION AS `/me` AND `permissions_for()`, for the reason given
    above, so a tile and the addresses behind it cannot disagree: an ACTIVE
    grant (or the owner, by rule) AND the organisation's subscription (C16).

    THE CATALOGUE IS NOT READ ([]): only Administration opens by permission,
    and its endpoints name theirs. So `admin` in this answer means nothing for
    the owner -- `OrgScopedAPIView` never asks about it. One query.
    """
    active_subscriptions = set(
        AppSubscription.objects.filter(
            organization_id=membership.organization_id,
            status=SubscriptionStatus.ACTIVE,
        ).values_list("organization_id", "app")
    )
    data = _membership_data(membership, [], None, active_subscriptions)
    return frozenset(app.key for app in data.apps if app.accessible)


def permissions_for(membership: Membership) -> frozenset[str]:
    """
    Every permission code this membership holds right now.

    Flattened across apps, because a guard asks "may you invite somebody",
    not "may you invite somebody in DMS". The bucketing `/me` does is for the
    sidebar, which needs to know which app a capability showed up under; an
    authorization check does not care where it came from.

    THE C16 GATE APPLIES HERE TOO, which is the reason this goes through
    `_membership_data()`. A grant left behind on a cancelled subscription
    opens nothing (`_app_data`), so it must also permit nothing -- otherwise
    the launcher hides an app while the endpoints behind it still answer.

    ONE KNOWN ASYMMETRY, inherited rather than introduced: Administration is
    never bought, so its bucket is not gated on a subscription. A dealer admin
    whose organization cancelled DMS therefore keeps `admin.user.*`, because
    those permissions arrive through the DMS System administrator role but land
    in the `admin` bucket. Whether that is right is a product question -- it is
    arguably correct, since somebody has to be able to manage people in an
    organization that has stopped paying for DMS -- and it is recorded in Q34
    rather than changed quietly here.

    Costs a few queries. Prefetch as `me()` does if you are asking for a list
    of memberships; for one caller on one request it is not worth caching.
    """
    catalogue = list(Permission.objects.all())
    active_subscriptions = set(
        AppSubscription.objects.filter(
            organization_id=membership.organization_id,
            status=SubscriptionStatus.ACTIVE,
        ).values_list("organization_id", "app")
    )

    # NO SECTIONS (`None`): a permission check never reads them, and this runs
    # on every request -- fetching the tree here would be a query for nothing.
    data = _membership_data(membership, catalogue, None, active_subscriptions)

    return frozenset(code for app in data.apps if app.accessible for code in app.permissions)


def can_manage(
    membership: Membership, target_unit_id: uuid.UUID | None, app: str | None = None
) -> bool:
    """
    May this person administer somebody attached to `target_unit_id`?

    `None` as the target means an organization-wide person -- an owner, an org
    admin, or somebody holding an org-level role like Fleet viewer.

    TWO KINDS OF ADMINISTRATOR, and they are the two branches (C40, C23):

    - **Organization-wide** (`unit_id IS NULL`, which the check constraint
      guarantees for owner and admin standing): manages everybody, including
      every dealership's people. Reaching into a dealership's users is an
      audited override rather than the normal path, but it is allowed.
    - **A dealer admin** (`member` standing, a dealership, and the DMS System
      administrator role): manages exactly their own dealership's people and
      nobody else's -- not another dealership's, and not an organization-wide
      person, who is senior to them and whose scope they do not share.

    THIS ANSWERS SCOPE ONLY, never capability. Holding `admin.user.update` is
    a separate question asked by the view; a Sales representative passes this
    function for their own dealership and still may not manage anybody. Both
    checks are required and they refuse differently: failing this is a 404,
    because a person outside your scope must be indistinguishable from one who
    does not exist, while failing the permission check is a 403.
    """
    # THE ACTOR'S SIDE READS THE GRANTS (C72 step 2c), expanded to subtrees
    # (piece 3 step 2). The TARGET here is a single dealership id -- from a
    # form, or an invitation's `unit` -- and a member is judged by
    # `can_manage_person()` instead.
    scope = administers_within(membership, app)
    if scope is None:
        return True
    return target_unit_id is not None and target_unit_id in scope


def _person_inside(scope: frozenset[uuid.UUID] | None, person: Membership) -> bool:
    """
    Everywhere `person` sits is inside `scope` -- an actor's, already worked out.
    The organisation is a place like any other: somebody working there is inside
    the scope of a colleague there, and of nobody below.
    """
    if scope is None:
        return True
    places = {territory.pk for territory in _placements(person)}
    return bool(places) and places <= scope


def can_manage_person(
    actor: Membership, person: Membership | Invitation, app: str | None = None
) -> bool:
    """
    May `actor` administer this person? BOTH SIDES FROM THE GRANTS (C72 step
    2d) for a member: the person must sit somewhere, and everywhere they sit
    must be inside the actor's reach.

    - Somebody at the organisation (the owner too) is reached only by an actor
      whose reach has the organisation in it: an admin there, never one below.
    - Somebody placed at Delhi AND Jaipur is managed only by somebody whose
      reach covers both -- a Delhi dealer admin does not get them.
    - Somebody with no grants, or placed nowhere yet, sits nowhere, and only
      organisation-wide admins reach them.

    THE ACTOR'S PLACES COVER EVERYTHING BELOW THEM (piece 3 step 2): an admin
    at North manages somebody at Delhi. The PERSON's side stays where they are
    placed, unexpanded -- "everywhere they sit is inside my subtree" needs
    only the actor's side expanded.

    AN INVITATION SITS NOWHERE (C83: no `unit` any more) -- like a member with
    no grants, only organisation-wide admins reach it.

    `app`: from that app's own Users page, its reach (`administers_within()`).
    """
    if isinstance(person, Invitation):
        # Where they were invited to work (TC1); nowhere = organisation-wide only.
        return can_manage(actor, person.territory_id, app)
    return _person_inside(administers_within(actor, app), person)


def territories_seen_by(membership: Membership) -> frozenset[uuid.UUID] | None:
    """
    TERRITORY MANAGEMENT FOR A TERRITORY ADMIN (TB1, the owner 2026-12-16):
    their own territory and the territories ticked for them on their Admin
    panel grant -- ONLY WHAT IS TICKED, never merely below. `None` for
    everybody else who may open it: the whole tree.
    """
    return administers_within(membership) if is_territory_admin(membership) else None


def territory_tree(
    organization: Organization, viewer: Membership | None = None
) -> list[Territory]:
    """
    Security & Controls -> Territory Management: the organisation's whole tree
    in tree order, each box with `parent_id`, `people_count` -- the people
    placed AT it, in any app, counted once each -- and `running_apps`, the
    apps that run there (T3) as `{code, name}` by name: the organisation's box
    lists every app it subscribes to. What is under a box the screen adds up
    from the tree itself.
    """
    people = (
        MembershipAppTerritory.objects.filter(territory=OuterRef("pk"))
        .order_by()
        .values("territory")
        .annotate(total=Count("app_access__membership", distinct=True))
        .values("total")
    )
    territories = list(
        Territory.objects.of(organization)
        .select_related("organization", "location")
        .annotate(people_count=Coalesce(Subquery(people, output_field=IntegerField()), Value(0)))
        .order_by("path")
    )
    names = dict(App.objects.values_list("code", "name"))
    switched: dict = {}
    for territory_id, code in TerritoryApp.objects.filter(
        territory__organization=organization
    ).values_list("territory_id", "app_id"):
        switched.setdefault(territory_id, set()).add(code)
    # The organisation runs the Admin panel too (TB1), so a territory may switch it on.
    subscribed = subscribed_apps(organization.pk) | {AppCode.ADMIN}
    names[AppCode.ADMIN] = "Admin panel"
    for territory in territories:
        codes = subscribed if territory.is_root else switched.get(territory.pk, set())
        territory.running_apps = sorted(
            ({"code": code, "name": names.get(code, code)} for code in codes),
            key=lambda app: app["name"],
        )
    tree = _with_parent_ids(organization, territories)
    # A territory admin sees their own box and what is ticked for them (TB1).
    seen = territories_seen_by(viewer) if viewer is not None else None
    if seen is not None:
        tree = [territory for territory in tree if territory.pk in seen]
    return tree


@dataclass(frozen=True)
class TerritoryPersonData:
    """
    One person on a territory's People tab, in one app (T3). Mirrors
    `TerritoryPerson` in the frontend's `territories` API.
    """

    id: uuid.UUID
    """Their MEMBERSHIP id -- the same id DMS settings -> Users uses."""
    first_name: str
    last_name: str
    email: str
    role: AppRoleData | None
    other_places: list[str]
    """Where else they work in this app, by name."""
    access_status: str
    """Their grant: `active`, or `disabled` after a Deactivate."""
    can_see: list[PlaceData] = field(default_factory=list)
    """The territories ticked for them in this app (T4), beside their places."""
    places: list[PlaceData] = field(default_factory=list)
    """Every place they work at in this app, with ids -- the picker locks them (T4b)."""
    apps_not_run_here: list[str] = field(default_factory=list)
    """
    Assign users only: the apps they hold that this territory does not run, by
    name -- placing them is refused until those go (2026-12-16).
    """
    apps: list[str] = field(default_factory=list)
    """
    Every app they hold, by name ("Admin panel" included) -- placing and
    removing move all of them (2026-12-16), and the screens say which.
    """
    held_apps: list[str] = field(default_factory=list)
    """
    Assign users only: the same apps BY CODE, so the dialog can grey the ones
    they hold already (the owner, 2026-12-22: placing gives apps).
    """
    why_not: str | None = None
    """
    The People tab only: why the viewer may not remove them
    (`why_not_act_on()`, 2026-12-23), or None.
    """


def _ticks(grant: MembershipAppAccess) -> list[PlaceData]:
    """The territories ticked for this grant (T4), by name."""
    return sorted(
        (
            PlaceData(view.territory.pk, view.territory.display_name)
            for view in grant.view_territories.all()
        ),
        key=lambda place: place.name,
    )


def _territory_person(grant: MembershipAppAccess, territory: Territory) -> TerritoryPersonData:
    user = grant.membership.user
    held = next(iter(grant.roles.all()), None)
    return TerritoryPersonData(
        id=grant.membership_id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        role=AppRoleData(held.role.code, held.role.name) if held else None,
        other_places=sorted(
            p.territory.display_name
            for p in grant.territories.all()
            if p.territory_id != territory.pk
        ),
        access_status=str(grant.status),
        can_see=_ticks(grant),
        places=sorted(
            (PlaceData(p.territory.pk, p.territory.display_name) for p in grant.territories.all()),
            key=lambda place: place.name,
        ),
    )


def _grants_with_places(**filters):
    return (
        MembershipAppAccess.objects.filter(**filters)
        .exclude(membership__is_owner=True)
        .select_related("membership__user")
        .prefetch_related(
            Prefetch("roles", queryset=MembershipAppRole.objects.select_related("role")),
            Prefetch(
                "territories",
                queryset=MembershipAppTerritory.objects.select_related("territory__organization"),
            ),
            Prefetch(
                "view_territories",
                queryset=MembershipAppViewTerritory.objects.select_related(
                    "territory__organization"
                ),
            ),
        )
        .distinct()
    )


def _by_name(people: list[TerritoryPersonData]) -> list[TerritoryPersonData]:
    return sorted(
        people, key=lambda p: (f"{p.first_name} {p.last_name}".strip() or p.email).lower()
    )


def territory_people(
    organization: Organization,
    territory: Territory,
    app: str,
    viewer: Membership | None = None,
) -> list[TerritoryPersonData]:
    """
    The people placed AT this territory in `app` -- not under it -- by name
    (T3: the People tab is per app). Only people who have joined: an
    invitation sits nowhere (C83). The owner is never listed: they are
    everywhere by rule and placed nowhere. `viewer` is who is looking: each row
    says why they may not remove that person (`why_not`).
    """
    grants = list(
        _grants_with_places(
            app_id=app, membership__organization=organization, territories__territory=territory
        )
    )
    ids = [grant.membership_id for grant in grants]
    held = _held_apps(ids)
    blocked: dict[uuid.UUID, str | None] = {}
    if viewer is not None:
        why_not = why_not_act_on(viewer)
        people = Membership.objects.filter(pk__in=ids).prefetch_related(*GRANTS_PREFETCH)
        blocked = {person.pk: why_not(person) for person in people}
    return _by_name(
        [
            replace(
                _territory_person(grant, territory),
                apps=_app_words(held.get(grant.membership_id, set())),
                why_not=blocked.get(grant.membership_id),
            )
            for grant in grants
        ]
    )


def _held_apps(membership_ids: list[uuid.UUID]) -> dict[uuid.UUID, set[str]]:
    """Each membership's apps, by code -- one query for a whole list."""
    held: dict[uuid.UUID, set[str]] = {}
    for membership_id, held_app in MembershipAppAccess.objects.filter(
        membership_id__in=membership_ids
    ).values_list("membership_id", "app_id"):
        held.setdefault(membership_id, set()).add(held_app)
    return held


def _app_words(codes) -> list[str]:
    """Apps by the names the screens show, in the order the launcher lists them."""
    apps = App.objects.filter(code__in=list(codes)).order_by("display_order")
    return ["Admin panel" if a.code == AppCode.ADMIN else a.name for a in apps]


def territory_candidates(
    organization: Organization,
    territory: Territory,
    viewer: Membership | None = None,
) -> list[TerritoryPersonData]:
    """
    Who Assign users may seat here and give apps to (the owner, 2026-12-22):
    everybody who has joined, never the owner (everywhere by rule), and -- for
    a territory admin -- only the people in their reach (TB1; somebody seated
    nowhere is reached from the organisation only).

    Not for one app any more: placing GIVES the apps. Somebody already here is
    offered while this territory runs an app they do not hold yet (the Admin
    panel apart -- Assign Admin's); anybody else is offered with what the
    screen greys them for: `other_places` (they work elsewhere -- remove them
    there first) and `apps_not_run_here` (apps they hold that do not run here).
    `apps` is everything they hold; `places` where they sit.
    """
    members = list(
        Membership.objects.filter(organization=organization, status=MembershipStatus.ACTIVE)
        .exclude(is_owner=True)
        .select_related("user")
        .prefetch_related(*GRANTS_PREFETCH)
    )
    scope = administers_within(viewer) if viewer is not None else None
    if scope is not None:
        members = [m for m in members if _person_inside(scope, m)]
    running = apps_running_at(territory)
    givable = running - {AppCode.ADMIN}
    people = []
    for person in members:
        grants = list(person.grants.all())
        held = {grant.app_id for grant in grants}
        seats = {
            placed.territory.pk: placed.territory
            for grant in grants
            for placed in grant.territories.all()
        }
        if territory.pk in seats and not (givable - held):
            continue
        user = person.user
        people.append(
            TerritoryPersonData(
                id=person.pk,
                first_name=user.first_name,
                last_name=user.last_name,
                email=user.email,
                role=None,
                other_places=sorted(
                    seat.display_name for pk, seat in seats.items() if pk != territory.pk
                ),
                access_status="active",
                places=sorted(
                    (PlaceData(seat.pk, seat.display_name) for seat in seats.values()),
                    key=lambda place: place.name,
                ),
                apps_not_run_here=_app_words(held - running),
                apps=_app_words(held),
                held_apps=sorted(held),
            )
        )
    return _by_name(people)


# ---------------------------------------------------------------------------
# The position chart (2026-11-27, step 3): ONE PER ORGANISATION since
# 2026-12-17, the Admin panel -> Security & Controls -> Position. Shaped like
# `territory_tree()` / `territory_people()`.
# ---------------------------------------------------------------------------


def app_takes_a_position(app: str) -> bool:
    """
    EVERY APP BUT THE ADMIN PANEL (the owner, 2026-12-17; DMS alone before):
    the Admin panel has no records for a reporting chart to filter.
    """
    return app != AppCode.ADMIN


def position_chart(organization: Organization) -> list[Position]:
    """
    The organisation's whole chart in chart order, the top first, each
    position with `parent_id` (whom it reports to) and `people_count` -- the
    PEOPLE who hold it, in any app (one person in DMS and Accounts counts
    once). Like the territory tree, the screen builds the chart from
    `parent_id`.

    THE TOP IS ALWAYS THERE: `root_for()` makes it on first use (nothing at
    sign-up does), so a new organisation's chart is the organisation alone,
    never empty.
    """
    Position.objects.root_for(organization)
    positions = list(
        Position.objects.of(organization)
        .select_related("organization")
        .annotate(people_count=Count("holders__membership", distinct=True))
        .order_by("path")
    )
    ids_by_path = dict(Position.objects.of(organization).values_list("path", "id"))
    for position in positions:
        parent_path = position.path[: -Position.steplen]
        position.parent_id = ids_by_path.get(parent_path) if parent_path else None
        if position.is_root:
            # THE OWNER HOLDS THE OWNER POSITION, by rule -- no grant row.
            position.people_count = 1
    return positions


# ---------------------------------------------------------------------------
# THE GEOGRAPHY TREE (the owner, 2026-12-22): the organisation's map, shaped
# like the position chart above. A label on territories; nothing filters by it.
# ---------------------------------------------------------------------------


def location_tree(organization: Organization) -> list[Location]:
    """
    The organisation's whole map in tree order, the top first, each location
    with `parent_id` and `territory_count` -- the territories assigned AT it.
    The top is always there (`root_for()` makes it on first use) and reads
    "All locations".
    """
    Location.objects.root_for(organization)
    locations = list(
        Location.objects.of(organization)
        .annotate(territory_count=Count("territories", distinct=True))
        .order_by("path")
    )
    ids_by_path = {location.path: location.pk for location in locations}
    for location in locations:
        parent_path = location.path[: -Location.steplen]
        location.parent_id = ids_by_path.get(parent_path) if parent_path else None
    return locations


def location_territories(organization: Organization, location: Location) -> list[Territory]:
    """
    The territories assigned AT this location (not below it), by name, each
    with `parent_name` -- the territory it sits under, so two branches of one
    name are told apart.
    """
    territories = list(
        Territory.objects.of(organization)
        .filter(location=location)
        .select_related("organization")
        .order_by("name")
    )
    names = dict(Territory.objects.of(organization).values_list("path", "name"))
    root_path = Territory.objects.root_for(organization).path
    for territory in territories:
        parent_path = territory.path[: -Territory.steplen]
        territory.parent_name = (
            organization.name if parent_path == root_path else names.get(parent_path, "")
        )
    return territories


@dataclass(frozen=True)
class PositionChoiceData:
    """A position a form may give (step 5): id, name, and whom it reports to."""

    id: uuid.UUID
    name: str
    reports_to: str


def position_choices(organization: Organization, app: str) -> list[PositionChoiceData]:
    """
    THE POSITIONS A FORM MAY GIVE for `app` (step 5, 2026-11-27): the
    organisation's one chart (2026-12-17) in chart order WITHOUT ITS TOP --
    the Owner position is the owner's alone. Empty for the Admin panel, which
    takes none.
    """
    if not app_takes_a_position(app):
        return []
    names = {p.pk: p.display_name for p in Position.objects.of(organization)}
    ids_by_path = dict(Position.objects.of(organization).values_list("path", "id"))
    return [
        PositionChoiceData(
            id=position.pk,
            name=position.name,
            reports_to=names.get(ids_by_path.get(position.path[: -Position.steplen]), ""),
        )
        for position in Position.objects.of(organization)
        .filter(is_root__isnull=True)
        .order_by("path")
    ]


@dataclass(frozen=True)
class PositionPersonData:
    """
    One person holding a position IN ONE APP -- its People tab (2026-11-27).
    A position is held per app (2026-12-17), so somebody holding it in DMS
    and in Accounts is two rows, each with that app's role.
    """

    id: uuid.UUID
    """Their MEMBERSHIP id -- the same id the Users lists use."""
    first_name: str
    last_name: str
    email: str
    app: str
    """The app they hold it in; "" for the owner, who holds the top in every app."""
    app_name: str
    role: AppRoleData | None
    places: list[str]
    """Where they work in that app, by name."""
    access_status: str


def position_people(organization: Organization, position: Position) -> list[PositionPersonData]:
    """
    The people who hold this position, by name, ONE ROW PER APP they hold it
    in (2026-12-17). Joined people only -- an invitation that gives it is
    counted by Delete, not listed here.

    THE OWNER POSITION'S ONE HOLDER IS THE OWNER (2026-11-27), by rule: they
    have no grant, so they are listed from their membership.
    """
    if position.is_root:
        owner = (
            Membership.objects.filter(organization=organization, is_owner=True)
            .select_related("user")
            .first()
        )
        if owner is None:
            return []
        return [
            PositionPersonData(
                id=owner.pk,
                first_name=owner.user.first_name,
                last_name=owner.user.last_name,
                email=owner.user.email,
                app="",
                app_name="",
                role=AppRoleData(*OWNER_APP_ROLE),
                places=[],
                access_status="active",
            )
        ]
    grants = (
        MembershipAppAccess.objects.filter(
            position=position, membership__organization=organization
        )
        .exclude(membership__is_owner=True)
        .select_related("membership__user", "app")
        .prefetch_related(
            Prefetch("roles", queryset=MembershipAppRole.objects.select_related("role")),
            Prefetch(
                "territories",
                queryset=MembershipAppTerritory.objects.select_related("territory__organization"),
            ),
        )
    )
    people = []
    for grant in grants:
        user = grant.membership.user
        held = next(iter(grant.roles.all()), None)
        people.append(
            PositionPersonData(
                id=grant.membership_id,
                first_name=user.first_name,
                last_name=user.last_name,
                email=user.email,
                app=grant.app_id,
                app_name=grant.app.name,
                role=AppRoleData(held.role.code, held.role.name) if held else None,
                places=sorted(p.territory.display_name for p in grant.territories.all()),
                access_status=str(grant.status),
            )
        )
    people.sort(
        key=lambda p: ((f"{p.first_name} {p.last_name}".strip() or p.email).lower(), p.app_name)
    )
    return people


def _with_parent_ids(organization: Organization, territories: list[Territory]) -> list[Territory]:
    """
    Set `parent_id` on each territory, from its path.

    A box's parent is the box whose path is its own minus the last step --
    that is what a materialised path means. One query for the organisation's
    path-to-id map rather than treebeard's `get_parent()`, which would ask the
    database once per territory.

    FROM THIS ORGANIZATION ONLY. Paths are unique across the whole table, so a
    map built without the filter could not return the wrong parent -- but it
    would read every customer's tree to answer for one.
    """
    ids_by_path = dict(
        Territory.objects.filter(organization=organization).values_list("path", "id")
    )
    for territory in territories:
        parent_path = territory.path[: -Territory.steplen]
        territory.parent_id = ids_by_path.get(parent_path) if parent_path else None
    return territories


# ---------------------------------------------------------------------------
# The Administration users list.
#
# A UNION OF TWO TABLES, which C51 settled and the schema forces. Somebody who
# has not accepted yet may have no account at all, and `Membership.user` cannot
# be null -- so a pending person is an `Invitation` row and nothing else. The
# screen shows both in one list, so this is where they are stitched together.
#
# THE CONSEQUENCE TO REMEMBER: `id` is not one table's primary key. An active
# person's id is a membership id and a pending one's is an invitation id, so
# every write endpoint has to know which it was handed. `status` is what tells
# it, and `find_person()` below is the one place that looks it up.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AppGrantData:
    """One app somebody holds, and the role they hold it with."""

    app: str
    role_code: str
    role_name: str
    # "active" or "disabled" (the app tile's Disable). A pending person's
    # apps are always "active": there is nothing to disable before they join.
    status: str = "active"
    # Their place on the app's chart (step 5, 2026-11-27); None where it has
    # no chart, or before positions were required.
    position_id: uuid.UUID | None = None
    position_name: str | None = None


@dataclass(frozen=True)
class OrgUserData:
    """
    One row of the Administration users list. Mirrors `OrgUser` in
    `shell/admin/api/users.ts`.
    """

    id: uuid.UUID
    first_name: str
    last_name: str
    email: str
    unit_id: uuid.UUID | None
    unit_name: str | None
    role: str
    status: str
    apps: list[AppGrantData]

    created_at: datetime
    """
    When this person was added, and the ONLY thing the list is ordered by.

    Not displayed. It exists so a newly invited person lands at the bottom
    rather than somewhere alphabetical, which is where whoever just invited
    them will look.
    """

    admin_role: AdminRoleData | None
    """
    The Admin panel role they hold, by name (C89) -- what the list and the
    panel CALL them. None for a pending person and for a dealer admin, whose
    administering comes from a DMS role, not the Admin panel.
    """

    administers: str | None
    """
    `"organisation"`, `"dealer"`, or None -- the FACT, not the words (C53).

    "Organisation admin" and "Dealer admin" are copy describing a derived
    state rather than data: the first is the `admin.org_admin` grant at the
    root, the second a role granting `admin.*` held at a dealership. The browser picks the wording,
    the way it already does for every other static label.

    TWO SOURCES, which are the two branches in `_administers()`: standing, or
    a role that grants `admin.*`. C40 keeps them independent, so a dealer admin
    reaches this from the second while their standing stays `member`.
    """

    territory: PlaceData | None = None
    """
    The one territory they work at, in every app (2026-12-16) -- None while
    they are placed nowhere, and for a pending person.
    """

    territory_apps: list[str] = field(default_factory=list)
    """
    The apps that run at their territory, by code -- what Assign applications
    may give them (TA2). Empty while they are placed nowhere: then any app.
    """

    territory_is_root: bool = False
    """
    They work at the organisation itself (TB2): only then may they be given an
    Admin panel role holding anything organisation-only.
    """

    why_not: str | None = None
    """
    Why the viewer may not act on them -- `self`, `peer`, `not_below`, `more_than_you`
    (`why_not_act_on()`) -- or None. What the list and the panel grey by.
    """


def org_users(organization: Organization, viewer: Membership) -> list[OrgUserData]:
    """
    The people in this organization that `viewer` is allowed to see.

    SCOPED FROM THE CALLER'S MEMBERSHIP, never from a parameter. A dealer admin
    sees their own dealership's people and nobody else's; an organization-wide
    admin sees everybody. The frontend fake keyed this off the organisation
    slug because it had no token to read, and said so -- doing that for real
    would be the frontend deciding who may see whom.

    PENDING PEOPLE ARE SCOPED TOO. An invitation sits nowhere (C83), so only
    an organisation-wide viewer sees any; a dealer admin sees none. Forgetting
    the invitations here would be the same leak one table over.
    """
    memberships = (
        Membership.objects.filter(organization=organization)
        .select_related("user")
        .prefetch_related(*GRANTS_PREFETCH)
    )
    invitations = (
        Invitation.objects.filter(organization=organization, accepted_at__isnull=True)
        .select_related("territory__organization")
        .prefetch_related("app_grants__role__permissions", "app_grants__position")
    )

    # BOTH SIDES FROM THE GRANTS (C72 step 2d): the same rule as managing a
    # person, so the list never shows somebody the actions would refuse. The
    # viewer's scope, subtrees included, is worked out ONCE -- not once per row.
    scope = administers_within(viewer)
    if scope is not None:
        # An invitation sits where it was sent to work (TC1), or nowhere.
        invitations = invitations.filter(territory_id__in=scope)
    members = [m for m in memberships if _person_inside(scope, m)]

    running: dict[uuid.UUID, list[str]] = {}
    why_not = why_not_act_on(viewer)
    people = [replace(_membership_row(m, running), why_not=why_not(m)) for m in members] + [
        _invitation_row(i) for i in invitations
    ]

    # Sorted here rather than in the database, because two queries cannot share
    # an ORDER BY.
    #
    # OLDEST FIRST, so somebody just added appears at the BOTTOM. Alphabetical
    # was the obvious choice and is wrong for what this screen is used for: you
    # invite somebody and then look for them, and a name-sorted list drops them
    # at an unpredictable point in the middle. Arrival order means the person
    # you just added is always in the same place -- the end.
    #
    # `created_at` is the tie-breaker's tie-breaker rather than the whole key on
    # its own: two rows written in the same transaction can share a timestamp,
    # so the id keeps the order stable instead of letting it vary between
    # requests.
    return sorted(people, key=lambda p: (p.created_at, str(p.id)))


def _membership_row(
    membership: Membership, running: dict[uuid.UUID, list[str]] | None = None
) -> OrgUserData:
    """`running` caches each territory's apps across one list (one query per territory)."""
    dealership = dealership_of(membership)
    place = next(
        (p.territory for grant in membership.grants.all() for p in grant.territories.all()),
        None,
    )
    if running is None:
        running = {}
    if place is not None and place.pk not in running:
        running[place.pk] = sorted(apps_running_at(place))
    # FROM THE PER-APP GRANTS (C72 step 2b): each grant's app and its role, as
    # `(app_id, role)` pairs -- the same shape `AppAccess` rows gave.
    grants = [
        SimpleNamespace(
            app_id=grant.app_id,
            role=held_role.role,
            status=grant.status,
            position=grant.position,
        )
        for grant in membership.grants.all()
        for held_role in grant.roles.all()
    ]
    return OrgUserData(
        id=membership.id,
        first_name=membership.user.first_name,
        last_name=membership.user.last_name,
        email=membership.user.email,
        # FROM THE GRANTS (C72 step 2d), like `/me`: their one dealership, or
        # None for head office and for somebody placed at several.
        unit_id=dealership.id if dealership else None,
        unit_name=dealership.name if dealership else None,
        role=standing(membership),
        admin_role=admin_role_of(membership),
        # `invited` is not reachable here: C51 put pending people in the other
        # table, and `MembershipStatus.INVITED` went with it.
        status=membership.status,
        # NOT THE ADMINISTRATION GRANT (C72 step 2c). The frontend's edit form
        # sends this list back as `apps`, and `_resolve_grants` refuses
        # Administration there -- it arrives through `role: "admin"` instead.
        # Listing it would make every save of an organisation admin a 4xx.
        apps=[
            _grant(g.app_id, g.role, g.status, g.position)
            for g in grants
            if g.app_id != AppCode.ADMIN
        ],
        created_at=membership.created_at,
        # From ACTIVE grants: a dealer admin whose DMS is disabled administers
        # nothing, since the grant permits nothing.
        administers=_administers(
            membership.is_owner,
            reach(membership) is not None,
            [g.role for g in grants if g.status == GrantStatus.ACTIVE],
            territory_admin=is_territory_admin(membership),
        ),
        territory=PlaceData(place.pk, place.display_name) if place else None,
        territory_apps=running[place.pk] if place else [],
        territory_is_root=bool(place and place.is_root),
    )


def _invitation_row(invitation: Invitation) -> OrgUserData:
    grants = list(invitation.app_grants.all())
    return OrgUserData(
        # AN INVITATION ID, not a membership id. There is no membership yet.
        id=invitation.id,
        first_name=invitation.first_name,
        last_name=invitation.last_name,
        email=invitation.email,
        # A PERSON, NOT YET PLACED OR APPOINTED (C83): no dealership, no
        # standing. The API's `role` word is "member" for them.
        unit_id=None,
        unit_name=None,
        role=MembershipRole.MEMBER,
        admin_role=None,
        status="invited",
        apps=[_grant(g.app_id, g.role, position=g.position) for g in grants],
        created_at=invitation.created_at,
        administers=None,
        # Where they will work once they join (TC1), if the invite said.
        territory=(
            PlaceData(invitation.territory.pk, invitation.territory.display_name)
            if invitation.territory
            else None
        ),
        territory_apps=sorted(apps_running_at(invitation.territory))
        if invitation.territory
        else [],
        territory_is_root=bool(invitation.territory and invitation.territory.is_root),
    )


def _grant(app: str, role, status: str = GrantStatus.ACTIVE, position=None) -> AppGrantData:
    """
    BOTH THE CODE AND THE NAME. The list displays the name and the edit form
    matches on the code; sending only the name made that form compare display
    strings, which it complained about in a comment and which breaks silently
    the first time a role is renamed.
    """
    return AppGrantData(
        app=app,
        role_code=role.code,
        role_name=role.name,
        status=str(status),
        position_id=position.pk if position else None,
        position_name=position.name if position else None,
    )


def _administers(
    is_owner: bool, at_a_dealership: bool, roles: list, *, territory_admin: bool = False
) -> str | None:
    """
    Whether this person administers, and WHERE -- not what they may do there.

    ORDER MATTERS. The owner, and anybody holding ANY Admin panel role, comes
    first: they administer organisation-wide whatever else they hold -- an
    Administration grant always sits at the root, so the second branch could
    never fire for them anyway.

    ANY ADMIN PANEL ROLE, NOT ONLY ORGANISATION ADMIN (C89). Somebody given the
    organisation's own "Application Admin" reaches the whole organisation, and
    does there only what that role permits. What they are CALLED is
    `admin_role_of()`; this is only the reach.

    `roles` are their ACTIVE grants' roles (C72 step 2c). An invitation
    administers nothing (C83) and does not ask.

    `role.administers` is derived from the permissions the role grants (C44),
    so this cannot drift from what the role actually confers. Prefetch
    `role__permissions` before calling it in a loop.
    """
    # TERRITORY ADMINS (TB1): an Admin panel role below the organisation
    # administers their territory and what is ticked for them, not all of it.
    if territory_admin:
        return "territory"
    if is_owner or any(role.app_id == AppCode.ADMIN for role in roles):
        return "organisation"

    if at_a_dealership and any(role.administers for role in roles):
        return "dealer"

    return None


# ---------------------------------------------------------------------------
# What the accept screen is allowed to know (C56).
#
# UNAUTHENTICATED, so everything here is a deliberate disclosure to whoever
# holds the token. The organisation's name has to be shown --- "join an
# organisation" with no name is not something anybody should type a password
# into --- and the address is shown so the holder can tell they were sent
# somebody else's link. Nothing else: not the dealership, not the apps, not
# the role, because none of it helps the person decide and all of it is
# somebody's staffing arrangement.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class InvitationPreview:
    """The accept screen's whole world before anybody types anything."""

    organization_name: str
    organization_slug: str
    email: str
    expires_at: datetime
    is_expired: bool
    is_accepted: bool

    # True when the address already has an account, so the screen asks them to
    # sign in rather than offering a password field (C56). The service refuses
    # the other path anyway; this is what stops the screen asking the wrong
    # question first.
    requires_sign_in: bool

    # Who did the inviting, as a name or an address. Shown because an
    # unexpected link is more plausible with a colleague's name on it than
    # without --- and the holder was meant to receive it.
    invited_by: str


def invitation_preview(token: str) -> InvitationPreview:
    """
    Describe an invitation to the person holding its link.

    IT DOES NOT REFUSE AN EXPIRED OR SPENT ONE. The states are reported so the
    screen can explain them: "ask for a new link" and "sign in instead" are
    different sentences and both are more use than a dead page. Only an unknown
    token is a 404, which is the one case where there is nothing to say.
    """
    try:
        invitation = (
            Invitation.objects.select_related("organization", "invited_by").get(token=token)
        )
    except (Invitation.DoesNotExist, DjangoValidationError, ValueError):
        raise not_found("Invitation") from None

    inviter = invitation.invited_by
    invited_by = ""
    if inviter is not None:
        invited_by = f"{inviter.first_name} {inviter.last_name}".strip() or inviter.email

    return InvitationPreview(
        organization_name=invitation.organization.name,
        organization_slug=invitation.organization.slug,
        email=invitation.email,
        expires_at=invitation.expires_at,
        is_expired=invitation.expires_at <= timezone.now(),
        is_accepted=invitation.accepted_at is not None,
        requires_sign_in=User.objects.filter(email__iexact=invitation.email).exists(),
        invited_by=invited_by,
    )


# --- The organisation's profile (C78) -----------------------------------------


@dataclass(frozen=True)
class OwnerData:
    name: str
    email: str


@dataclass(frozen=True)
class OrganizationProfileData:
    name: str
    slug: str
    created_at: datetime
    is_ready: bool
    owner: OwnerData | None


def organization_profile(organization: Organization) -> OrganizationProfileData:
    """
    What the Admin panel's Organization -> Profile page shows: only what the
    platform already stores (the owner, 2026-11-17 -- nothing editable yet).

    `owner` is None only for an organisation with no owner row, which the
    database's one-owner rule makes a broken record rather than a real state;
    answering None keeps the page up instead of turning it into a 500.
    """
    owner = (
        Membership.objects.filter(organization=organization, is_owner=True)
        .select_related("user")
        .first()
    )
    return OrganizationProfileData(
        name=organization.name,
        slug=organization.slug,
        created_at=organization.created_at,
        is_ready=organization.is_ready,
        owner=_owner_data(owner.user) if owner else None,
    )


def _owner_data(user: User) -> OwnerData:
    # A name if they gave one, otherwise the address: never a blank line.
    full = f"{user.first_name} {user.last_name}".strip()
    return OwnerData(name=full or user.email, email=user.email)


# --- The organisation's applications (C78) ------------------------------------


@dataclass(frozen=True)
class ApplicationData:
    code: str
    name: str
    active: bool
    members: int
    owner: OwnerData | None


def applications_for(organization: Organization) -> list[ApplicationData]:
    """
    Every app the platform sells, as the Admin panel's Applications page lists
    it: whether this organisation subscribes, who owns it, and how many people
    can open it. Administration itself is not an app you buy, so it is not here.

    ACTIVE is an active subscription. A cancelled one is inactive, and its
    leftover grants open nothing (C16), so it counts no members.

    MEMBERS are the people who can open it today: active members holding a
    grant for it, plus the owner, who holds every app by rule (C72) and is
    counted once even if they also hold a grant.

    OWNER is the organisation's owner, on every active app -- the owner's
    choice, 2026-11-17, until apps have owners of their own.

    Three queries whatever the number of apps or people.
    """
    owner_row = (
        Membership.objects.filter(organization=organization, is_owner=True)
        .select_related("user")
        .first()
    )
    active = set(
        AppSubscription.objects.filter(
            organization=organization, status=SubscriptionStatus.ACTIVE
        ).values_list("app_id", flat=True)
    )
    holders: dict[str, set[uuid.UUID]] = {}
    for app_code, membership_id in MembershipAppAccess.objects.filter(
        membership__organization=organization,
        membership__status=MembershipStatus.ACTIVE,
    ).values_list("app_id", "membership_id"):
        holders.setdefault(app_code, set()).add(membership_id)

    result = []
    for app in App.objects.exclude(code=AppCode.ADMIN).order_by("display_order", "code"):
        is_active = app.code in active
        people = set(holders.get(app.code, set()))
        if owner_row is not None:
            people.add(owner_row.pk)
        result.append(
            ApplicationData(
                code=app.code,
                name=app.name,
                active=is_active,
                members=len(people) if is_active else 0,
                owner=_owner_data(owner_row.user) if is_active and owner_row else None,
            )
        )
    return result



@dataclass(frozen=True)
class ApplicationMemberData:
    id: uuid.UUID
    name: str
    email: str
    is_owner: bool
    role: str | None
    places: list[str]


def application_members(
    organization: Organization, app_code: str, viewer: Membership | None = None
) -> list[ApplicationMemberData]:
    """
    The people who can open one app, for its panel on the Applications page
    (C78): exactly the people `applications_for()` counts as its members.

    Active members holding a grant for it, each with the role and the places
    that grant gives them, and the owner -- first, and once -- who holds every
    app by rule (C72) and so may have no grant of their own (`role` None).

    An app that is not subscribed opens for nobody (C16): an empty list.
    Administration, or a code that is not an app, is 404 -- it is not on the
    Applications page, so it has no panel.

    Three queries for the grants (with their roles and places) plus three for
    the app, its subscription and the owner, however many people.
    """
    app = App.objects.exclude(code=AppCode.ADMIN).filter(code=app_code).first()
    if app is None:
        raise not_found("Application")

    subscribed = AppSubscription.objects.filter(
        organization=organization, app=app, status=SubscriptionStatus.ACTIVE
    ).exists()
    if not subscribed:
        return []

    grants = (
        MembershipAppAccess.objects.filter(
            app=app,
            membership__organization=organization,
            membership__status=MembershipStatus.ACTIVE,
        )
        .select_related("membership__user")
        .prefetch_related(
            Prefetch("roles", queryset=MembershipAppRole.objects.select_related("role")),
            Prefetch(
                "territories",
                queryset=MembershipAppTerritory.objects.select_related(
                    "territory__organization"
                ),
            ),
        )
    )

    people: dict[uuid.UUID, ApplicationMemberData] = {}
    for grant in grants:
        membership = grant.membership
        role = next(iter(grant.roles.all()), None)
        people[membership.pk] = ApplicationMemberData(
            id=membership.pk,
            name=_owner_data(membership.user).name,
            email=membership.user.email,
            is_owner=bool(membership.is_owner),
            role=role.role.name if role else None,
            places=sorted(
                placement.territory.display_name for placement in grant.territories.all()
            ),
        )

    owner = (
        Membership.objects.filter(organization=organization, is_owner=True)
        .select_related("user")
        .first()
    )
    if owner is not None and owner.pk not in people:
        people[owner.pk] = ApplicationMemberData(
            id=owner.pk,
            name=_owner_data(owner.user).name,
            email=owner.user.email,
            is_owner=True,
            role=None,
            places=[],
        )

    # A TERRITORY ADMIN SEES ONLY THE MEMBERS IN THEIR REACH (TB1).
    scope = administers_within(viewer) if viewer is not None else None
    if scope is not None:
        inside = {
            m.pk
            for m in Membership.objects.filter(pk__in=list(people)).prefetch_related(
                *GRANTS_PREFETCH
            )
            if _person_inside(scope, m)
        }
        people = {pk: row for pk, row in people.items() if pk in inside}

    return sorted(people.values(), key=lambda person: (not person.is_owner, person.name.lower()))


# --- An app's own Users page (C78 app settings; DMS first) ------------------


@dataclass(frozen=True)
class AppRoleData:
    code: str
    name: str


@dataclass(frozen=True)
class AppPositionData:
    """A place on an app's reporting chart: its id and name (2026-11-27)."""

    id: uuid.UUID
    name: str


@dataclass(frozen=True)
class PlaceData:
    """A territory somebody works at: its id and the name the tree shows."""

    id: uuid.UUID
    name: str


@dataclass(frozen=True)
class AppUserData:
    """
    One row of an app's own Users list (its settings -> Users & Roles -> Users).
    Mirrors `AppUser` in `shared/app-settings/api.ts`.
    """

    id: uuid.UUID
    """A MEMBERSHIP id -- or an INVITATION id for somebody pending (no membership yet)."""

    first_name: str
    last_name: str
    email: str
    is_owner: bool
    role: AppRoleData | None
    """Their role in THIS app. None for the owner, who holds every app by rule (C72)."""

    territories: list[str]
    """Where the grant places them. Empty for the owner (everywhere) and the pending."""

    places: list[PlaceData]
    """The same places with their ids, for Edit's Territory field (2026-11-24)."""

    status: str
    """
    `active`, `inactive` or `pending` -- whether they can open THIS app now.

    INACTIVE IS EITHER SWITCH: their account deactivated in the organisation,
    or their access to this app disabled (the app tile's Disable, C85). Both
    leave them unable to open the app, which is what this list is about.
    """

    access_status: str | None
    """
    Their GRANT for this app, `active` or `disabled` -- what the app's own
    Deactivate / Activate switch (`set_app_status()`). None for the owner and
    the pending, who have nothing to switch. Separate from `status`, which is
    also `inactive` when their whole account is deactivated in the Admin panel.
    """

    created_at: datetime
    """Not displayed: the order, as the Admin panel's Users list (arrival, oldest first)."""

    position: AppPositionData | None = None
    """Their place on this app's chart (step 5); "Owner" for the owner, by rule."""

    can_see: list[PlaceData] = field(default_factory=list)
    """The territories ticked for them in this app (T4), beside their places."""

    below_yours: bool = False
    """Their role is below THE VIEWER's in this app, so theirs to change (2026-12-23)."""

    is_you: bool = False
    """The viewer's own row: only their name is theirs to change."""


APP_USER_ACTIVE = "active"
APP_USER_INACTIVE = "inactive"
APP_USER_PENDING = "pending"


def _position_data(position: Position | None) -> AppPositionData | None:
    return AppPositionData(id=position.pk, name=position.display_name) if position else None


def app_users(
    organization: Organization, app_code: str, viewer: Membership | None = None
) -> list[AppUserData]:
    """
    Everybody who holds one app, for that app's own Users page (the owner,
    2026-11-23): the OWNER FIRST AND ALWAYS -- every app has the owner by
    default -- then the people holding a grant for it, active or not, then the
    invitations that carry one, in the order they arrived.

    UNLIKE `application_members()`, which counts who can open the app now,
    this lists the switched-off and the pending too, each with a `status`, so
    the page's filter has something to filter.

    An app that is not subscribed opens for nobody (C16): an empty list.
    Administration, or a code that is not an app, is 404.

    SCOPED TO THE VIEWER (TC1, the owner 2026-12-16; at the organisation too
    since 2026-12-28): the people inside their reach (`administers_within()`:
    their own territory and what is ticked for them) and the invitations sent to
    work there. The OWNER works at the organisation, so only somebody there (or
    organisation-wide) sees them. Somebody placed nowhere yet is seen by the
    owner and organisation-wide admins alone. Without `viewer`, everybody.
    """
    app = App.objects.exclude(code=AppCode.ADMIN).filter(code=app_code).first()
    if app is None:
        raise not_found("Application")

    subscribed = AppSubscription.objects.filter(
        organization=organization, app=app, status=SubscriptionStatus.ACTIVE
    ).exists()
    if not subscribed:
        return []

    owner = (
        Membership.objects.filter(organization=organization, is_owner=True)
        .select_related("user")
        .first()
    )

    grants = (
        MembershipAppAccess.objects.filter(app=app, membership__organization=organization)
        .exclude(membership__is_owner=True)
        .select_related("membership__user", "position")
        .prefetch_related(
            Prefetch("roles", queryset=MembershipAppRole.objects.select_related("role")),
            Prefetch(
                "territories",
                queryset=MembershipAppTerritory.objects.select_related(
                    "territory__organization"
                ),
            ),
            Prefetch(
                "view_territories",
                queryset=MembershipAppViewTerritory.objects.select_related(
                    "territory__organization"
                ),
            ),
        )
    )
    invitation_grants = InvitationAppGrant.objects.filter(
        app=app,
        invitation__organization=organization,
        invitation__accepted_at__isnull=True,
    ).select_related("invitation__territory__organization", "role", "position")
    scope = administers_within(viewer, app_code) if viewer is not None else None
    if scope is not None:
        inside = {
            m.pk
            for m in Membership.objects.filter(
                organization=organization, grants__app=app
            ).prefetch_related(*GRANTS_PREFETCH)
            if _person_inside(scope, m)
        }
        grants = grants.filter(membership_id__in=inside)
        invitation_grants = invitation_grants.filter(invitation__territory_id__in=scope)

    below = _below(viewer, app_code)
    people: list[AppUserData] = []
    for grant in grants:
        membership = grant.membership
        held = next(iter(grant.roles.all()), None)
        can_open = (
            membership.status == MembershipStatus.ACTIVE and grant.status == GrantStatus.ACTIVE
        )
        people.append(
            AppUserData(
                id=membership.pk,
                first_name=membership.user.first_name,
                last_name=membership.user.last_name,
                email=membership.user.email,
                is_owner=False,
                role=AppRoleData(held.role.code, held.role.name) if held else None,
                territories=sorted(
                    placement.territory.display_name for placement in grant.territories.all()
                ),
                places=sorted(
                    (
                        PlaceData(placement.territory.pk, placement.territory.display_name)
                        for placement in grant.territories.all()
                    ),
                    key=lambda place: place.name,
                ),
                position=_position_data(grant.position),
                status=APP_USER_ACTIVE if can_open else APP_USER_INACTIVE,
                access_status=str(grant.status),
                created_at=membership.created_at,
                can_see=_ticks(grant),
                below_yours=held is None or below(held.role),
                is_you=viewer is not None and membership.pk == viewer.pk,
            )
        )
    for invitation_grant in invitation_grants:
        invitation = invitation_grant.invitation
        people.append(
            AppUserData(
                id=invitation.pk,
                first_name=invitation.first_name,
                last_name=invitation.last_name,
                email=invitation.email,
                is_owner=False,
                role=AppRoleData(invitation_grant.role.code, invitation_grant.role.name),
                # WHERE THEY WILL WORK (TC1), if the invite said; else nowhere
                # (C83) -- placed when they join.
                territories=[invitation.territory.display_name] if invitation.territory else [],
                places=[
                    PlaceData(invitation.territory.pk, invitation.territory.display_name)
                ]
                if invitation.territory
                else [],
                position=_position_data(invitation_grant.position),
                status=APP_USER_PENDING,
                access_status=None,
                created_at=invitation.created_at,
                below_yours=below(invitation_grant.role),
            )
        )

    # Arrival order, the id breaking ties (two rows in one transaction can
    # share a timestamp) -- as `org_users()` does, and for the same reason.
    people.sort(key=lambda person: (person.created_at, str(person.id)))

    if owner is None or (scope is not None and root_id_of(organization) not in scope):
        return people
    owner_row = AppUserData(
        id=owner.pk,
        first_name=owner.user.first_name,
        last_name=owner.user.last_name,
        email=owner.user.email,
        is_owner=True,
        role=None,
        territories=[],
        places=[],
        # The Owner position, by rule (2026-11-27), in every app that takes one.
        position=(
            _position_data(Position.objects.root_for(organization))
            if app_takes_a_position(app.code)
            else None
        ),
        status=APP_USER_ACTIVE,
        access_status=None,
        created_at=owner.created_at,
    )
    return [owner_row, *people]


@dataclass(frozen=True)
class InviteTerritoryData:
    id: uuid.UUID
    name: str
    kind: str
    depth: int


@dataclass(frozen=True)
class InviteTerritoriesData:
    """Where an app's Add User may place somebody (TC1)."""

    required: bool
    """The inviter is narrower than the organisation: they must choose one."""
    territories: list[InviteTerritoryData]


def invite_territories(
    organization: Organization, viewer: Membership, app_code: str
) -> InviteTerritoriesData:
    """
    The territories an app's Add User offers (TC1, the owner 2026-12-16): where
    `app_code` runs, inside the viewer's reach (`administers_within()`), in
    tree order -- the organisation itself among them for somebody working there.
    Only the owner and organisation-wide admins may leave it out; anybody else
    must choose one -- the services' rule, said here so the form can say it too.
    """
    scope = administers_within(viewer, app_code)
    places = territories_running(organization, app_code).order_by("path")
    if scope is not None:
        places = places.filter(pk__in=scope)
    return InviteTerritoriesData(
        required=scope is not None,
        territories=[
            InviteTerritoryData(t.pk, t.display_name, t.kind, t.depth - 1)
            for t in places.select_related("organization")
        ],
    )


# --- R2: DMS ROLES BELONG TO A TERRITORY (the owner, 2026-12-18) -------------
#
# A custom role of a territory app (`TERRITORY_ROLE_APPS`) belongs to one
# territory -- the root for the organisation's own. WHO SEES WHICH: the owner
# every one; anybody else the built-ins, their own territory's roles and the
# organisation's SHARED roles -- never the roles of a territory below them,
# whatever is ticked for them. WHO MAY HOLD WHICH: `role_fits_territory()`.


def root_id_of(organization: Organization) -> uuid.UUID | None:
    """The organisation's root territory's id -- read only, never created here."""
    return (
        Territory.objects.filter(organization=organization, is_root=True)
        .values_list("pk", flat=True)
        .first()
    )


def works_at(membership: Membership) -> uuid.UUID | None:
    """The one territory this person works at, in every app they hold -- or None."""
    return (
        MembershipAppTerritory.objects.filter(app_access__membership=membership)
        .values_list("territory_id", flat=True)
        .first()
    )


def roles_seen_q(viewer: Membership, organization: Organization) -> Q:
    """
    The roles `viewer` may see, as a filter on top of `roles_for_organization()`
    (R2): the owner every one; anybody else every role without a territory
    (built-ins, the other apps' custom roles), the organisation's shared roles
    and their own territory's -- at the organisation that is all of the
    organisation's own. Placed nowhere: no territory's roles at all.
    """
    if viewer.is_owner:
        return Q()
    seen = Q(territory_id__isnull=True) | Q(territory_id=root_id_of(organization), shared=True)
    where = works_at(viewer)
    if where is not None:
        seen |= Q(territory_id=where)
    return seen


def roles_fit_q(territory_id: uuid.UUID | None, root_id: uuid.UUID | None) -> Q:
    """`role_fits_territory()` as a filter: the roles somebody placed at `territory_id` may hold."""
    fits = Q(territory_id__isnull=True) | Q(territory_id=root_id, shared=True)
    if territory_id is not None:
        fits |= Q(territory_id=territory_id)
    return fits


def may_edit_role(viewer: Membership, role: Role) -> bool:
    """
    Edit / Delete Role on one of the organisation's own (R2): the owner any; in
    a territory app only the roles of the territory the viewer works at -- the
    organisation's shared roles are the organisation's to edit; elsewhere any.
    """
    if role.is_built_in:
        return False
    if viewer.is_owner or role.app_id not in TERRITORY_ROLE_APPS:
        return True
    where = works_at(viewer)
    return where is not None and role.territory_id == where


def _territory_names(organization: Organization, roles) -> dict[uuid.UUID, str]:
    """The names of the territories these roles belong to -- one query."""
    ids = {role.territory_id for role in roles} - {None}
    if not ids:
        return {}
    return {
        t.pk: t.display_name
        for t in Territory.objects.of(organization)
        .filter(pk__in=ids)
        .select_related("organization")
    }


@dataclass(frozen=True)
class InvitableRoleData:
    code: str
    name: str
    summary: str
    # R2: whose role it is (None: built-in) and whether the organisation shares
    # it, so a form can narrow the list to the territory it is placing at.
    territory_id: uuid.UUID | None = None
    shared: bool = False
    # Whether THE VIEWER may give it (below their own role, nothing they do not
    # hold; 2026-12-23), and whether it is below theirs -- which says why not.
    grantable: bool = False
    below_yours: bool = False


def _offered(roles, viewer: Membership, app: str) -> list[InvitableRoleData]:
    """An app's own pickers: highest first, each saying whether the viewer may give it."""
    may_give = _may_give(viewer, app)
    below = roles_below(viewer, app)
    return [
        InvitableRoleData(
            code=role.code,
            name=role.name,
            summary=role.summary,
            territory_id=role.territory_id,
            shared=role.shared,
            grantable=may_give(role),
            below_yours=below(role),
        )
        for role in sorted(roles.prefetch_related("permissions"), key=role_rank)
    ]


def invitable_roles(
    organization: Organization,
    app_code: str,
    viewer: Membership,
    territory_id: uuid.UUID | object | None = ...,
) -> list[InvitableRoleData]:
    """
    The roles an app's own Add User may give: that app's roles, built-in or
    this organisation's own (`roles_for_organization`), never another's. DMS
    offers EVERY role (the owner, 2026-11-24: only app roles -- the territory,
    assigned later, says where); an app without territories offers its
    organisation-level ones. The same rule `invite_to_app()` enforces, so the
    picker never offers a role the save would refuse.

    R2: only the roles `viewer` may see; given `territory_id` (None: placed
    nowhere), only those somebody placed there may hold. One they may not give
    is still listed, saying so (`grantable`; the owner, 2026-12-23).
    """
    roles = (
        roles_for_organization(organization.id)
        .filter(app_id=app_code)
        .filter(roles_seen_q(viewer, organization))
        .exclude(code__in=OWNER_ROLE_CODES)  # the owner's alone (2026-12-17)
    )
    if territory_id is not ...:
        roles = roles.filter(roles_fit_q(territory_id, root_id_of(organization)))
    # ONLY APP ROLES (the owner, 2026-11-24): an app that uses territories
    # offers every role -- the territory, assigned later, says where.
    if not App.objects.filter(code=app_code, unit_aware=True).exists():
        roles = roles.filter(level=RoleLevel.ORG)
    return _offered(roles, viewer, app_code)


def roles_for_app_person(
    organization: Organization, app_code: str, person_id, viewer: Membership
) -> list[InvitableRoleData]:
    """
    The roles an app's own Edit may give THIS person (2026-11-24): the app's
    roles at the level where they are placed -- organisation-level for somebody
    at the root or still pending (C83), dealership-level for somebody at a
    dealership. The same rule `change_app_role()` enforces, so the picker never
    offers a role the save would refuse.

    R2: only roles `viewer` may see that fit where the person works (pending:
    the territory they are invited to) -- plus the role they hold now, which
    they keep (`change_app_role()` lets it stand).

    404, like every person lookup, for an id that is not somebody in this
    organisation holding the app -- the owner included, who is not edited here.
    """
    level = None
    where = None
    current = None
    membership = (
        Membership.objects.filter(organization=organization, is_owner__isnull=True)
        .filter(pk=_as_uuid(person_id))
        .first()
        if _as_uuid(person_id)
        else None
    )
    if membership is not None:
        grant = MembershipAppAccess.objects.filter(membership=membership, app_id=app_code).first()
        if grant is not None:
            at_the_root = grant.territories.filter(territory__is_root=True).exists()
            unplaced = not grant.territories.exists()
            level = RoleLevel.ORG if at_the_root or unplaced else RoleLevel.UNIT
            where = works_at(membership)
            current = grant.roles.values_list("role_id", flat=True).first()
    elif _as_uuid(person_id):
        pending = (
            InvitationAppGrant.objects.filter(
                invitation__organization=organization,
                invitation__pk=_as_uuid(person_id),
                invitation__accepted_at__isnull=True,
                app_id=app_code,
            )
            .select_related("invitation")
            .first()
        )
        if pending is not None:
            level = RoleLevel.ORG
            where = pending.invitation.territory_id
            current = pending.role_id
    if level is None:
        raise not_found("User")

    offered = roles_seen_q(viewer, organization) & roles_fit_q(where, root_id_of(organization))
    if current is not None:
        offered |= Q(pk=current)
    roles = (
        roles_for_organization(organization.id)
        .filter(app_id=app_code)
        .filter(offered)
        .exclude(code__in=OWNER_ROLE_CODES)  # the owner's alone (2026-12-17)
    )
    # Every role in an app that uses territories (2026-11-24); else the level.
    if not App.objects.filter(code=app_code, unit_aware=True).exists():
        roles = roles.filter(level=level)
    return _offered(roles, viewer, app_code)


def _as_uuid(value) -> uuid.UUID | None:
    """A UUID, or None for anything that is not one -- which then finds nobody (404)."""
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except ValueError:
        return None


# --- The Admin panel's roles (C78, Admins and Roles -> Roles) ---------------

# The one built-in Administration role (Q60; `permissions/0010`). Services
# reads it from here.
ORGANISATION_ADMIN_ROLE = "admin.org_admin"


def _owners(organization: Organization):
    """The organisation's owner, as a queryset (one row; `is_owner` is unique)."""
    return Membership.objects.filter(organization=organization, is_owner=True)


def _admin_members(organization: Organization):
    """
    Its ORGANISATION ADMINS -- active or deactivated: members holding the
    built-in Organisation admin role, the rule `standing()` reads (C89). NOT
    everybody with an Administration grant: a custom role's holders are
    counted on that role's own row. The owner is never one, as in `standing()`.
    One grant per person per app (`grant_unique_membership_app`), so no person
    comes back twice.
    """
    return _panel_role_holders(organization).filter(
        grants__roles__role__code=ORGANISATION_ADMIN_ROLE
    )


def _panel_role_holders(organization: Organization):
    """
    Everybody but the owner holding ANY Admin panel role -- Organisation admin
    or one of the organisation's own (C89): the Admins tab's people.
    """
    return Membership.objects.filter(
        organization=organization, is_owner__isnull=True, grants__app_id=AppCode.ADMIN
    )


@dataclass(frozen=True)
class PanelRoleData:
    code: str
    name: str
    summary: str
    built_in: bool
    users: int
    modified_by: str | None
    # Whether THE VIEWER may give it in Assign Admin (C89): it grants nothing
    # they do not hold. Never the owner's row -- ownership is not given.
    grantable: bool = False
    # It holds an organisation-only permission (2026-12-16): never given below
    # the organisation. The owner's row and Organization Admin always do.
    organisation_only: bool = False
    # R2 (territory apps' roles): whose role it is -- None for a built-in --
    # and its name; whether the organisation shares it; whether THE VIEWER may
    # edit and delete it (`may_edit_role()`).
    territory_id: uuid.UUID | None = None
    territory_name: str | None = None
    shared: bool = False
    editable: bool = False
    # THE ORDER (the Admin panel's and DMS's roles, 2026-12-23): 1 is the
    # highest, None for the owner's row, which is above every role; whether it is below the viewer's
    # own; and which way the viewer may move it.
    order: int | None = None
    below_yours: bool = False
    can_move_up: bool = False
    can_move_down: bool = False


def admin_panel_roles(
    organization: Organization, viewer: Membership | None = None
) -> list[PanelRoleData]:
    """
    The Admin panel's roles, as its Roles tab lists them (the owner,
    2026-11-18): Organization Owner, Organization Admin, then the
    organisation's own (C88) -- HIGHEST FIRST (the owner, 2026-12-23). App
    roles (DMS's) are not here -- they belong to each app's own settings (C78).

    ORGANIZATION OWNER IS NOT A `Role` ROW. The owner holds everything by rule
    (C72 step 2c), so its row is written here. ORGANIZATION ADMIN IS the
    "Organisation admin" role (Q60); its summary comes from that row.

    USERS COUNTS EVERYONE HOLDING IT (the owner, 2026-11-18): active,
    deactivated and pending -- exactly the people the Users page's "All users"
    filter and the Admins tab show with that role. EACH ROLE COUNTS ITS OWN
    HOLDERS (C89): Organization Admin is the built-in role's, never somebody
    holding a custom one, so nobody is counted twice. Nobody is invited AS an
    admin any more (C83), so pending invitations never count.

    THE SAME PEOPLE THE ADMINS TAB LISTS (`admins_for()`): both count from
    `_owners()` and `_admin_members()`, so the number here and the rows there
    cannot disagree.

    Three queries, however many people.
    """
    owners = _owners(organization).count()
    admin_members = _admin_members(organization).count()
    org_admin = Role.objects.prefetch_related("permissions").get(
        app_id=AppCode.ADMIN, code=ORGANISATION_ADMIN_ROLE
    )
    may_give = _may_give(viewer, AppCode.ADMIN)
    below = _below(viewer, AppCode.ADMIN)

    return [
        PanelRoleData(
            code="owner",
            name=OWNER_ROLE_NAME,
            summary="Every permission, by rule — including the ones no role can give.",
            built_in=True,
            users=owners,
            modified_by=None,
            organisation_only=True,
        ),
        PanelRoleData(
            code=org_admin.code,
            name=ORGANISATION_ADMIN_NAME,
            summary=org_admin.summary,
            built_in=True,
            users=admin_members,
            modified_by=None,
            grantable=may_give(org_admin),
            organisation_only=any(p.organisation_only for p in org_admin.permissions.all()),
            order=1,
            below_yours=below(org_admin),
        ),
        *_custom_panel_roles(organization, may_give, below),
    ]


def _below(viewer: Membership | None, app: str):
    """`roles_below()` for this viewer; False for nobody in particular."""
    return roles_below(viewer, app) if viewer is not None else lambda role: False


def _may_give(viewer: Membership | None, app: str):
    """
    Whether `viewer` may give a role of `app` -- in Assign Admin, or inside DMS:
    BELOW THEIR OWN (the owner, 2026-12-23) and never beyond their own access
    (2026-11-23) -- the owner may give any. The same two rules
    `_assert_may_give_role()` enforces; this only greys the picker. Prefetch
    the roles' `permissions`.
    """
    if viewer is None:
        return lambda role: False
    if viewer.is_owner:
        return lambda role: True
    held = permissions_for(viewer)
    below = roles_below(viewer, app)
    return lambda role: below(role) and {p.code for p in role.permissions.all()} <= held


def _custom_panel_roles(organization: Organization, may_give, below) -> list[PanelRoleData]:
    """
    The organisation's OWN Admin panel roles (the role builder, C72 piece 5),
    after the built-ins, highest first. Users counts the members holding one;
    Modified By is whoever last saved it.
    """
    roles = ordered_own_roles(organization, AppCode.ADMIN)
    if not roles:
        return []

    holders = dict(
        MembershipAppRole.objects.filter(role__in=roles)
        .values("role_id")
        .annotate(n=Count("app_access__membership", distinct=True))
        .values_list("role_id", "n")
    )
    editor_ids = {r.updated_by_user_id or r.created_by_user_id for r in roles} - {None}
    editors = {user.id: _owner_data(user).name for user in User.objects.filter(id__in=editor_ids)}

    return [
        PanelRoleData(
            code=role.code,
            name=role.name,
            summary=role.summary,
            built_in=False,
            users=holders.get(role.id, 0),
            modified_by=editors.get(role.updated_by_user_id or role.created_by_user_id),
            grantable=may_give(role),
            organisation_only=any(p.organisation_only for p in role.permissions.all()),
            editable=below(role),
            order=index + 2,  # Organization Admin is 1
            below_yours=below(role),
            # Past a role that is not below the viewer's own -- theirs -- never.
            can_move_up=below(role) and index > 0 and below(roles[index - 1]),
            can_move_down=below(role) and index < len(roles) - 1,
        )
        for index, role in enumerate(roles)
    ]


def app_roles(organization: Organization, app: str, viewer: Membership) -> list[PanelRoleData]:
    """
    An app's roles as its own settings' Roles list shows them (DMS settings ->
    Roles, 2026-11-28, "like the Admin panel"): the OWNER (a rule, not a role
    row -- they hold every one of the app's permissions), the app's BUILT-IN
    roles (Xpredict's, shared by every organisation, read-only), then THIS
    organisation's own -- HIGHEST FIRST (the owner, 2026-12-23), numbered as
    the viewer sees them.

    USERS COUNTS THIS ORGANISATION'S PEOPLE ONLY -- a built-in role is shared,
    its holders are not: members holding it (any status) and pending
    invitations giving it. Three queries, however many roles.

    R2: only the roles `viewer` may see (`roles_seen_q()`), each with its
    territory, whether it is shared and whether the viewer may edit it.
    """
    roles = sorted(
        roles_for_organization(organization.id)
        .filter(app_id=app)
        .filter(roles_seen_q(viewer, organization))
        .prefetch_related("permissions"),
        key=role_rank,
    )
    may_give = _may_give(viewer, app)
    below = roles_below(viewer, app)
    own = [role for role in roles if not role.is_built_in]
    orders = {
        role.pk: place
        for place, role in enumerate((r for r in roles if r.code not in OWNER_ROLE_CODES), 1)
    }

    def moves(role: Role) -> tuple[bool, bool]:
        """Up and down among the roles the viewer sees, never past their own."""
        if role.is_built_in or not (may_edit_role(viewer, role) and below(role)):
            return False, False
        at = own.index(role)
        return at > 0 and below(own[at - 1]), at < len(own) - 1

    places = _territory_names(organization, roles)
    members = dict(
        MembershipAppRole.objects.filter(
            role__in=roles, app_access__membership__organization=organization
        )
        .values("role_id")
        .annotate(n=Count("app_access__membership", distinct=True))
        .values_list("role_id", "n")
    )
    pending = dict(
        InvitationAppGrant.objects.filter(
            role__in=roles,
            invitation__organization=organization,
            invitation__accepted_at__isnull=True,
        )
        .values("role_id")
        .annotate(n=Count("invitation", distinct=True))
        .values_list("role_id", "n")
    )
    editor_ids = {
        r.updated_by_user_id or r.created_by_user_id for r in roles if not r.is_built_in
    } - {None}
    editors = {user.id: _owner_data(user).name for user in User.objects.filter(id__in=editor_ids)}

    # THE OWNER: the app's real Owner role when it has one (DMS Owner,
    # 2026-12-17, listed with the built-ins below); otherwise the rule, shown
    # as a row of its own.
    by_rule = (
        []
        if any(role.code in OWNER_ROLE_CODES for role in roles)
        else [
            PanelRoleData(
                code="owner",
                name="Owner",
                summary="Every permission, by rule.",
                built_in=True,
                users=1,
                modified_by=None,
            )
        ]
    )
    return [
        *by_rule,
        *(
            PanelRoleData(
                code=role.code,
                name=role.name,
                summary=role.summary,
                built_in=role.is_built_in,
                users=members.get(role.id, 0) + pending.get(role.id, 0),
                modified_by=None
                if role.is_built_in
                else editors.get(role.updated_by_user_id or role.created_by_user_id),
                territory_id=role.territory_id,
                territory_name=places.get(role.territory_id),
                shared=role.shared,
                grantable=role.code not in OWNER_ROLE_CODES and may_give(role),
                editable=may_edit_role(viewer, role) and below(role),
                order=orders.get(role.pk),
                below_yours=role.code not in OWNER_ROLE_CODES and below(role),
                can_move_up=moves(role)[0],
                can_move_down=moves(role)[1],
            )
            for role in roles
        ),
    ]


# --- The role builder (C72 piece 5): Admins and Roles -> Roles -> Add Role ----


@dataclass(frozen=True)
class BuilderActionData:
    code: str
    name: str
    kind: str
    permission: str
    # Only for the whole organisation (2026-12-16): the grid tags it.
    organisation_only: bool = False


@dataclass(frozen=True)
class BuilderRowData:
    code: str
    name: str
    actions: list[BuilderActionData]


@dataclass(frozen=True)
class BuilderModuleData:
    code: str
    name: str
    rows: list[BuilderRowData]


@dataclass(frozen=True)
class BuilderTemplateData:
    code: str
    name: str
    permissions: list[str]


@dataclass(frozen=True)
class RoleBuilderData:
    modules: list[BuilderModuleData]
    templates: list[BuilderTemplateData]


def role_builder(
    organization: Organization, app: str = AppCode.ADMIN, viewer: Membership | None = None
) -> RoleBuilderData:
    """
    What the New Role grid draws (the owner, 2026-11-20, as Zoho's): `app`'s
    section tree -- the Admin panel's, or DMS's for DMS settings -> Roles
    (2026-11-28) -- READ FROM THE TABLES (C79) -- each module a card,
    each leaf a row, each of the leaf's permissions an action (basic ones
    become the fixed columns, special ones "More Permissions"). A new page or
    action appears here with its migration; nothing is typed in twice.

    `templates` are what "Copy permissions from" offers: the built-in
    Organization Admin and the organisation's own Admin panel roles -- never
    another organisation's. With `viewer` (R2, a territory app), only the roles
    they may see.

    Three queries.
    """
    sections = list(
        AppSection.objects.filter(app_id=app).order_by("display_order", "name")
    )
    by_id = {section.id: section for section in sections}
    linked = (
        Permission.objects.filter(app_id=app, section__isnull=False)
        .select_related("action")
        .order_by("action__display_order", "code")
    )
    actions_of: dict[uuid.UUID, list[BuilderActionData]] = {}
    for permission in linked:
        actions_of.setdefault(permission.section_id, []).append(
            BuilderActionData(
                code=permission.action_id,
                name=permission.action.name,
                kind=permission.action.kind,
                permission=permission.code,
                organisation_only=permission.organisation_only,
            )
        )

    def top_of(section):
        while section.parent_id is not None:
            section = by_id[section.parent_id]
        return section

    def walk(parent_id):
        """Leaves under `parent_id`, in menu order, depth first."""
        for section in [s for s in sections if s.parent_id == parent_id]:
            if section.id in actions_of:
                yield section
            yield from walk(section.id)

    modules: dict[uuid.UUID, BuilderModuleData] = {}
    for leaf in walk(None):
        top = top_of(leaf)
        module = modules.setdefault(
            top.id, BuilderModuleData(code=top.code, name=top.name, rows=[])
        )
        module.rows.append(
            BuilderRowData(code=leaf.code, name=leaf.name, actions=actions_of[leaf.id])
        )

    on_tree = {permission.code for permission in linked}
    copyable = roles_for_organization(organization.id).filter(app_id=app)
    if viewer is not None:
        copyable = copyable.filter(roles_seen_q(viewer, organization))
    templates = [
        BuilderTemplateData(
            code=role.code,
            name=ORGANISATION_ADMIN_NAME if role.code == ORGANISATION_ADMIN_ROLE else role.name,
            permissions=sorted(p.code for p in role.permissions.all() if p.code in on_tree),
        )
        for role in copyable.prefetch_related("permissions").order_by(
            "organization_id", "display_order", "created_at"
        )
    ]
    return RoleBuilderData(modules=list(modules.values()), templates=templates)


# --- The Admin panel's admins (C78, Admins and Roles -> Admins) -------------


@dataclass(frozen=True)
class ManagedAppData:
    code: str
    name: str


@dataclass(frozen=True)
class AdminData:
    id: uuid.UUID
    first_name: str
    last_name: str
    email: str
    # "owner", "admin" (Organisation admin) or "custom" (one of the
    # organisation's own Admin panel roles) -- the tab's filter (C89).
    role: str
    # The role itself, by the name the Roles tab gives it.
    admin_role: AdminRoleData
    status: str
    apps_managed: list[ManagedAppData]


def admins_for(
    organization: Organization, viewer: Membership | None = None
) -> list[AdminData]:
    """
    The organisation's admins, as the Admins tab lists them (C78): its owner
    and EVERYBODY HOLDING AN ADMIN PANEL ROLE -- Organisation admin or one of
    the organisation's own (C89) -- active or deactivated, each named by the
    role they hold. Nobody is invited as an admin any more (C83), so there are
    no pending ones. Never a member, never a dealer admin (they administer one
    dealership through a DMS role, not the organisation).

    ITS OWN ENDPOINT, NOT THE USERS LIST (C79: the server checks what the
    screen does). It needs `admin.admin.view`, not `admin.user.view`, and it
    sends only these people and only what the tab and its panel show.

    THE SAME PEOPLE THE ROLES TAB COUNTS: built from `_owners()` and
    `_admin_members()`, like `admin_panel_roles()`.

    `id` is the membership's -- the same id the Users page uses for that
    person. `status` is `active` or `disabled`.

    APPS MANAGED is every app the organisation subscribes to for the owner
    (every app by rule) and an Organisation admin (the whole organisation; C72,
    the owner 2026-11-18) -- and NONE for a custom role's holder (C89), who
    does in the Admin panel only what that role permits and manages no app.
    Sent with the row, so the panel needs no second endpoint -- and no second
    permission.

    THE OWNER FIRST, then in the order people were added, like the Users page.
    A fixed number of queries, however many admins (the grants are prefetched).
    """
    active = set(
        AppSubscription.objects.filter(
            organization=organization, status=SubscriptionStatus.ACTIVE
        ).values_list("app_id", flat=True)
    )
    apps = [
        ManagedAppData(code=app.code, name=app.name)
        for app in App.objects.exclude(code=AppCode.ADMIN)
        .filter(code__in=active)
        .order_by("display_order", "code")
    ]

    def member_row(membership: Membership) -> AdminData:
        held = admin_role_of(membership)
        assert held is not None  # both querysets below hold an Admin panel role
        kind = (
            MembershipRole.OWNER
            if membership.is_owner
            else MembershipRole.ADMIN
            if held.code == ORGANISATION_ADMIN_ROLE
            else "custom"
        )
        return AdminData(
            id=membership.id,
            first_name=membership.user.first_name,
            last_name=membership.user.last_name,
            email=membership.user.email,
            role=kind,
            admin_role=held,
            status=membership.status,
            apps_managed=apps if kind != "custom" else [],
        )

    # A TERRITORY ADMIN SEES ONLY THE ADMINS IN THEIR REACH (TB1): never the
    # owner, who sits everywhere.
    scope = administers_within(viewer) if viewer is not None else None
    owners = (
        [member_row(m) for m in _owners(organization).select_related("user")]
        if scope is None
        else []
    )
    admins = [
        (m.created_at, str(m.id), member_row(m))
        for m in _panel_role_holders(organization)
        .select_related("user")
        .prefetch_related(*GRANTS_PREFETCH)
        if _person_inside(scope, m)
    ]
    return owners + [row for _, _, row in sorted(admins, key=lambda entry: entry[:2])]



# ---------------------------------------------------------------------------
# People who can be given work on, or own, an app's record (Nishanth's
# C-local-4, from `main`; rewritten on grants in the merge, 2026-11-23). `app`
# IS ALWAYS NAMED (2026-12-24): these were DMS's alone, and SMS offered DMS's
# people until its records followed its own grant.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UnitPerson:
    user_id: uuid.UUID
    name: str
    email: str


def place_within(
    *,
    organization: Organization,
    app: str,
    territory_id: uuid.UUID,
    user_id: uuid.UUID,
    seen: frozenset[uuid.UUID] | None = None,
) -> uuid.UUID | None:
    """
    WHERE A TECHNICIAN'S APPOINTMENT IS FILED (the owner, 2026-12-03): the
    place `user_id` holds in `app` at `territory_id` or anywhere under it (open
    territories only) -- the HIGHEST such place, so the most of the chain above
    them sees it. None when they are placed at none of them (the owner counts
    as placed at the root). The same people `people_for_territory(...,
    include_below=True)` offers, `seen` included.
    """
    territory = Territory.objects.of(organization).filter(id=territory_id).first()
    if territory is None:
        return None
    inside = [
        territory,
        *Territory.objects.get_descendants(territory).exclude(status=UnitStatus.DISABLED),
    ]
    inside = [place for place in inside if seen is None or place.pk in seen]
    placed = [
        row.territory
        for row in MembershipAppTerritory.objects.filter(
            app_access__app_id=app,
            app_access__status=GrantStatus.ACTIVE,
            app_access__membership__organization=organization,
            app_access__membership__status=MembershipStatus.ACTIVE,
            app_access__membership__user_id=user_id,
            app_access__membership__user__is_active=True,
            territory__in=inside,
        ).select_related("territory")
    ]
    if placed:
        return min(placed, key=lambda t: (t.depth, t.path)).id
    if territory.is_root and territory in inside and Membership.objects.filter(
        organization=organization,
        user_id=user_id,
        is_owner=True,
        status=MembershipStatus.ACTIVE,
        user__is_active=True,
    ).exists():
        return territory.id
    return None


def people_for_territory(
    *,
    organization: Organization,
    app: str,
    territory_id: uuid.UUID | None,
    include_below: bool = False,
    seen: frozenset[uuid.UUID] | None = None,
) -> list[UnitPerson]:
    """
    Who can be assigned work (a visit, a complaint) on a record filed at
    `territory_id`: the people whose ACTIVE grant for `app` places them exactly
    there. At the ROOT -- the head office (C82 amended) -- that is the
    organisation's own people, and the owner, who holds every app by rule.

    Never both: a dealer's visit is not handed to head-office staff, nor the
    other way round (Nishanth's rule, kept). EXACTLY there, not the subtree: a
    region's record goes to the people placed at that region -- whether it
    should also reach the dealerships under it is an open question in the
    merge plan.

    `main`'s version read `Membership.unit` and `AppAccess`, which this branch
    deleted (C72 step 2d); this reads the grants. A disabled grant opens and
    permits nothing (C85), so it puts nobody in the list. Which ROLE they hold
    is deliberately not a filter (Nishanth's rule, kept).

    `include_below` (service appointments, the owner, 2026-12-03): the
    territory AND EVERYTHING UNDER IT -- a dealer's work order may go to its
    branches' people, a region's to everybody in its dealers -- but never
    upward or sideways. A CLOSED territory below adds nobody (its records are
    read only, C63). The old visits keep "exactly there".

    `seen` (the owner, 2026-12-28): only people working in these territories --
    the ones the person choosing sees in this app, their own and what is ticked
    for them. Work filed where its technician works would otherwise leave their
    sight. None: everywhere.
    """
    if territory_id is None:
        return []
    try:
        territory = (
            Territory.objects.of(organization).filter(id=territory_id).first()
        )
    except (DjangoValidationError, ValueError):
        return []
    if territory is None:
        return []
    places = [territory]
    if include_below:
        places += list(
            Territory.objects.get_descendants(territory).exclude(status=UnitStatus.DISABLED)
        )
    places = [place for place in places if seen is None or place.pk in seen]

    members = [
        grant.membership
        for grant in MembershipAppAccess.objects.filter(
            app_id=app,
            status=GrantStatus.ACTIVE,
            membership__organization=organization,
            membership__status=MembershipStatus.ACTIVE,
            membership__user__is_active=True,
            territories__territory__in=places,
        )
        .distinct()
        .select_related("membership__user")
    ]
    if territory.is_root and territory in places:
        owner = (
            Membership.objects.filter(
                organization=organization,
                is_owner=True,
                status=MembershipStatus.ACTIVE,
                user__is_active=True,
            )
            .select_related("user")
            .first()
        )
        if owner is not None:
            members.append(owner)

    people = {
        m.user_id: UnitPerson(
            user_id=m.user_id,
            name=f"{m.user.first_name} {m.user.last_name}".strip() or m.user.email,
            email=m.user.email,
        )
        for m in members
    }
    return sorted(people.values(), key=lambda p: p.name.lower())


def people_in_app(*, organization: Organization, app: str) -> list[UnitPerson]:
    """
    WHO MAY OWN ONE OF AN APP'S RECORDS (the owner, 2026-12-09, for now): everybody
    whose ACTIVE grant for `app` places them anywhere in the tree (open territories),
    and the owner, who holds every app by rule. By name. No territory rule yet -- the owner
    is to decide who may own what.
    """
    root = Territory.objects.root_for(organization)
    return people_for_territory(
        organization=organization, app=app, territory_id=root.id, include_below=True
    )


def people_seeing_territory(
    *, organization: Organization, app: str, territory_id: uuid.UUID | None
) -> list[UnitPerson]:
    """
    WHO MAY BE RESPONSIBLE FOR A RECORD FILED AT `territory_id` (Scheduled
    Maintenance's owner, the owner, 2026-12-08): the people whose ACTIVE grant
    for `app` places them THERE or has it TICKED (T4: exactly what the territory
    wall lets them see; it must be open) -- and the owner, who sees everything.
    By name.

    The opposite direction from `people_for_territory(include_below=True)`
    (who can be SENT to do the work): this is who can SEE it.
    """
    if territory_id is None:
        return []
    try:
        territory = (
            Territory.objects.of(organization).filter(id=territory_id).first()
        )
    except (DjangoValidationError, ValueError):
        return []
    if territory is None:
        return []
    seeing = MembershipAppAccess.objects.filter(
        app_id=app,
        status=GrantStatus.ACTIVE,
        membership__organization=organization,
    ).filter(Q(territories__territory=territory) | Q(view_territories__territory=territory))
    members = (
        list(
            Membership.objects.filter(
                organization=organization,
                status=MembershipStatus.ACTIVE,
                user__is_active=True,
                grants__in=seeing,
            )
            .distinct()
            .select_related("user")
        )
        if territory.status == UnitStatus.ACTIVE
        else []
    )
    owner = (
        Membership.objects.filter(
            organization=organization,
            is_owner=True,
            status=MembershipStatus.ACTIVE,
            user__is_active=True,
        )
        .select_related("user")
        .first()
    )
    if owner is not None:
        members.append(owner)
    people = {
        m.user_id: UnitPerson(
            user_id=m.user_id,
            name=f"{m.user.first_name} {m.user.last_name}".strip() or m.user.email,
            email=m.user.email,
        )
        for m in members
    }
    return sorted(people.values(), key=lambda p: p.name.lower())
