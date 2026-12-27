"""
Write logic for founding an organization.

One public function per user action, one transaction (CLAUDE.md). Nothing here
is HTTP-aware: `sign_up()` is called by a DRF view today and must stay callable
from a management command, a Celery task and a test.

WHAT THIS DOES NOT DO YET: provision the tenant database. C14's third step is
a Celery task fired on `transaction.on_commit` that creates the database named
by `Organization.db_name` and migrates it. Until that exists, signup leaves an
organization whose `db_name` points at a database that is not there. That is
survivable precisely because `/me` and Administration are control-plane only
--- the first DMS query is what needs the tenant database, and there are no DMS
models yet. It is NOT survivable once there are, so provisioning lands before
Phase 5.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify
from treebeard.exceptions import InvalidMoveToDescendant

from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.exceptions import (
    ActivationCodeExpiredError,
    ActivationCodeInvalidError,
    ActivationCodeSpentError,
    AdministrationNotGrantableError,
    AdminNotJoinedError,
    AdminSitsAtTheRootError,
    AlreadyAnAdminError,
    AlreadyInTerritoryError,
    AlreadyPlacedError,
    AppAlreadyHeldError,
    AppAlreadyRunsHereError,
    AppInUseHereError,
    AppNotRunByParentError,
    AppNotRunningHereError,
    AppNotSubscribedError,
    AppNotYetInUseError,
    AppRunsBelowError,
    AppTakesNoPositionError,
    BuiltInRoleUnchangeableError,
    DealerScopedAppError,
    EmailAlreadyRegisteredError,
    HoldsAppNotRunHereError,
    InvitationAlreadyAcceptedError,
    InvitationExpiredError,
    InvitationNeedsSignInError,
    InvitationTerritoryGoneError,
    InvitationWrongAccountError,
    LocationHasChildrenError,
    LocationHasTerritoriesError,
    LocationIsTheTopError,
    LocationMoveIntoItselfError,
    LocationNameTakenError,
    MoveLosesAppError,
    NotAnAdminError,
    NotAnInvitationError,
    NotUnderTheirTerritoryError,
    OneTerritoryOnlyError,
    OrganisationOnlyRoleError,
    OrganizationNameUnusableError,
    OwnAdminRoleError,
    OwnAppAccessError,
    OwnerHoldsEveryAppError,
    OwnerProtectedError,
    OwnerRoleNotGivenError,
    OwnTerritoryReadOnlyError,
    OwnTicksFromAboveError,
    PeerAdminError,
    PendingPersonCannotBePlacedError,
    PersonEmailTakenError,
    PlacedElsewhereError,
    PositionHasChildrenError,
    PositionHeldError,
    PositionIsTheTopError,
    PositionMoveIntoItselfError,
    PositionNameTakenError,
    RoleBeyondOwnAccessError,
    RoleCannotMoveError,
    RoleHasNoTerritoryError,
    RoleInUseError,
    RoleNameClashAtTargetError,
    RoleNameTakenError,
    RoleNotBelowYoursError,
    RoleNotForThisTerritoryError,
    RoleNotInAppError,
    RoleScopeMismatchError,
    SharedRoleReadOnlyError,
    SignInAddressLockedError,
    TerritoryAlreadyClosedError,
    TerritoryAlreadyOpenError,
    TerritoryCodeTakenError,
    TerritoryGstinRequiredError,
    TerritoryHasChildrenError,
    TerritoryHasNoLocationError,
    TerritoryIsTheOrganisationError,
    TerritoryMoveIntoItselfError,
    TerritoryNameTakenError,
    TerritoryPlacementError,
    TransferToItselfError,
)
from core.organizations.identifiers import extract_pan, is_valid_gstin
from core.organizations.models import (
    ActivationCode,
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
from core.organizations.selectors import (
    ACT_MORE_THAN_YOU,
    ACT_NOT_BELOW,
    ACT_PEER,
    ACT_SELF,
    GRANTS_PREFETCH,
    ORGANISATION_ADMIN_ROLE,
    active_admin_grant,
    admin_panel_role,
    administers_within,
    app_takes_a_position,
    apps_running_at,
    can_manage,
    can_manage_person,
    is_below_own_role,
    is_peer_admin,
    is_territory_admin,
    may_edit_role,
    permissions_for,
    reach,
    role_rank,
    roles_seen_q,
    root_id_of,
    runs_at,
    territories_seen_by,
    why_not_act_on,
    works_at,
)
from core.organizations.tasks import schedule_provisioning
from core.organizations.territory_records import (
    apps_with_records_at,
    count_territory_records,
)
from core.permissions.models import (
    OWNER_ROLE_CODES,
    TERRITORY_ROLE_APPS,
    VIEW_ACTION,
    App,
    AppCode,
    Permission,
    Role,
    RoleLevel,
    RolePermission,
    role_fits_territory,
    roles_for_organization,
)
from shared.exceptions import (
    AuthorizationError,
    ConflictError,
    FieldError,
    InvalidInputError,
    not_found,
)

# The apps no organization is subscribed to: the Admin panel comes with the
# platform and is never sold (C40), and CRM is not built yet.
NOT_SWITCHED_ON_AT_SIGNUP: frozenset[str] = frozenset({AppCode.ADMIN, AppCode.CRM})

# WHAT A NEW ORGANIZATION IS SUBSCRIBED TO: EVERY APP THERE IS (the owner,
# 2026-12-26). It was DMS alone while DMS was the only app; the others were
# switched on by migrations, for the organizations that existed that day, so one
# that signed up afterwards could not open them -- not even its owner. Built from
# `AppCode`, so the next app is on for new organizations without a line here.
#
# It is a parameter rather than a constant inside the function so that the day
# this becomes a sales decision --- different plans buying different apps --- the
# caller decides and this function does not change.
DEFAULT_SUBSCRIBED_APPS: tuple[str, ...] = tuple(
    app for app in AppCode if app not in NOT_SWITCHED_ON_AT_SIGNUP
)

# The role the founding owner is given in each app (C41).
#
# EXPLICIT PER APP, not "the first org-level role we find". DMS has two
# org-level roles --- Fleet viewer reads and Group operations works --- and
# picking by a heuristic would silently hand over whichever happened to sort
# first. C41 names Group operations: they own the place, and downgrading
# themselves is one edit.
#
# AN APP WITH NO ENTRY HERE HAS NO OWNER ROLE YET, so there is no grant to write:
# the owner opens it by rule, from the subscription alone (C72). Give it an entry
# with its own permissions, as DMS and SMS (2026-12-24) have.
OWNER_SEED_ROLE: dict[str, str] = {
    # DMS Owner since 2026-12-17 (Group operations went with the old roles).
    AppCode.DMS: "dms.owner",
    AppCode.SMS: "sms.owner",
    AppCode.CRM: "crm.member",
}

# MySQL caps an identifier at 64 characters (C46). `db_name` is this prefix
# plus the slug, and the prefix is not decorative: the dev grant is on
# `xpredict\_%`, so a database named anything else cannot be created by the
# application at all.
DB_NAME_PREFIX = "xpredict_"
DB_NAME_MAX_LENGTH = 64

SLUG_MAX_LENGTH = 60


@dataclass(frozen=True)
class SignupResult:
    """What signup created, for the caller to serialise or log."""

    user: User
    organization: Organization
    membership: Membership


@transaction.atomic
def sign_up(
    *,
    activation_code: str,
    organization_name: str,
    email: str,
    password: str,
    first_name: str = "",
    last_name: str = "",
    subscribed_apps: tuple[str, ...] = DEFAULT_SUBSCRIBED_APPS,
) -> SignupResult:
    """
    Found an organization and its owner, once, against a single-use code (C14).

    Everything or nothing: the account, the organization, the owner membership,
    the subscriptions, the app grants and the spending of the code are one
    transaction. A partial signup would leave either a code that is spent with
    no organization, or an organization nobody can sign in to.
    """
    email = User.objects.normalize_email(email).lower()

    # Checked before the code is claimed, so a bad email does not burn a code.
    if User.objects.filter(email=email).exists():
        raise EmailAlreadyRegisteredError(context_email=email)

    code = _claim_activation_code(activation_code)

    slug = _derive_unique_slug(organization_name)
    db_name = _derive_db_name(slug)

    user = User.objects.create_user(
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
    )

    organization = Organization.objects.create(
        name=organization_name.strip(),
        slug=slug,
        db_name=db_name,
        # From settings, once, at creation (C46). The ROW is the only source of
        # a tenant host from here on --- nothing reads settings for it again,
        # which is what stops the two drifting.
        db_host=settings.DATABASES["default"]["HOST"],
        db_port=int(settings.DATABASES["default"]["PORT"] or 3306),
    )

    # DMS'S TERRITORY TREE STARTS HERE (C72; per app since 2026-11-24): its
    # root box, kind `organisation`, created with the organisation in the same
    # transaction. Every other app's root is made on first use (`root_for`).
    Territory.objects.root_for(organization)
    # AND ITS POSITION CHART (2026-11-27; one per organisation since
    # 2026-12-17): the top is the Owner position, which the owner about to be
    # made holds by rule.
    Position.objects.root_for(organization)

    membership = Membership.objects.create(
        user=user,
        organization=organization,
        status=MembershipStatus.ACTIVE,
        # Exactly one owner per organization, expressed the MySQL way: True for
        # the owner and NULL for everyone else, unique on (organization,
        # is_owner). Set HERE rather than left to a signal.
        is_owner=True,
        # An owner is organisation-wide by rule (C72): no place to record.
        created_by_user_id=user.id,
    )

    # NO HEAD OFFICE IS MADE HERE (merge with `main`, 2026-11-23): `main`
    # created one per organisation (C-local-4); the ROOT made above is the head
    # office now (C82 amended, the owner).

    for app in subscribed_apps:
        _subscribe_and_grant(organization, membership, app, actor_id=user.id)

    code.spent_at = timezone.now()
    code.organization = organization
    code.save(update_fields=["spent_at", "organization", "updated_at"])

    # AFTER COMMIT, never inside this transaction (C1, C14 step three).
    # `CREATE DATABASE` is DDL that MySQL cannot roll back, so a task that ran
    # inline would leave an orphan database behind if anything below it failed
    # -- and a worker could pick the job up before this row was even visible.
    schedule_provisioning(organization)

    return SignupResult(user=user, organization=organization, membership=membership)


def check_activation_code(raw: str) -> None:
    """
    Would this code be accepted right now? Raises if not, returns nothing.

    READ-ONLY, AND IT PROMISES NOTHING ABOUT LATER. It takes no lock and
    changes nothing, so a code that passes here can still be spent by somebody
    else before the signup form is submitted. That race is real and it is
    fine: it is C14's first step existing to avoid making a customer fill in a
    long form before being told the code is wrong, not a reservation.
    `sign_up()` re-checks under a lock, which is the check that counts.

    It shares `_assert_code_usable` with the claiming path so the three
    failures cannot drift into two different answers for the same code.
    """
    try:
        code = ActivationCode.objects.get(code=raw.strip())
    except ActivationCode.DoesNotExist as exc:
        raise ActivationCodeInvalidError() from exc

    _assert_code_usable(code)


def _claim_activation_code(raw: str) -> ActivationCode:
    """
    Take exclusive hold of an unspent code, or raise saying exactly why.

    `select_for_update` IS LOAD-BEARING, not defensive habit. The unique index
    on `code` does not help here: two simultaneous signups would both read the
    same unspent row, both see `spent_at IS NULL`, and both proceed. The row
    lock makes the second wait and then find it spent.
    """
    try:
        code = ActivationCode.objects.select_for_update().get(code=raw.strip())
    except ActivationCode.DoesNotExist as exc:
        raise ActivationCodeInvalidError() from exc

    _assert_code_usable(code)
    return code


def _assert_code_usable(code: ActivationCode) -> None:
    """
    THREE DISTINCT FAILURES, on purpose (C14). Login is vague because an
    attacker is guessing; this is the opposite --- the code was handed to this
    customer, and "invalid" when they mean "already used" is a support call.
    """
    if code.spent_at is not None:
        raise ActivationCodeSpentError(code_id=str(code.id))

    if code.expires_at is not None and code.expires_at <= timezone.now():
        raise ActivationCodeExpiredError(code_id=str(code.id))


def _derive_unique_slug(organization_name: str) -> str:
    """
    The slug from the name, made unique by suffixing.

    IT IS IN EVERY URL THEY WILL EVER USE (C14 shows it during signup for that
    reason), and the org comes from the path rather than the token (C3), so it
    cannot be changed casually later. A collision suffix is appended rather
    than refusing the name: two real companies may share a name, and telling
    the second one to pick a different one is absurd.
    """
    base = slugify(organization_name)[:SLUG_MAX_LENGTH].strip("-")

    if not base:
        # Names that slugify to nothing: punctuation, or a script slugify does
        # not transliterate. A real case, not a hypothetical, and the honest
        # answer is to ask for something usable rather than invent one.
        raise OrganizationNameUnusableError(
            "That organisation name cannot be turned into a web address. "
            "Please include some letters or numbers.",
            code="organization_name_unslugifiable",
        )

    candidate = base
    suffix = 2
    while Organization.objects.filter(slug=candidate).exists():
        tail = f"-{suffix}"
        candidate = f"{base[: SLUG_MAX_LENGTH - len(tail)]}{tail}"
        suffix += 1

    return candidate


def _derive_db_name(slug: str) -> str:
    """
    The tenant database name for a slug.

    CHECKED ON WRITE, which is the whole point (C46). MySQL caps an identifier
    at 64 characters; discovering that at provisioning time means a Celery task
    failing minutes after a customer finished signing up, by which time the
    organization exists and the code is spent.
    """
    db_name = f"{DB_NAME_PREFIX}{slug.replace('-', '_')}"

    if len(db_name) > DB_NAME_MAX_LENGTH:
        raise OrganizationNameUnusableError(
            "That organisation name is too long. Please use a shorter one.",
            code="organization_name_too_long",
            db_name_length=len(db_name),
        )

    return db_name


def _subscribe_and_grant(
    organization: Organization,
    membership: Membership,
    app: str,
    *,
    actor_id,
) -> None:
    """
    Buy an app for the organization and let the owner into it (C16, C41).

    `AppSubscription` says the organization pays; the grant says where the
    owner sits in it. An app that has no roles yet gets the subscription only.

    C41 REJECTED AN IMPLICIT "OR is_owner" AND C72 REVERSED THAT: since step
    2c the owner holds every permission of every subscribed app by rule
    (`_membership_data`), so the grant written here no longer decides what the
    owner can do. It stays until step 2d retires the old tables, and keeps the
    owner's data shaped like everybody else's in the meantime.
    """
    if app == AppCode.ADMIN:
        # Administration is neither sold nor granted: it comes with the
        # platform and is gated by standing and permissions (C40). Both tables
        # have a check constraint refusing it, so this would be an IntegrityError
        # rather than a quiet mistake --- but failing here says why.
        raise ValueError(
            "Administration is not subscribable or grantable (C40). "
            "The owner holds it by rule, through is_owner (C72)."
        )

    AppSubscription.objects.create(
        organization=organization, app_id=app, created_by_user_id=actor_id
    )

    role_code = OWNER_SEED_ROLE.get(app)
    if role_code is None:
        return

    role = Role.objects.get(app=app, code=role_code)
    # THE GRANT ONLY (C72 step 2d-2) -- no `AppAccess` row. The owner is
    # organisation-wide, so they are placed at the organisation's root.
    grant_app_access(
        membership=membership,
        app=app,
        role=role,
        territories=[Territory.objects.root_for(organization)],
        actor_id=actor_id,
    )


# ---------------------------------------------------------------------------
# Dealerships.
#
# ORGANIZATION-LEVEL, ON PURPOSE (C3, C23). The organization creates and edits
# its dealerships; each dealership then manages its own people. That is why
# `admin.dealer.*` is held by org standing alone and the DMS System
# administrator role does not grant it -- a dealer admin running one branch
# cannot invent another.
#
# NO CLOSE OR REOPEN HERE, and that is C52 rather than an omission. What
# closing a dealership does to its people and its records is Q21 and is
# unanswered; the endpoints are already named `/close` and `/reopen` on the
# assumption that it is a transition with rules, and writing them now would
# settle Q21 by default. `status` is therefore read-only through the API and
# every dealership created here is active.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# The territory tree (C72 piece 1).
#
# THE ORGANISATION IS THE ROOT (the owner, 2026-11-06). Every organisation has
# one root box of kind `organisation` (`Territory.objects.root_for`), and every
# other territory sits under it. A `parent_id` of None means "directly under
# the organisation", which is the root.
#
# WHAT MAY SIT UNDER WHAT, in one place. Every write that places a territory --
# creating one, moving one -- asks `assert_placement_allowed`, so the rule
# cannot be honoured by one door and forgotten by another.
#
# The owner's tree from C72, WITHOUT REGIONS since 2026-12-22 (the map is the
# geography tree's, Q152; every other rule held as it was): a dealer sits under
# the organisation; a branch only inside a dealer; a warehouse under the
# organisation, a dealer or a branch. No dealer inside a dealer until Q57 says
# sub-dealers exist. Nothing is ever placed AS an organisation: there is one,
# and sign-up made it.
# ---------------------------------------------------------------------------

_ALLOWED_PARENTS: dict[str, frozenset[str]] = {
    TerritoryKind.ORGANISATION: frozenset(),
    TerritoryKind.DEALER: frozenset({TerritoryKind.ORGANISATION}),
    TerritoryKind.BRANCH: frozenset({TerritoryKind.DEALER}),
    TerritoryKind.WAREHOUSE: frozenset(
        {
            TerritoryKind.ORGANISATION,
            TerritoryKind.DEALER,
            TerritoryKind.BRANCH,
        }
    ),
}


# ---------------------------------------------------------------------------
# TERRITORY MANAGEMENT FOR A TERRITORY ADMIN (TB1, the owner 2026-12-16): they
# see their own territory and what is ticked for them; they change only what
# is ticked, never their own territory (it defines their power); what they add
# is ticked for them at once. Everybody else who may open the screen: the
# whole tree. Not seen = 404 (C49's rule); seen but their own = 403.
# ---------------------------------------------------------------------------


def assert_sees_territory(actor: Membership | None, territory: Territory) -> None:
    """The territory is one this actor may see in Territory Management, or 404."""
    if actor is None:
        return
    seen = territories_seen_by(actor)
    if seen is not None and territory.pk not in seen:
        raise not_found("Territory")


def assert_changes_territory(actor: Membership | None, territory: Territory) -> None:
    """Seen (else 404), and not the territory admin's own (else 403)."""
    assert_sees_territory(actor, territory)
    if actor is not None and is_territory_admin(actor):
        own = person_territory(actor)
        if own is not None and own.pk == territory.pk:
            raise OwnTerritoryReadOnlyError(territory_id=str(territory.pk))


def _tick_for_its_maker(actor: Membership | None, territory: Territory) -> None:
    """What a territory admin adds is ticked for them at once (the owner, 2026-12-16)."""
    if actor is None or not is_territory_admin(actor):
        return
    admin = active_admin_grant(actor)
    if admin is not None:
        MembershipAppViewTerritory.objects.get_or_create(
            app_access=admin, territory=territory, defaults={"created_by_user_id": actor.user_id}
        )


def _assert_ticks_within_reach(actor: Membership, territory_ids) -> None:
    """A territory admin ticks for others only what they themselves see (TB1)."""
    seen = territories_seen_by(actor)
    if seen is None:
        return
    for territory_id in territory_ids:
        if uuid.UUID(str(territory_id)) not in seen:
            raise not_found("Territory")


def assert_placement_allowed(kind: str, parent: Territory) -> None:
    """
    Refuse a territory of this kind under this parent (C72). 409. A kind that
    does not exist -- "region" since 2026-12-22 -- is bad input (422), never a
    KeyError.
    """
    if kind not in _ALLOWED_PARENTS:
        raise InvalidInputError(
            field_errors=[
                FieldError(field="kind", code="invalid", detail="No territory is of that kind.")
            ]
        )
    if parent.kind not in _ALLOWED_PARENTS[kind]:
        raise TerritoryPlacementError


def _resolve_parent(organization: Organization, parent_id: uuid.UUID | None) -> Territory:
    """
    The parent territory -- the organisation's root when `parent_id` is None.

    FILTERED BY ORGANIZATION, and another organization's territory is a 404,
    not a placement error: a box the caller cannot see must look like one that
    does not exist. Paths are unique across the whole table, so without this
    filter a guessed UUID would graft one customer's dealership into another
    customer's tree.
    """
    if parent_id is None:
        return Territory.objects.root_for(organization)
    try:
        # DMS'S TREE: territories are drawn in DMS only (C82); a box in another
        # app's tree is "no such territory" here, the same 404.
        return Territory.objects.get(id=parent_id, organization=organization)
    except (Territory.DoesNotExist, DjangoValidationError, ValueError):
        raise not_found("Territory") from None


def _assert_not_the_root(territory: Territory) -> None:
    """
    The root IS the organisation: it is renamed by renaming the organisation,
    it has nowhere to move to, and nothing may be moved into its place.
    """
    if territory.is_root:
        raise TerritoryIsTheOrganisationError


def _add_territory(organization: Organization, parent: Territory, fields: dict) -> Territory:
    """
    Insert a territory under its parent. The caller has checked the rules.

    `add_child` locks the parent row first, so two territories added under one
    parent at once queue rather than computing the same path. Under the root,
    that serialises one organisation's own additions -- and no other
    organisation's, since each has its own root.
    """
    return Territory.objects.add_child(parent, {"organization": organization, **fields})


def _assert_territory_name_free(
    organization: Organization, name: str, excluding: uuid.UUID | None = None
) -> None:
    existing = Territory.objects.of(organization).filter(name=name)
    if excluding is not None:
        existing = existing.exclude(pk=excluding)
    if existing.exists():
        raise TerritoryNameTakenError


@transaction.atomic
def move_territory(*, territory: Territory, parent_id: uuid.UUID | None) -> Territory:
    """
    Put a territory -- and everything under it -- somewhere else in the tree.

    `parent_id` None moves it directly under the organisation. This is how the
    dealerships that existed before regions get organised: every one of them
    sits directly under the organisation (`organizations/0014`).

    EVERYTHING UNDER IT MOVES TOO, and nothing under it needs checking: the
    rules depend only on a box and its own parent, and those pairs do not
    change in a move. Only the moved box's new parent is checked.

    IDS DO NOT CHANGE, ONLY PATHS. Every tenant record and every membership
    points at a territory by id, so moving a dealership into a region moves
    nothing else.

    A TICK FOLLOWS THE RULE, NOT THE BOX (the owner, 2026-12-15): "Can see
    records of" is only ever under somebody's own territory, so a box moved out
    from under their place is no longer seen by them -- its tick goes.
    """
    _assert_not_the_root(territory)
    parent = _resolve_parent(territory.organization, parent_id)
    assert_placement_allowed(territory.kind, parent)

    if parent.pk == territory.pk or parent.path.startswith(territory.path):
        raise TerritoryMoveIntoItselfError

    # A TERRITORY'S APPS ARE AMONG ITS PARENT'S (T3): only the moved box's own
    # apps need checking -- everything under it already runs only what it does.
    missing = apps_running_at(territory) - apps_running_at(parent)
    if missing:
        names = _app_names_of(missing)
        raise MoveLosesAppError(
            f"{parent.display_name} does not run {names}, which {territory.name} runs. "
            f"Assign it to {parent.display_name} first, or remove it from "
            f"{territory.name}.",
            territory_id=str(territory.pk),
            parent_id=str(parent.pk),
        )

    try:
        Territory.objects.move(territory, parent, "last-child")
    except InvalidMoveToDescendant:
        raise TerritoryMoveIntoItselfError from None

    moved = Territory.objects.get(pk=territory.pk)
    drop_ticks_outside_their_territory(
        Territory.objects.of(moved.organization).filter(path__startswith=moved.path)
    )
    return moved


def drop_ticks_outside_their_territory(territories) -> int:
    """
    Delete every "Can see records of" tick on these territories that is not
    UNDER its holder's own territory in that app (the owner, 2026-12-15) --
    beside it, above it, or held by somebody placed nowhere. Answers how many
    went. `organizations/0037` ran the same rule once over every tick.
    """
    stale = [
        view.pk
        for view in MembershipAppViewTerritory.objects.filter(territory__in=territories)
        .select_related("territory")
        .prefetch_related("app_access__territories__territory")
        if not any(
            view.territory.path.startswith(place.territory.path)
            for place in view.app_access.territories.all()
        )
    ]
    MembershipAppViewTerritory.objects.filter(pk__in=stale).delete()
    return len(stale)


# ---------------------------------------------------------------------------
# DMS settings -> Territory Management (the owner, 2026-11-24).
#
# ONE DOOR FOR EVERY KIND, with every detail. C82 amended: any territory may
# carry a code, GSTIN, PAN, contact and address, and an Active / Closed status
# -- what only a dealership had. The ONLY door since the Admin panel's Dealers
# screen went (2026-11-25, Q79).
#
# The same rules as those doors, from the same helpers: placement by
# `assert_placement_allowed`, one name and one code per DMS tree, the PAN
# derived from the GSTIN when none is given, and a dealer needs its GSTIN.
# ---------------------------------------------------------------------------


def _assert_territory_code_free(
    organization: Organization, code: str | None, excluding: uuid.UUID | None = None
) -> None:
    # Optional, so only a GIVEN code can collide; any number may have none.
    if not code:
        return
    existing = Territory.objects.of(organization).filter(code=code)
    if excluding is not None:
        existing = existing.exclude(pk=excluding)
    if existing.exists():
        raise TerritoryCodeTakenError


def _assert_gstin_if_dealer(kind: str, gstin: str) -> None:
    """A dealer needs its GSTIN, as it always has; the other kinds need not (422)."""
    if kind == TerritoryKind.DEALER and not gstin:
        raise TerritoryGstinRequiredError


@transaction.atomic
def add_territory(
    *,
    organization: Organization,
    kind: str,
    name: str,
    parent_id: uuid.UUID | None = None,
    code: str | None = None,
    gstin: str = "",
    pan: str = "",
    contact_person: str = "",
    email: str = "",
    phone: str = "",
    city: str = "",
    state: str = "",
    postal_code: str = "",
    apps: list[str] | None = None,
    actor: Membership | None = None,
) -> Territory:
    """
    New Territory: a dealer, branch or warehouse in the tree, under
    a parent its kind may sit in (`parent_id` None = the organisation).

    `actor` (TB1): a territory admin adds only under a territory they see, and
    what they add is ticked for them at once.

    `apps`: the apps it runs from the start (T3), each one its parent runs;
    none given, it runs none until they are switched on.

    KEYWORD-ONLY: most arguments are strings,
    and a positional call that swapped city and state would be silently wrong.
    """
    parent = _resolve_parent(organization, parent_id)
    assert_sees_territory(actor, parent)
    assert_placement_allowed(kind, parent)
    _assert_territory_name_free(organization, name)
    _assert_territory_code_free(organization, code)
    _assert_gstin_if_dealer(kind, gstin)
    wanted = list(dict.fromkeys(apps or []))
    if wanted:
        # A new territory has no location yet (it is assigned one in
        # Geography), so it starts running nothing (the owner, 2026-12-22).
        raise TerritoryHasNoLocationError(territory=(name or "").strip() or "A new territory")
    _assert_parent_runs(parent, wanted)

    territory = _add_territory(
        organization,
        parent,
        {
            "kind": kind,
            "name": name,
            # NULL, never "": MySQL's unique index treats NULLs as distinct.
            "code": code or None,
            "gstin": gstin,
            "pan": pan or extract_pan(gstin),
            "contact_person": contact_person,
            "email": email,
            "phone": phone,
            "city": city,
            "state": state,
            "postal_code": postal_code,
        },
    )
    for app in wanted:
        TerritoryApp.objects.get_or_create(territory=territory, app_id=app)
    _tick_for_its_maker(actor, territory)
    return territory


@transaction.atomic
def update_territory(*, territory: Territory, **fields: str | None) -> Territory:
    """
    Edit a territory's details: name, code, GSTIN, PAN, contact and address.

    NOT ITS KIND, PLACE OR STATUS: the payload carries none of them. A kind
    never changes (what may sit under it depends on it); moving is its own act
    (`move_territory`, a later step on this screen); closing is its own
    endpoint. NOT THE ROOT: it is the organisation, named by the organisation.

    The PAN comes back from the GSTIN when it is cleared (a field that cannot
    return to its default would be a one-way door).
    """
    _assert_not_the_root(territory)

    name = fields.get("name")
    if name is not None:
        _assert_territory_name_free(territory.organization, name, excluding=territory.pk)
    if "code" in fields:
        _assert_territory_code_free(territory.organization, fields["code"], excluding=territory.pk)

    gstin = fields.get("gstin", territory.gstin) or ""
    _assert_gstin_if_dealer(territory.kind, gstin)
    if not fields.get("pan"):
        fields["pan"] = extract_pan(gstin)

    for field, value in fields.items():
        setattr(territory, field, (value or None) if field == "code" else value)

    territory.save()
    return territory


@transaction.atomic
def set_root_code(*, territory: Territory, code: str) -> Territory:
    """
    The ORGANISATION's code in DMS's tree (2026-11-26): the one thing about
    its box that may change -- it is named by the organisation and never
    moves. Records filed at the organisation are numbered with it
    (ENQ/HO/26-27/0001), so it is set once, like any territory's code, and is
    unique in the tree.
    """
    if not territory.is_root:
        raise ValueError("set_root_code() is for the organisation's box; use edit_territory().")
    _assert_territory_code_free(territory.organization, code, excluding=territory.pk)
    territory.code = code
    territory.save(update_fields=["code", "updated_at"])
    return territory


@transaction.atomic
def set_territory_gstin(*, territory: Territory, gstin: str) -> Territory:
    """
    GIVE A TERRITORY ITS GSTIN WHEN AN INVOICE NEEDS ONE (the owner,
    2026-11-30): issuing a tax invoice at a territory with no GSTIN asks the
    person issuing for it and saves it here, so the next invoice does not ask
    again. Any territory, the organisation's box included (`update_territory`
    refuses the root). Only ever FILLS a blank one -- changing a GSTIN a
    territory already has stays the territory's Edit, owner only.

    The PAN comes from the GSTIN when the territory has none, as on Edit.
    """
    gstin = (gstin or "").strip().upper()
    if not is_valid_gstin(gstin):
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="seller_gstin",
                    code="invalid_gstin",
                    detail="That is not a valid GSTIN. Check it against the registration "
                    "certificate.",
                )
            ]
        )
    if territory.gstin and territory.gstin != gstin:
        raise ConflictError(
            code="territory_has_gstin",
            message="This territory already has a GSTIN. Change it in DMS settings → "
            "Territory Management.",
        )
    territory.gstin = gstin
    if not territory.pan:
        territory.pan = extract_pan(gstin)
    territory.save(update_fields=["gstin", "pan", "updated_at"])
    return territory


_PARENT_UNCHANGED = object()


@transaction.atomic
def edit_territory(
    *,
    territory: Territory,
    parent_id: uuid.UUID | object | None = _PARENT_UNCHANGED,
    **fields: str | None,
) -> Territory:
    """
    Territory Management's Edit (the owner, 2026-11-24: "don't need a separate
    move, we do that in Edit"): its details AND its PARENT TERRITORY, in one
    save. A new parent moves it and everything under it (`move_territory()`,
    every placement rule); people keep their places and records their
    territory -- only who sees them changes, with the tree.

    DETAILS FIRST, THEN THE MOVE: `update_territory()` saves the whole row it
    was given, so it goes before the paths change. (Measured: the other order
    also works today, because the tree manager's move updates the box it is
    handed -- the order is the safe one, not a fix.) One transaction: a refused
    move saves nothing at all.

    `parent_id` None is the organisation; left out, the parent stays.
    """
    update_territory(territory=territory, **fields)
    if parent_id is not _PARENT_UNCHANGED:
        current = Territory.objects.filter(
            organization=territory.organization,
            path=territory.path[: -Territory.steplen],
        ).first()
        wanted = parent_id
        if wanted is None:
            wanted = Territory.objects.root_for(territory.organization).pk
        if current is None or current.pk != wanted:
            move_territory(territory=territory, parent_id=parent_id)
    return Territory.objects.get(pk=territory.pk)


@transaction.atomic
def close_territory(*, territory: Territory) -> Territory:
    """
    Close a territory, of any kind (C63, which was a dealership's; C82
    amended gives every territory a status).

    ONE COLUMN ON ONE ROW: nothing is written to people or
    records, so reopening restores exactly what was there. Somebody all of
    whose places are closed is shut out (`is_shut_out_by_closure`).

    WHAT IS UNDER IT STAYS OPEN. Closing North does not close Delhi Motors in
    it: each box has its own status, and the tree shows which are closed.
    NOT THE ROOT: closing the organisation is not this.
    """
    _assert_not_the_root(territory)
    if territory.status == UnitStatus.DISABLED:
        raise TerritoryAlreadyClosedError

    territory.status = UnitStatus.DISABLED
    territory.save(update_fields=["status", "updated_at"])
    return territory


@transaction.atomic
def reopen_territory(*, territory: Territory) -> Territory:
    """Open a closed territory again -- symmetrical, because closing touched nothing else."""
    _assert_not_the_root(territory)
    if territory.status == UnitStatus.ACTIVE:
        raise TerritoryAlreadyOpenError

    territory.status = UnitStatus.ACTIVE
    territory.save(update_fields=["status", "updated_at"])
    return territory


# ---------------------------------------------------------------------------
# DELETING A TERRITORY (the owner, 2026-11-24; C82 amended). Before it goes,
# everything at it goes somewhere else: its DMS RECORDS are transferred (the
# tenant database -- `core/organizations/territory_records.py`, the view runs it
# first) and its PEOPLE move to the same territory (here). Refused while it has
# territories under it, and never the organisation.
#
# CHECKED BEFORE ANYTHING MOVES: `check_territory_deletion()` runs first, so a
# delete the control plane would refuse never transfers a single record. The
# two databases cannot share one transaction; records first, then people and
# the box, so a failure part-way leaves records at the target -- never lost.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# APPS PER TERRITORY (T3, the manager's review, the owner 2026-12-12): each
# territory runs the apps switched on there, on its own; the organisation runs
# every app it subscribes to. A territory's apps are always among its
# parent's, so switching on asks the parent and switching off asks what is
# below -- and what is still here (people, records), with the counts.
# ---------------------------------------------------------------------------


def _app_names_of(codes) -> str:
    """'DMS and CRM' -- the apps a refusal names, by name, in a stable order."""
    return _app_names(list(App.objects.filter(code__in=list(codes)).order_by("name")))


def _counted(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def _parent_of(territory: Territory) -> Territory:
    return Territory.objects.get(
        organization_id=territory.organization_id,
        path=territory.path[: -Territory.steplen],
    )


def _assert_parent_runs(parent: Territory, apps: list[str]) -> None:
    """Every app in `apps` runs at `parent`, or refuse naming the ones it does not."""
    missing = set(apps) - apps_running_at(parent)
    if not missing:
        return
    names = _app_names_of(missing) or ", ".join(sorted(missing))
    if parent.is_root:
        raise AppNotRunByParentError(
            f"The organisation does not subscribe to {names}.", apps=sorted(missing)
        )
    raise AppNotRunByParentError(
        f"{parent.display_name} does not run {names}. Assign it there first.",
        apps=sorted(missing),
    )


@transaction.atomic
def switch_on_app(*, territory: Territory, app: str, actor_id: uuid.UUID | None = None) -> None:
    """
    `app` runs at this territory from now on -- one of its parent's apps. Not
    the organisation (it runs every subscribed app by rule). The Admin panel
    too, since territory admins (the owner, 2026-12-16).

    LOCKS THE PARENT, as switching off at the parent locks it: a branch cannot
    switch an app on while its dealer is switching it off.
    """
    _assert_not_the_root(territory)
    if not App.objects.filter(code=app).exists():
        raise not_found("App")
    assert_has_location(territory)
    parent = Territory.objects.select_for_update().get(pk=_parent_of(territory).pk)
    if TerritoryApp.objects.filter(territory=territory, app_id=app).exists():
        raise AppAlreadyRunsHereError
    _assert_parent_runs(parent, [app])
    TerritoryApp.objects.create(territory=territory, app_id=app, created_by_user_id=actor_id)


@transaction.atomic
def switch_off_app(*, territory: Territory, app: str) -> None:
    """
    `app` no longer runs here. REFUSED, naming what is in the way, while a
    territory directly below still runs it (each one runs only its parent's
    apps, so the children are enough), while anybody is placed here in it, or
    while its records are filed here (the organisation's own database -- the
    request has bound it).

    LOCKS THIS TERRITORY first: a child switching the app on, and somebody
    being placed here in it, both wait for it.
    """
    _assert_not_the_root(territory)
    Territory.objects.select_for_update().filter(pk=territory.pk).first()
    switch = TerritoryApp.objects.filter(territory=territory, app_id=app).first()
    if switch is None:
        raise not_found("App")
    name = _app_names_of([app])

    below = list(
        Territory.objects.filter(
            organization_id=territory.organization_id,
            path__startswith=territory.path,
            depth=territory.depth + 1,
            apps__app_id=app,
        )
        .order_by("name")
        .values_list("name", flat=True)
    )
    if below:
        raise AppRunsBelowError(
            f"{', '.join(below)} "
            f"{'still runs' if len(below) == 1 else 'still run'} {name}. "
            "Remove it from there first.",
            territory_id=str(territory.pk),
        )

    people = (
        MembershipAppAccess.objects.filter(app_id=app, territories__territory=territory)
        .distinct()
        .count()
    )
    records = count_territory_records(territory.pk, app=app)
    if people or records:
        raise AppInUseHereError(
            f"{name} is still in use at {territory.name}: "
            f"{_counted(people, 'person', 'people')} placed here in it and "
            f"{_counted(records, 'record', 'records')} filed here. Move them first.",
            territory_id=str(territory.pk),
            people=people,
            records=records,
        )
    # NOBODY SEES IT THERE IN THAT APP ANY MORE (T4): a tick is only ever where
    # the app runs. Nothing is lost -- no record of the app is filed here (the
    # count above), so the ticks showed nothing.
    MembershipAppViewTerritory.objects.filter(
        territory=territory, app_access__app_id=app
    ).delete()
    switch.delete()


def territories_under(territory: Territory) -> int:
    """How many territories sit directly under this one (a path query, not the per-box API)."""
    return Territory.objects.filter(
        organization_id=territory.organization_id,
        path__startswith=territory.path,
        depth=territory.depth + 1,
    ).count()


def _people_at(territory: Territory):
    """Every grant placed AT this territory, in any app (one tree since T2)."""
    return (
        MembershipAppAccess.objects.filter(territories__territory=territory)
        .select_related("membership__user")
        .distinct()
    )


def check_territory_deletion(
    *, territory: Territory, transfer_to_id: uuid.UUID, actor: Membership | None = None
) -> Territory:
    """
    May this territory be deleted, its records and people going to
    `transfer_to_id`? Answers the target, or refuses -- writing nothing.
    """
    _assert_not_the_root(territory)
    if territories_under(territory):
        raise TerritoryHasChildrenError
    try:
        target = Territory.objects.of(territory.organization).get(
            pk=transfer_to_id
        )
    except (Territory.DoesNotExist, DjangoValidationError, ValueError):
        raise not_found("Territory") from None
    if target.pk == territory.pk:
        raise TransferToItselfError
    # A territory admin transfers only to a territory they see (TB1).
    assert_sees_territory(actor, target)
    _assert_roles_can_move(territory, target)

    # APPS PER TERRITORY (T3), before anything moves: its people go to the
    # target in their apps, and its records in theirs -- each app must run
    # there. Checked whole, so nothing moves while anything would be refused.
    needed = apps_in_use_at(territory)
    missing = needed - apps_running_at(target)
    if missing:
        names = _app_names_of(missing)
        raise AppNotRunningHereError(
            f"{names} {'does' if len(missing) == 1 else 'do'} not run at "
            f"{target.display_name}, so {territory.name}'s people and records cannot move "
            "there. Assign it there first, or choose another territory.",
            territory_id=str(territory.pk),
            target_id=str(target.pk),
        )
    return target


def _assert_roles_can_move(territory: Territory, target: Territory) -> None:
    """
    Delete territory moves its roles to the target (R2, the owner
    2026-12-18): refused, naming the role, before anything moves, when the
    target already has a role of that name in that app -- its own, or (below
    the organisation) one of the organisation's shared roles.
    """
    moving = list(
        Role.objects.filter(organization_id=territory.organization_id, territory_id=territory.pk)
    )
    if not moving:
        return
    there = Q(territory_id=target.pk)
    if _is_below_the_organisation(target):
        there |= Q(territory_id=root_id_of(territory.organization), shared=True)
    taken = {
        (app, name.lower())
        for app, name in Role.objects.filter(organization_id=territory.organization_id)
        .filter(there)
        .values_list("app_id", "name")
    }
    for role in moving:
        if (role.app_id, role.name.lower()) in taken:
            raise RoleNameClashAtTargetError(
                f"{target.display_name} already has a role named {role.name}. Rename one of "
                "them first, or choose another territory.",
                role=role.code,
                target_id=str(target.pk),
            )


def apps_in_use_at(territory: Territory) -> set[str]:
    """
    The apps somebody is placed here in, or records are filed here in (the
    organisation's own database -- the request has bound it). Delete's target
    must run every one; its dialog greys the territories that do not.
    """
    needed = {grant.app_id for grant in _people_at(territory)}
    return needed | apps_with_records_at(territory.pk)


def people_placed_at(territory: Territory) -> int:
    """How many people work AT this territory -- for Delete's summary."""
    return _people_at(territory).count()


@transaction.atomic
def delete_territory(
    *, actor: Membership, territory: Territory, transfer_to_id: uuid.UUID
) -> None:
    """
    Its people go to the target (keeping their role), then the box is
    deleted. The view has already transferred its DMS records; every rule is
    checked again here, inside the transaction.

    The target becomes their one territory, and like any change of place it
    drops everything ticked for them (the owner, 2026-12-15) -- the only time
    the system itself moves somebody, because their territory is going away.
    """
    target = check_territory_deletion(
        territory=territory, transfer_to_id=transfer_to_id, actor=actor
    )
    people = {grant.membership_id: grant.membership for grant in _people_at(territory)}
    # ITS ROLES GO WITH ITS PEOPLE (R2, 2026-12-18) -- first, so the people
    # arrive holding roles of the territory they now work at.
    Role.objects.filter(
        organization_id=territory.organization_id, territory_id=territory.pk
    ).update(territory_id=target.pk)
    for person in people.values():
        _place_person(person, target, actor.user_id)
    # People invited to it will work at the target instead (TC1).
    Invitation.objects.filter(territory=territory).update(territory=target)
    # Through the tree manager's queryset, which keeps the parent's
    # `numchild` right.
    Territory.objects.filter(pk=territory.pk).delete()


# ---------------------------------------------------------------------------
# THE POSITION CHART (C72's WHOSE; C77 amended 2026-11-25): its rules. ONE
# CHART PER ORGANISATION (the owner, 2026-12-17), managed in the Admin panel ->
# Security & Controls -> Position, at the organisation only (`admin.position.*`
# is organisation-only). Every app but the Admin panel takes a position from it.
#
# Shaped like Territory Management above: the Owner position is the top, where
# the owner sits by rule and NOBODY is placed; "Reports to" is the parent and
# moving a position takes everything under it along; one name per chart; a
# position is deleted only when nobody holds it and nothing reports to it.
#
# Who sees whose records (yours + the positions below yours, peers when the
# position shares with peers) is C72 piece 4 -- DMS's records only, so far.
# ---------------------------------------------------------------------------


_REPORTS_TO_UNCHANGED = object()


def _resolve_reports_to(organization: Organization, reports_to_id) -> Position:
    """The position to report to: the top when None, else one on the organisation's chart."""
    if reports_to_id is None:
        return Position.objects.root_for(organization)
    try:
        return Position.objects.of(organization).get(id=reports_to_id)
    except (Position.DoesNotExist, DjangoValidationError, ValueError):
        # Another organisation's position is one the caller cannot see (C49).
        raise not_found("Position") from None


# ---------------------------------------------------------------------------
# THE GEOGRAPHY TREE (the owner, 2026-12-22): the organisation's free map, to
# which every territory is assigned -- a label, nothing is filtered by it.
# Shaped like the position chart below: the top reads "All locations" and is
# never a place; Edit renames and moves (no separate Move); Delete is refused
# while locations sit under it or territories are assigned to it. Managed in
# the Admin panel -> Security & Controls -> Geography (organisation-only).
# ---------------------------------------------------------------------------

_LOCATION_PARENT_UNCHANGED = object()


def assert_has_location(territory: Territory) -> None:
    """
    NO LOCATION, NO APPS AND NO PEOPLE (the owner, 2026-12-22): switching an
    app on, placing somebody and inviting somebody to a territory all ask it.
    The organisation's own box is never held up -- its first admin is placed
    there before anybody has drawn a map.
    """
    if not territory.is_root and territory.location_id is None:
        raise TerritoryHasNoLocationError(territory=territory.display_name)


def _resolve_location_parent(organization: Organization, parent_id) -> Location:
    """The location to sit under: the top when None, else one on this organisation's map."""
    if parent_id is None:
        return Location.objects.root_for(organization)
    try:
        return Location.objects.of(organization).get(id=parent_id)
    except (Location.DoesNotExist, DjangoValidationError, ValueError):
        raise not_found("Location") from None


def _clean_location_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise InvalidInputError(
            field_errors=[FieldError(field="name", code="required", detail="Name the location.")]
        )
    return name


def _assert_location_name_free(
    organization: Organization, name: str, excluding: uuid.UUID | None = None
) -> None:
    existing = Location.objects.of(organization).filter(name__iexact=name)
    if excluding is not None:
        existing = existing.exclude(pk=excluding)
    if existing.exists():
        raise LocationNameTakenError


@transaction.atomic
def add_location(
    *, organization: Organization, name: str, parent_id: uuid.UUID | None = None
) -> Location:
    """New Location under `parent_id` (None = the top of the map)."""
    name = _clean_location_name(name)
    parent = _resolve_location_parent(organization, parent_id)
    _assert_location_name_free(organization, name)
    return Location.objects.add_child(parent, {"organization": organization, "name": name})


@transaction.atomic
def edit_location(
    *, location: Location, name: str | None = None, parent_id=_LOCATION_PARENT_UNCHANGED
) -> Location:
    """
    Edit Location: its name AND where it sits, in one save -- moving it takes
    everything under it along, and the territories assigned keep it. Never the
    top; never under itself. `parent_id` None is the top; left out, it stays.
    """
    if location.is_root:
        raise LocationIsTheTopError
    organization = location.organization
    if name is not None:
        location.name = _clean_location_name(name)
        _assert_location_name_free(organization, location.name, excluding=location.pk)
    location.save()

    if parent_id is not _LOCATION_PARENT_UNCHANGED:
        parent = _resolve_location_parent(organization, parent_id)
        # Under itself or anything under it: treebeard refuses the move, and
        # that refusal is the rule (an explicit copy was revert-checked and
        # could not fail, 2026-12-22).
        if parent.path != location.path[: -Location.steplen]:
            try:
                Location.objects.move(location, parent, "last-child")
            except InvalidMoveToDescendant:
                raise LocationMoveIntoItselfError from None
    return Location.objects.get(pk=location.pk)


@transaction.atomic
def delete_location(*, location: Location) -> None:
    """
    Delete Location: refused while locations sit under it, and while
    territories are assigned to it (the owner, 2026-12-22) -- by name, before
    the PROTECT foreign key could fire. Never the top.
    """
    if location.is_root:
        raise LocationIsTheTopError
    below = Location.objects.filter(
        organization_id=location.organization_id,
        path__startswith=location.path,
        depth=location.depth + 1,
    ).exists()
    if below:
        raise LocationHasChildrenError
    territories = Territory.objects.filter(location=location).count()
    if territories:
        raise LocationHasTerritoriesError(territories=territories)
    Location.objects.filter(pk=location.pk).delete()


@transaction.atomic
def assign_territories_to_location(
    *, organization: Organization, location: Location, territory_ids: list[uuid.UUID]
) -> None:
    """
    A location's "+ Assign territories" (the owner, 2026-12-22): each territory
    is now AT this location -- ONE location per territory, so one that sat
    elsewhere MOVES here. Never the top of the map. Another organisation's
    territory is 404, all or nothing.
    """
    if location.is_root:
        raise LocationIsTheTopError
    wanted = list(dict.fromkeys(territory_ids))
    if not wanted:
        raise InvalidInputError(
            field_errors=[
                FieldError(field="territories", code="required", detail="Choose a territory.")
            ]
        )
    territories = _territories_of(organization, wanted)
    Territory.objects.filter(pk__in=[t.pk for t in territories]).update(location=location)


def _assert_not_the_top(position: Position) -> None:
    if position.is_root:
        raise PositionIsTheTopError


def _clean_position_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise InvalidInputError(message="A position needs a name.", code="position_name_missing")
    return name


def _assert_position_name_free(
    organization: Organization, name: str, excluding: uuid.UUID | None = None
) -> None:
    # Case-insensitive, as the column's collation compares (one "Sales Manager").
    existing = Position.objects.of(organization).filter(name__iexact=name)
    if excluding is not None:
        existing = existing.exclude(pk=excluding)
    if existing.exists():
        raise PositionNameTakenError


@transaction.atomic
def add_position(
    *,
    organization: Organization,
    name: str,
    description: str = "",
    reports_to_id: uuid.UUID | None = None,
    share_with_peers: bool = False,
) -> Position:
    """
    New Position on the organisation's chart, reporting to `reports_to_id`
    (None = the top, the Owner position). "Share records with peers" is off
    unless asked (the owner).
    """
    name = _clean_position_name(name)
    parent = _resolve_reports_to(organization, reports_to_id)
    _assert_position_name_free(organization, name)
    # `add_child` locks the parent first, so two positions added under one
    # parent at once queue rather than computing the same path.
    return Position.objects.add_child(
        parent,
        {
            "organization": organization,
            "name": name,
            "description": (description or "").strip(),
            "share_with_peers": bool(share_with_peers),
        },
    )


@transaction.atomic
def edit_position(
    *,
    position: Position,
    reports_to_id=_REPORTS_TO_UNCHANGED,
    name: str | None = None,
    description: str | None = None,
    share_with_peers: bool | None = None,
) -> Position:
    """
    Edit Position: its name, description, "Share records with peers" AND its
    REPORTS TO, in one save -- like a territory's Parent territory, there is no
    separate Move. A new Reports to moves it and everything under it; the
    people keep their positions, only the chart above them changes.

    Never the top; never under itself or anything under it. `reports_to_id`
    None is the organisation; left out, it stays where it is.
    """
    _assert_not_the_top(position)
    organization = position.organization

    if name is not None:
        position.name = _clean_position_name(name)
        _assert_position_name_free(organization, position.name, excluding=position.pk)
    if description is not None:
        position.description = description.strip()
    if share_with_peers is not None:
        position.share_with_peers = bool(share_with_peers)
    # Details first, while the path is still the one it was read with.
    position.save()

    if reports_to_id is not _REPORTS_TO_UNCHANGED:
        parent = _resolve_reports_to(organization, reports_to_id)
        if parent.pk == position.pk or parent.path.startswith(position.path):
            raise PositionMoveIntoItselfError
        current_parent_path = position.path[: -Position.steplen]
        if parent.path != current_parent_path:
            try:
                Position.objects.move(position, parent, "last-child")
            except InvalidMoveToDescendant:
                raise PositionMoveIntoItselfError from None
    return Position.objects.get(pk=position.pk)


def positions_under(position: Position) -> int:
    """How many positions report directly to this one (a path query, as for territories)."""
    return Position.objects.filter(
        organization_id=position.organization_id,
        path__startswith=position.path,
        depth=position.depth + 1,
    ).count()


@transaction.atomic
def delete_position(*, position: Position) -> None:
    """
    Delete Position: refused while positions report to it, while anybody holds
    it, or while a pending invitation would give it -- each by name, checked
    before the PROTECT foreign keys could fire (CLAUDE.md: a PROTECT firing is
    a generic 409 and an error in the log). Never the top.
    """
    _assert_not_the_top(position)
    if positions_under(position):
        raise PositionHasChildrenError
    # PEOPLE, not grants: somebody holding it in DMS and Accounts is one person.
    people = (
        MembershipAppAccess.objects.filter(position=position)
        .values("membership_id")
        .distinct()
        .count()
    )
    invitations = (
        InvitationAppGrant.objects.filter(position=position, invitation__accepted_at__isnull=True)
        .values("invitation_id")
        .distinct()
        .count()
    )
    if people or invitations:
        raise PositionHeldError(people=people, invitations=invitations)
    # Accepted invitations keep a record of the position they gave; let go of
    # it so the history does not hold the delete up.
    InvitationAppGrant.objects.filter(position=position).update(position=None)
    # Through the tree manager's queryset, which keeps the parent's `numchild` right.
    Position.objects.filter(pk=position.pk).delete()


def _resolve_position(organization: Organization, app: str, position_id) -> Position | None:
    """
    THE POSITION A FORM NAMED, for one app (step 5, 2026-11-27).

    REQUIRED WHEREVER AN APP IS GIVEN, the Admin panel apart (the owner,
    2026-12-17; DMS only before): Add User from DMS, Assign applications,
    Assign users, the app tile's Edit and DMS Users -> Edit all send one --
    422 `position_required` without it. It must be on this organisation's
    chart (else 404) and never the top, the Owner position (409). The Admin
    panel takes none (409).
    """
    has_chart = app_takes_a_position(app)
    if position_id is None:
        if has_chart:
            raise InvalidInputError(
                field_errors=[
                    FieldError(
                        field="position", code="position_required", detail="Pick a position."
                    )
                ]
            )
        return None
    if not has_chart:
        raise AppTakesNoPositionError
    try:
        position = Position.objects.of(organization).get(id=position_id)
    except (Position.DoesNotExist, DjangoValidationError, ValueError):
        raise not_found("Position") from None
    _assert_not_the_top(position)
    return position


def _checked_position(membership: Membership, app: str, position: Position | None):
    """
    A grant's position, if one is given: on THIS organisation's chart, and
    never the top -- nobody is placed at the Owner position. The Admin panel
    takes none.

    REQUIRED is the forms' rule (`_resolve_position()`), not this one: a grant
    made by hand (tests, the shell) may still hold none.
    """
    if position is None:
        return None
    if position.organization_id != membership.organization_id:
        raise not_found("Position")
    if not app_takes_a_position(app):
        raise AppTakesNoPositionError
    _assert_not_the_top(position)
    return position


# ---------------------------------------------------------------------------
# Per-app grants (C72 piece 2).
#
# `grant_app_access()` IS THE ONLY WRITER of `MembershipAppAccess`,
# `MembershipAppRole` and `MembershipAppTerritory`. The rules it enforces are
# the ones the database cannot: the role belongs to the app; there is at least
# one territory; every territory is in the person's own organisation; and a
# dealership person holds only apps that use territories (C27, Q53).
#
# THE GRANTS ARE THE ONLY RECORD. `AppAccess`, `Membership.role` and
# `Membership.unit` stopped being written in step 2d-2 and were dropped in 2d-3.
# ---------------------------------------------------------------------------


#: `grant_app_access(position=...)` left out: keep what the grant has.
_POSITION_UNCHANGED = object()


def _is_below_the_organisation(territory: Territory) -> bool:
    """
    Is this any territory but the root -- a region, dealer, branch or
    warehouse? An owner or an admin is never placed at one
    (`_assert_organisation_wide`, Assign Admin).

    "A TERRITORY'S PEOPLE HOLD DMS ONLY" (2026-11-24) is RETIRED (T3): a
    person is placed at a territory in any app that runs there.
    """
    return not territory.is_root


def _app_names(apps) -> str:
    """'the Admin panel and CRM' -- the words a refusal shows."""
    names = ["the Admin panel" if app.code == AppCode.ADMIN else app.name for app in apps]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


@transaction.atomic
def grant_app_access(
    *,
    membership: Membership,
    app: str,
    role: Role,
    territories: list[Territory],
    actor_id: uuid.UUID | None = None,
    position: Position | object | None = _POSITION_UNCHANGED,
) -> MembershipAppAccess:
    """
    Give this membership `app`, as `role`, placed at `territories` -- or replace
    what they had in that app. One user action, one transaction (CLAUDE.md).

    POSITION (2026-11-27): left out, a new grant has none and an existing one
    keeps its own -- so moving somebody between territories never loses their
    place on the chart. Given, it must be on the organisation's chart, never
    its top, and never for the Admin panel; None takes it away.

    REPLACES, NEVER MERGES. Calling it again for the same app sets the role and
    the territories to exactly what is passed; a territory left out is a
    territory removed. Merging would mean a placement could only ever grow.

    ONE TERRITORY PER PERSON, THE SAME IN EVERY APP (the owner, 2026-12-15,
    corrected 2026-12-16): a grant is placed at one territory at most, and at
    exactly the territory the person's other apps are at -- or nowhere, when
    they are nowhere (`PlacedElsewhereError`). Moving a PERSON moves every app
    at once: `_place_person()`. When their place changes, everything ticked
    under "Can see records of" goes with it.

    NO APP FALLS BACK TO THE ORGANISATION (2026-12-16): every app, DMS or not,
    may be placed nowhere -- "not placed yet". The organisation is a place
    like any other, given on purpose (the owner and Organisation admins).
    """
    if role.app_id != app:
        raise RoleNotInAppError
    # An app's Owner role only ever on the owner's own grant (sign-up).
    if role.code in OWNER_ROLE_CODES and not membership.is_owner:
        raise OwnerRoleNotGivenError
    territories = list({t.pk: t for t in territories}.values())
    if len(territories) > 1:
        raise OneTerritoryOnlyError
    if any(t.organization_id != membership.organization_id for t in territories):
        # Another organisation's territory is one the caller cannot see (C49).
        raise not_found("Territory")

    other_apps = membership.grants.exclude(app_id=app)
    if other_apps.exists():
        theirs = set(
            MembershipAppTerritory.objects.filter(
                app_access__in=other_apps
            ).values_list("territory_id", flat=True)
        )
        if theirs != {t.pk for t in territories}:
            raise PlacedElsewhereError(_placed_elsewhere_words(membership, theirs))

    _assert_app_runs_at(app, territories)
    if app == AppCode.ADMIN:
        for territory in territories:
            _assert_admin_role_fits(role, territory)
    _assert_territory_role_here(role, territories[0] if territories else None)

    if position is not _POSITION_UNCHANGED:
        position = _checked_position(membership, app, position)

    grant, _ = MembershipAppAccess.objects.get_or_create(
        membership=membership, app_id=app, defaults={"created_by_user_id": actor_id}
    )
    if position is not _POSITION_UNCHANGED and grant.position_id != (
        position.pk if position else None
    ):
        grant.position = position
        grant.updated_by_user_id = actor_id
        grant.save(update_fields=["position", "updated_by_user_id", "updated_at"])
    # WHO GAVE IT (Q71): the role row names its maker on creation and whoever
    # last changed it, as the grant and its places already did.
    MembershipAppRole.objects.update_or_create(
        app_access=grant,
        defaults={"role": role, "updated_by_user_id": actor_id},
        create_defaults={"role": role, "created_by_user_id": actor_id},
    )
    _write_grant_places(grant, territories, actor_id)
    return grant


def _assert_territory_role_here(role: Role, territory: Territory | None) -> None:
    """
    THE BACKSTOP (R2, 2026-12-18): a TERRITORY's role is held only by somebody
    working at that territory -- whoever writes the grant, and whenever the
    person moves (`_place_person()`). The organisation's roles are not refused
    here: somebody keeps an organisation role when its sharing is switched off
    (the owner), and who may be GIVEN one is the giver's check,
    `_assert_role_offered()`. No screen reaches this: Remove from territory
    takes every role (the owner) and Delete territory moves its roles with its
    people.
    """
    if role.app_id not in TERRITORY_ROLE_APPS or role.territory_id is None:
        return
    if territory is not None and role.territory_id == territory.pk:
        return
    organization_id = (
        territory.organization_id
        if territory is not None
        else Role.objects.filter(pk=role.pk).values_list("organization_id", flat=True).first()
    )
    root = (
        Territory.objects.filter(organization_id=organization_id, is_root=True)
        .values_list("pk", flat=True)
        .first()
    )
    if role.territory_id != root:
        raise RoleNotForThisTerritoryError(
            f"{role.name} belongs to another territory.", role=role.code
        )


def _assert_role_offered(
    actor: Membership,
    organization: Organization,
    role: Role,
    territory_id: uuid.UUID | None,
    *,
    held_role_id: uuid.UUID | None = None,
) -> None:
    """
    GIVING A TERRITORY APP'S ROLE (R2, the owner 2026-12-18), at every door --
    Assign applications, Assign users, the app tile's Edit, an app's own Add
    User and Edit:

    - only a role the giver may SEE (`roles_seen_q()`) -- any other is the
      same "no such role" as a made-up code (409, `RoleScopeMismatchError`);
    - only one that FITS where the person works (`territory_id`; pending: the
      territory they are invited to; None: placed nowhere) --
      `role_fits_territory()`: placed nowhere takes a built-in or a shared role
      only, the owner kept that rule (2026-12-18).

    The role they hold now (`held_role_id`) is kept as it is -- Edit may change
    only their position.
    """
    if role.app_id not in TERRITORY_ROLE_APPS or role.pk == held_role_id:
        return
    if not Role.objects.filter(pk=role.pk).filter(roles_seen_q(actor, organization)).exists():
        raise RoleScopeMismatchError
    if role_fits_territory(role, territory_id, root_id_of(organization)):
        return
    if territory_id is None:
        detail = (
            f"{role.name} cannot be given to somebody who works at no territory yet. "
            f"Give {role.app.name} Admin or a shared role; a territory's own roles once they "
            "are placed."
        )
    else:
        place = Territory.objects.of(organization).filter(pk=territory_id).first()
        where = place.display_name if place else "their territory"
        detail = f"{role.name} is not one of {where}'s roles, so it cannot be given there."
    raise RoleNotForThisTerritoryError(detail, role=role.code)


def _person_name(membership: Membership) -> str:
    return membership.user.get_full_name() or membership.user.email


def _placed_elsewhere_words(membership: Membership, theirs: set[uuid.UUID]) -> str:
    name = _person_name(membership)
    if not theirs:
        return (
            f"{name} works at no territory yet. Place them, and every app they hold "
            "goes there."
        )
    place = Territory.objects.filter(pk__in=theirs).first()
    return (
        f"{name} works at {place.display_name if place else 'another territory'}. "
        "Every app they hold is there."
    )


def _assert_app_runs_at(app: str, territories: list[Territory]) -> None:
    """
    PLACED ONLY WHERE THE APP RUNS (T3, replacing "a territory's people hold
    DMS only"): below the organisation, the app must be switched on at each
    place. The organisation runs every app -- whether the organisation bought
    it is C55's question, asked by every caller that gives an app. LOCKED, so
    switching the app off there waits for this placement.
    """
    below = [t.pk for t in territories if _is_below_the_organisation(t)]
    if not below:
        return
    list(Territory.objects.select_for_update().filter(pk__in=below))
    running = set(
        TerritoryApp.objects.filter(territory_id__in=below, app_id=app).values_list(
            "territory_id", flat=True
        )
    )
    for territory in territories:
        if territory.pk in below and territory.pk not in running:
            raise AppNotRunningHereError(
                f"{_app_names_of([app])} does not run at {territory.display_name}. "
                "Assign it there first.",
                app=app,
                territory_id=str(territory.pk),
            )


def organisation_only_in(role: Role) -> list[Permission]:
    """The organisation-only permissions this role holds (the owner, 2026-12-16)."""
    return list(role.permissions.filter(organisation_only=True).order_by("code"))


def _assert_admin_role_fits(role: Role, territory: Territory) -> None:
    """
    AN ADMIN PANEL ROLE BELOW THE ORGANISATION HOLDS NOTHING ORGANISATION-ONLY
    (the owner, 2026-12-16): turning apps on, building roles and Add User are
    for the whole organisation. Organisation admin holds them all, so it stays
    at the organisation by this same rule. Refused naming them.
    """
    if not _is_below_the_organisation(territory):
        return
    held = organisation_only_in(role)
    if held:
        raise OrganisationOnlyRoleError(
            f"{_role_name(role)} includes {', '.join(p.label.lower() for p in held)} -- only "
            f"for the whole organisation, so it is not given at {territory.display_name}.",
            role=role.code,
            permissions=[p.code for p in held],
        )


def _role_name(role: Role) -> str:
    return "Organization Admin" if role.code == ORGANISATION_ADMIN_ROLE else role.name


def _write_grant_places(
    grant: MembershipAppAccess, territories: list[Territory], actor_id: uuid.UUID | None
) -> None:
    """
    Exactly these places on this grant. Called only by `grant_app_access()`
    and `_place_person()`, after their checks. A changed place drops every
    tick (the owner, 2026-12-15).
    """
    before = set(grant.territories.values_list("territory_id", flat=True))
    if before == {t.pk for t in territories}:
        return
    grant.view_territories.all().delete()
    grant.territories.all().delete()
    for territory in territories:
        MembershipAppTerritory.objects.create(
            app_access=grant, territory=territory, created_by_user_id=actor_id
        )


def person_territory(membership: Membership) -> Territory | None:
    """The one territory this person works at, in every app they hold -- or None."""
    row = (
        MembershipAppTerritory.objects.filter(app_access__membership=membership)
        .select_related("territory")
        .first()
    )
    return row.territory if row else None


def _place_person(
    person: Membership, territory: Territory | None, actor_id: uuid.UUID | None
) -> None:
    """
    Put this person at `territory` -- or nowhere, with None -- IN EVERY APP
    THEY HOLD, at once (the owner, 2026-12-16). Their roles stay.

    Refused, naming them, while they hold an app that does not run there
    (`HoldsAppNotRunHereError`; the Admin panel runs at the organisation only),
    and taking somebody who holds an Admin panel role away from the
    organisation (`AdminSitsAtTheRootError`) -- their role would reach nobody.
    Checked whole before anything is written.
    """
    grants = list(person.grants.all())
    admin = next((grant for grant in grants if grant.app_id == AppCode.ADMIN), None)
    admin_role = admin.roles.select_related("role").first().role if admin else None
    if territory is None:
        # A territory admin may be removed -- their role then reaches nobody
        # (TB1); a role for the whole organisation sits there and nowhere else.
        if admin_role is not None and organisation_only_in(admin_role):
            raise AdminSitsAtTheRootError(person_id=str(person.pk))
    elif _is_below_the_organisation(territory):
        if admin_role is not None:
            _assert_admin_role_fits(admin_role, territory)
        Territory.objects.select_for_update().filter(pk=territory.pk).first()
        running = apps_running_at(territory)
        missing = sorted({g.app_id for g in grants} - running)
        if missing:
            names = _app_names_of(missing) or ", ".join(missing)
            raise HoldsAppNotRunHereError(
                f"{_person_name(person)} holds {names}, which "
                f"{'does' if len(missing) == 1 else 'do'} not run at "
                f"{territory.display_name}. Take it from them, or assign it there first.",
                person_id=str(person.pk),
                territory_id=str(territory.pk),
                apps=missing,
            )
    for grant in grants:
        for held in grant.roles.select_related("role"):
            _assert_territory_role_here(held.role, territory)
    target = [territory] if territory else []
    for grant in grants:
        _write_grant_places(grant, target, actor_id)


@transaction.atomic
def revoke_app_access(*, membership: Membership, app: str) -> None:
    """Take an app away. The role and the territories go with it (cascade)."""
    MembershipAppAccess.objects.filter(membership=membership, app_id=app).delete()


def _assert_organisation_wide(standing: str, unit_id: uuid.UUID | None) -> None:
    """
    An owner or an admin is never placed at one dealership.

    THIS USED TO BE THE DATABASE'S JOB, and badly: the check constraint on
    `Membership` refused `admin` with a `unit`, so an admin invitation naming
    a dealership was accepted at invite time and blew up as a 500 when the
    person clicked the link. Step 2d-2 stops writing `Membership.unit`, which
    would have retired that constraint silently. So the rule lives here now,
    as a 409, checked at invite, at edit and again at accept.

    A dealership's administrator holds DMS System administrator there (C40);
    "admin" on the form means the Organisation admin, who is at the root.
    """
    if unit_id is not None and standing in (MembershipRole.OWNER, MembershipRole.ADMIN):
        raise RoleScopeMismatchError


def _grant_administration_if_admin(
    membership: Membership, standing: str, *, actor_id=None
) -> None:
    """
    The form's `role: "admin"` -> an Administration grant, role "Organisation
    admin", placed at the organisation's root. The owner gets none: they hold
    Administration by rule (`is_owner`), whatever the form says.

    `standing` IS THE FORM'S WORD, passed in, not `membership.role` -- which
    step 2d-2 no longer writes. The frontend keeps sending "admin" | "member"
    until piece 7.

    ONLY EVER ADDS, because both callers start from a person with no
    Administration grant -- accepting creates the membership, and editing has
    just deleted every grant it had. A demoted admin therefore loses it by that
    delete, not here. A new caller that does NOT start clean must revoke first.
    """
    if membership.is_owner:
        return
    if standing == MembershipRole.ADMIN:
        grant_app_access(
            membership=membership,
            app=AppCode.ADMIN,
            role=Role.objects.get(app_id=AppCode.ADMIN, code=ORGANISATION_ADMIN_ROLE),
            territories=[Territory.objects.root_for(membership.organization)],
            actor_id=actor_id,
        )


# ---------------------------------------------------------------------------
# People.
#
# EVERY FUNCTION HERE TAKES THE ACTOR'S MEMBERSHIP, not only the target. Who
# may manage whom is the whole of two-level administration (C3, C23), and a
# service that took only a target would be correct exactly as long as every
# caller remembered to check first --- which is the shape C49 removed one
# layer up.
#
# SCOPE FAILURES RAISE `NotFoundError`, NOT `AuthorizationError`. A person
# outside the caller's dealership has to be indistinguishable from one who does
# not exist, or a dealer admin can map another dealership's staff by probing
# ids and noting which answer 403.
# ---------------------------------------------------------------------------

# Long enough that guessing one is hopeless, short enough to survive an email
# client wrapping the line. The same reasoning as C47's activation codes.
INVITATION_TOKEN_BYTES = 32

# SEVEN DAYS, AND THE NUMBER FOLLOWS FROM WHERE THE LINK LIVES (C62, Q40).
# It was 14 while the plan still said the token would be emailed; C56 moved it
# into a chat message, which is backed up, searchable and forwardable in ways a
# mailbox is not --- so the window in which a leaked link still works is the
# whole of the exposure. `resend_invitation` mints a new token for anybody who
# misses it, so shortening this costs a click, not an admin's afternoon.
#
# PINNED BY A TEST, because nothing pinned it before: the lifetime is a
# decision rather than an implementation detail, and the two callers below
# derive from it. A test written against this constant could not fail when the
# constant changed, so the test asserts the number.
INVITATION_LIFETIME = timedelta(days=7)


def _assert_can_manage(actor: Membership, target_unit_id: uuid.UUID | None) -> None:
    """For a PLACE the form names -- where somebody is being invited or moved to."""
    if not can_manage(actor, target_unit_id):
        raise not_found("User")


def _assert_can_manage_person(
    actor: Membership, person: Membership | Invitation, app: str | None = None
) -> None:
    """
    For a PERSON who already exists, judged by their grants (C72 step 2d) --
    404 outside the actor's reach. And PEERS (TB1, Q140): a territory admin may
    not act on another admin at their own territory -- 403, from above only.
    """
    if not can_manage_person(actor, person, app):
        raise not_found("User")
    if isinstance(person, Membership) and is_peer_admin(actor, person):
        raise PeerAdminError(person_id=str(person.pk))


def _assert_under_you(actor: Membership, person: Membership | Invitation) -> None:
    """
    FROM THE ADMIN PANEL, only people under the actor's Admin panel role (the
    owner, 2026-12-23): never themselves, never an equal or higher role, never
    the owner, never a role holding more than theirs. `why_not_act_on()` decides.
    Inside an app the same question is `_assert_role_below_yours()`, asked of
    that app's own roles.
    """
    reason = why_not_act_on(actor)(person)
    if reason is None:
        return
    raise {
        ACT_SELF: OwnAppAccessError(),
        ACT_PEER: PeerAdminError(person_id=str(person.pk)),
        ACT_NOT_BELOW: RoleNotBelowYoursError(
            "Their role is not below yours, so you cannot change them."
        ),
        ACT_MORE_THAN_YOU: RoleBeyondOwnAccessError(
            "Their role grants more than you hold, so you cannot change them."
        ),
    }[reason]


def _assert_grants_are_legal(
    organization: Organization, unit_id: uuid.UUID | None, grants: list[tuple[str, Role]]
) -> None:
    """
    Every rule about whether a grant makes sense: is it bought, does the scope
    allow it, and is the role one that exists at that scope.

    IN ONE PLACE SO INVITE AND UPDATE CANNOT DISAGREE. They already did once in
    the frontend: the invite dialog gained the C27 rule and the edit dialog
    did not.
    """
    subscribed = set(
        AppSubscription.objects.filter(
            organization=organization, status=SubscriptionStatus.ACTIVE
        ).values_list("app", flat=True)
    )

    for app, role in grants:
        if app not in subscribed:
            # THE OTHER HALF OF C16, and it was missing until the owner found
            # its mirror image in the UI. A grant and a subscription are two
            # facts and both are required; `/me` enforced one direction (a
            # grant left on a lapsed subscription opens nothing) while nothing
            # stopped the grant being made for an app never bought.
            #
            # Administration never reaches here: `_resolve_grants` refuses it
            # outright, because it is not sold (C44).
            raise AppNotSubscribedError

        if unit_id is not None and not role.app.unit_aware:
            # C27. CRM does no unit filtering and has no column to filter on,
            # so a dealer-scoped person holding it sees every dealership's
            # customers.
            raise DealerScopedAppError

        # ONLY APP ROLES (the owner, 2026-11-24): in an app that uses
        # territories a role says WHAT and the territory WHERE -- any role at
        # any territory (C82 point 3). Other apps keep the level rule.
        if role.app.unit_aware:
            continue
        wanted = RoleLevel.UNIT if unit_id is not None else RoleLevel.ORG
        if role.level != wanted:
            raise RoleScopeMismatchError


def _assert_email_free(
    organization: Organization, email: str, excluding_invitation: uuid.UUID | None = None
) -> None:
    """
    Nobody else in THIS organization uses this address.

    BOTH TABLES, because C51 split people across them: an address already
    invited is as taken as one already a member, and checking only memberships
    lets two invitations go to the same person.

    Per organization, not globally. One person may belong to several
    organizations on one account (C1, C27), so a global check would refuse an
    invitation to somebody who already works somewhere else on the platform.
    """
    if Membership.objects.filter(organization=organization, user__email__iexact=email).exists():
        raise PersonEmailTakenError

    pending = Invitation.objects.filter(
        organization=organization, email__iexact=email, accepted_at__isnull=True
    )
    if excluding_invitation is not None:
        pending = pending.exclude(pk=excluding_invitation)

    if pending.exists():
        raise PersonEmailTakenError


def _resolve_unit(organization: Organization, unit_id: uuid.UUID | None) -> Territory | None:
    if unit_id is None:
        return None
    try:
        # DEALERS ONLY until C72 piece 2: a person is placed at a dealership or
        # at nothing. A region's id here is "no such dealer", the same 404 --
        # and so is one of `main`'s head offices until they are retired.
        return Territory.objects.get(
            id=unit_id,
            organization=organization,
            kind=TerritoryKind.DEALER,
            is_head_office__isnull=True,
        )
    except (Territory.DoesNotExist, DjangoValidationError, ValueError):
        # Another organization's dealership is not bad input to report back, it
        # is a dealership this caller cannot see.
        raise not_found("Dealer") from None


def _resolve_grants(organization: Organization, apps: list[dict]) -> list[tuple[str, Role]]:
    """
    Turn `[{"app": "dms", "role": "dms.manager"}]` into rows.

    ADMINISTRATION IS REFUSED OUTRIGHT, not filtered out. It is never an
    `AppAccess` row --- the check constraint says so --- because it comes from
    standing or from a role granting `admin.*` (C40). A payload asking for it
    is a caller working from the wrong model, and dropping it quietly would
    leave them believing it had been granted.
    """
    grants: list[tuple[str, Role]] = []
    for entry in apps:
        app = entry["app"]
        if app == AppCode.ADMIN:
            raise AdministrationNotGrantableError
        try:
            # BUILT-IN OR THIS ORGANISATION'S OWN, never another's (the role
            # builder): a custom role's code is not a secret, so a request
            # naming another organisation's must find nothing.
            role = roles_for_organization(organization.id).get(code=entry["role"], app=app)
        except Role.DoesNotExist:
            raise RoleScopeMismatchError from None
        # THE OWNER ROLE IS THE OWNER'S ALONE (2026-12-17): no form gives it.
        if role.code in OWNER_ROLE_CODES:
            raise OwnerRoleNotGivenError
        grants.append((app, role))
    return grants


def find_person(organization: Organization, person_id: uuid.UUID) -> Membership | Invitation:
    """
    One row of the users list, from whichever table it came from.

    THE PRICE OF C51's UNION, paid in one place. An active person's id is a
    membership id and a pending one's is an invitation id, so a lookup has to
    try both --- and doing that at each call site is how an endpoint ends up
    silently handling only half the list.

    FILTERED BY ORGANIZATION, which is the isolation. 404 for an id belonging
    to another customer, and the same 404 for an id that is not a UUID at all:
    a 400 there would confirm that well-formed ids are the thing being looked
    up.
    """
    try:
        return (
            Membership.objects.select_related("user")
            .prefetch_related(*GRANTS_PREFETCH)
            .get(id=person_id, organization=organization)
        )
    except (Membership.DoesNotExist, DjangoValidationError, ValueError):
        pass

    try:
        return Invitation.objects.get(
            id=person_id, organization=organization, accepted_at__isnull=True
        )
    except (Invitation.DoesNotExist, DjangoValidationError, ValueError):
        raise not_found("User") from None


@transaction.atomic
def invite_person(
    *,
    actor: Membership,
    organization: Organization,
    email: str,
    first_name: str,
    last_name: str,
    territory: Territory | None = None,
) -> Invitation:
    """
    Invite somebody into this organisation: a PERSON -- first name, last name,
    email -- and nothing else (the owner, 2026-11-20, as Zoho's admin panel).

    `territory` (TC1, the owner 2026-12-16): an app's Add User places them
    where they will work -- somewhere the inviter reaches (404 otherwise), so
    an inviter narrower than the organisation may invite into their own part.

    NO APP, NO ROLE, NO PLACE. The Admin panel invites a person; apps are
    assigned afterwards (Assign app, or Edit), and an APP's own invite -- built
    with that app's Users screen -- will carry that app's role (C72 piece 5).
    Accepting with no apps makes a member who can open nothing yet, and the
    launcher tells them so. `Invitation.role` and `.unit` are gone (C83).

    CREATES AN INVITATION, NOT A MEMBERSHIP (C51). There is no account yet and
    there may never be one; accepting creates the membership.

    ORGANISATION-WIDE ADMINS ONLY, for now. An invited person sits nowhere, so
    only somebody who administers everywhere can manage them; a dealer admin,
    placed narrower (`reach()`), is refused -- a capability answer, 403, which
    discloses nothing. Territories are being redesigned per app (C82).
    """
    if territory is None:
        if reach(actor) is not None:
            raise AuthorizationError
    else:
        _assert_can_manage(actor, territory.pk)

    _assert_email_free(organization, email)

    return Invitation.objects.create(
        organization=organization,
        email=email,
        first_name=first_name,
        last_name=last_name,
        token=secrets.token_urlsafe(INVITATION_TOKEN_BYTES),
        expires_at=timezone.now() + INVITATION_LIFETIME,
        invited_by=actor.user,
        territory=territory,
    )


@transaction.atomic
def update_person_details(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    first_name: str,
    last_name: str,
    email: str,
    inside_app: bool = False,
) -> Membership | Invitation:
    """
    Edit in the Admin panel (the owner, 2026-11-20): somebody's BASIC
    INFORMATION -- first name, last name, email -- and nothing else, as Zoho's.

    NOTHING ELSE IS TOUCHED. Their apps, place and standing are not in the
    request, so a save cannot wipe them; each has its own action (Assign
    applications, and the app tile's Edit | Unassign and Assign Admin to come).
    That also closes Q36: an admin can no longer remove their own admin role
    by editing themselves.

    The address follows C25: a member's is how they sign in and is refused if
    changed; a pending person's may still be corrected.

    ONLY PEOPLE UNDER THE ACTOR (2026-12-23) -- and their own name, which
    grants nothing. `inside_app` (an app's own Edit) has asked its own order.
    """
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person)
    if not inside_app and person.pk != actor.pk:
        _assert_under_you(actor, person)

    if isinstance(person, Invitation):
        if email.lower() != person.email.lower():
            _assert_email_free(organization, email, excluding_invitation=person.pk)
            person.email = email
        person.first_name = first_name
        person.last_name = last_name
        person.save(update_fields=["email", "first_name", "last_name", "updated_at"])
        return person

    if email.lower() != person.user.email.lower():
        raise SignInAddressLockedError

    person.user.first_name = first_name
    person.user.last_name = last_name
    person.user.save(update_fields=["first_name", "last_name"])
    return person


@transaction.atomic
def update_person(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    first_name: str,
    last_name: str,
    email: str,
    unit_id: uuid.UUID | None,
    role: str,
    apps: list[dict],
) -> Membership | Invitation:
    """
    Change somebody's membership --- not their account.

    NO ENDPOINT CALLS THIS SINCE EDIT BECAME BASIC INFORMATION ONLY
    (`update_person_details`, 2026-11-20). It stays, with its tests, for the
    rules it enforces until Assign Admin and the app tile's Edit | Unassign
    replace it; then it goes.

    `first_name` and `last_name` belong to the PERSON and change everywhere;
    the scope, the apps and the standing belong to this organization's
    relationship with them (C25).

    MOVING SOMEBODY BETWEEN DEALERSHIPS IS CHECKED AT BOTH ENDS. A dealer admin
    must not move one of their people out, nor pull somebody in from another
    dealership --- checking only the target permits the first and checking only
    the source permits the second.
    """
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person)
    _assert_can_manage(actor, unit_id)

    if role == MembershipRole.ADMIN and reach(actor) is not None:
        raise AuthorizationError

    if isinstance(person, Invitation):
        # A PENDING PERSON IS JUST A PERSON (C83): no standing and no place
        # until they join. Being made an admin waits until they have; their
        # apps -- organisation-level roles only -- wait on the invitation.
        _assert_pending_person_is_unplaced(role, unit_id)

    unit = _resolve_unit(organization, unit_id)
    is_the_owner = isinstance(person, Membership) and person.is_owner
    _assert_organisation_wide(MembershipRole.OWNER if is_the_owner else role, unit_id)
    grants = _resolve_grants(organization, apps)
    # NO "AT LEAST ONE APP" (C73 retired, the owner 2026-11-20): taking every
    # app away leaves a person who can open nothing, which is allowed.
    _assert_grants_are_legal(organization, unit_id, grants)

    if isinstance(person, Invitation):
        _update_invitation(person, organization, first_name, last_name, email, grants)
    else:
        _update_membership(person, first_name, last_name, email, unit, role, grants)

    return person


def _update_membership(
    membership: Membership,
    first_name: str,
    last_name: str,
    email: str,
    unit: Territory | None,
    role: str,
    grants: list[tuple[str, Role]],
) -> None:
    if email.lower() != membership.user.email.lower():
        # C25: an accepted address is how they sign in, so changing it from an
        # admin screen is an account takeover with extra steps.
        raise SignInAddressLockedError

    membership.user.first_name = first_name
    membership.user.last_name = last_name
    membership.user.save(update_fields=["first_name", "last_name"])

    # THE GRANTS ARE THE WHOLE RECORD (C72 step 2d). There is no standing
    # field for the form to overwrite, so the owner cannot be demoted by one.
    #
    # DELETE THEN CREATE, inside the caller's transaction. Updating in place
    # would mean working out which grants went away, and a missed one leaves
    # somebody holding an app the form says they lost --- the stale-grant shape
    # C16 already had to catch once in billing.
    membership.grants.all().delete()
    # ONE PLACE FOR EVERY APP (2026-12-16): the dealership the form names; the
    # organisation for the owner or an admin; otherwise nowhere yet.
    if unit is not None:
        placement = [unit]
    elif membership.is_owner or role == MembershipRole.ADMIN:
        placement = [Territory.objects.root_for(membership.organization)]
    else:
        placement = []
    for app, granted_role in grants:
        grant_app_access(
            membership=membership,
            app=app,
            role=granted_role,
            territories=placement,
        )
    # The delete above took any Administration grant with it, so the form
    # decides afresh whether there is one (a demotion ends here).
    _grant_administration_if_admin(membership, role)


def _assert_pending_person_is_unplaced(role: str, unit_id: uuid.UUID | None) -> None:
    """
    An invitation has no standing and no place any more (C83). Asking for
    either is refused by name rather than dropped, so the form cannot believe
    somebody was made an admin -- or put at a dealership -- before joining.
    """
    errors = []
    if role == MembershipRole.ADMIN:
        errors.append(
            FieldError(
                field="role",
                code="pending",
                detail="Make this person an admin once they have joined.",
            )
        )
    if unit_id is not None:
        errors.append(
            FieldError(
                field="unit_id",
                code="pending",
                detail="A person who has not joined yet is not placed anywhere.",
            )
        )
    if errors:
        raise InvalidInputError(field_errors=errors)


def _update_invitation(
    invitation: Invitation,
    organization: Organization,
    first_name: str,
    last_name: str,
    email: str,
    grants: list[tuple[str, Role]],
) -> None:
    # THE ONE CASE WHERE AN ADDRESS MAY CHANGE (C25). Nobody signs in with it
    # yet, so correcting a typo before somebody accepts is an ordinary edit
    # rather than a takeover.
    if email.lower() != invitation.email.lower():
        _assert_email_free(organization, email, excluding_invitation=invitation.pk)
        invitation.email = email

    invitation.first_name = first_name
    invitation.last_name = last_name
    invitation.save()

    invitation.app_grants.all().delete()
    for app, granted_role in grants:
        InvitationAppGrant.objects.create(invitation=invitation, app_id=app, role=granted_role)


@transaction.atomic
def invite_to_app(
    *,
    actor: Membership,
    organization: Organization,
    app: str,
    email: str,
    first_name: str,
    last_name: str,
    role: str,
    position: uuid.UUID | None = None,
    territory: uuid.UUID | None = None,
) -> Invitation:
    """
    AN APP'S OWN ADD USER (the owner, 2026-11-24: DMS settings -> Users -> Add
    User): a person, AND the app they are invited from, with that app's role.

    WITH A TERRITORY (TC1, the owner 2026-12-16): where they will work --
    inside the inviter's reach (404 otherwise) and running the app (refused,
    naming it). Required of anybody narrower than the organisation, so nobody
    they invite vanishes from their sight; an organisation-wide inviter may
    leave it for later. Accepting places them there.
    "Since the user is getting created in the app they will get the app in
    which they are created."

    EXACTLY THE ADMIN PANEL'S TWO ACTS, in one transaction: `invite_person()`
    (Add User) then `assign_apps()` (Assign applications) -- so every rule of
    both holds here and cannot drift: organisation-wide inviters only, a free
    address, a subscribed app, never Administration, a role that exists for
    this organisation, and -- for an app that does not use territories -- an
    organisation-level role (refused with `RoleScopeMismatchError`, 409, and,
    the transaction being whole, no invitation is left behind). DMS takes ANY
    of its roles (the owner, 2026-11-24: only app roles), and accepting places
    the person nowhere: no territory until one is assigned.
    """
    place = None
    scope = administers_within(actor, app)
    if territory is not None:
        [place] = _territories_of(organization, [territory])
        if scope is not None and place.pk not in scope:
            raise not_found("Territory")
        assert_has_location(place)
        _assert_app_runs_at(app, [place])
    elif scope is not None:
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="territory",
                    code="required",
                    detail="Choose the territory where they will work.",
                )
            ]
        )
    invitation = invite_person(
        actor=actor,
        organization=organization,
        email=email,
        first_name=first_name,
        last_name=last_name,
        territory=place,
    )
    assign_apps(
        actor=actor,
        organization=organization,
        person_id=invitation.pk,
        apps=[{"app": app, "role": role, "position": position}],
    )
    return invitation


@transaction.atomic
def assign_apps(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    apps: list[dict],
) -> Membership | Invitation:
    """
    Give a person one or more apps, each with its role. Since 2026-12-22 only
    an app's own Add User (`invite_to_app()`) calls it: Admin panel -> Users ->
    Assign applications and Applications -> Assign users are gone, and a
    joined person gets apps by being placed (`assign_to_territory()`).

    ADDS, NEVER REPLACES. An app the person already has is refused
    (`AppAlreadyHeldError`): changing a role is that app's own Edit.

    ALL OR NOTHING: one transaction, every rule checked before anything is
    written, so one bad app assigns none of them.

    WHERE: an app without territories is placed at its root, so only an
    organisation-level role is legal there; DMS is placed NOWHERE and takes
    any of its roles (the owner, 2026-11-24) -- a territory is assigned later.
    A person already at a dealership (through DMS) keeps C27: no
    organisation-wide app beside it -- `grant_app_access()` refuses it.

    A PENDING PERSON gets the apps on their invitation (`InvitationAppGrant`);
    accepting turns them into grants, as an app's own invite will.

    Not the owner (`OwnerHoldsEveryAppError`), never Administration
    (`_resolve_grants`), and only somebody the actor may manage -- else 404.
    """
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person)

    is_member = isinstance(person, Membership)
    if is_member and person.is_owner:
        raise OwnerHoldsEveryAppError

    grants = _resolve_grants(organization, apps)
    requested = [app for app, _role in grants]
    if len(set(requested)) != len(requested):
        raise InvalidInputError(
            field_errors=[
                FieldError(field="apps", code="duplicate", detail="Name each app once.")
            ]
        )

    held = set(
        (person.grants if is_member else person.app_grants).values_list("app_id", flat=True)
    )
    if held & set(requested):
        raise AppAlreadyHeldError

    # C27 (somebody at a dealership holds no organisation-wide app) is
    # `grant_app_access()`'s own rule, enforced where every grant is written --
    # not repeated here, where a copy could drift.
    _assert_grants_are_legal(organization, None, grants)
    # EACH APP'S POSITION, checked before anything is written (step 5): DMS
    # needs one; an app with no chart takes none.
    positions = {
        entry["app"]: _resolve_position(organization, entry["app"], entry.get("position"))
        for entry in apps
    }

    # A NEW APP GOES WHERE THE PERSON WORKS (2026-12-16) -- refused, naming
    # it, if it does not run there -- or nowhere while they are placed nowhere.
    where = person_territory(person) if is_member else None
    # R2: a role the giver sees, fitting where they work (pending: where they
    # are invited to). Checked whole before anything is written.
    where_id = where.pk if is_member and where else (None if is_member else person.territory_id)
    for _app, role in grants:
        _assert_role_offered(actor, organization, role, where_id)
        # Inside an app: only below the giver's own (2026-12-23).
        _assert_may_give_role(actor, role)
    for app, role in grants:
        if is_member:
            grant_app_access(
                membership=person,
                app=app,
                role=role,
                territories=[where] if where else [],
                actor_id=actor.user_id,
                position=positions.get(app),
            )
        else:
            InvitationAppGrant.objects.create(
                invitation=person, app_id=app, role=role, position=positions.get(app)
            )
    return person


# ---------------------------------------------------------------------------
# ONE APP OF ONE PERSON: the app tile's Edit | Disable | Unassign (the owner,
# 2026-11-20, as Zoho's). Each is its own action with its own permission.
#
# THE SAME THREE REFUSALS OPEN EACH ONE: somebody the actor may not manage is
# 404; the owner holds every app by rule, so there is nothing of theirs to
# change (409); Administration is not an app, and making or unmaking an admin
# is Assign Admin's job (409).
# ---------------------------------------------------------------------------


def _person_for_app_action(
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str,
    *,
    admin_panel: bool = False,
) -> Membership | Invitation:
    """`admin_panel`: the Admin panel's own ticks (TB1) -- its grant is Assign Admin's."""
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person, app)
    if isinstance(person, Membership) and person.is_owner:
        raise OwnerHoldsEveryAppError
    if app == AppCode.ADMIN and not admin_panel:
        raise AdministrationNotGrantableError
    return person


def _assert_role_below_yours(
    actor: Membership, person: Membership | Invitation, app: str
) -> None:
    """
    INSIDE AN APP, somebody edits, switches off or removes only people whose
    role there is BELOW their own (the owner, 2026-12-23) -- never themselves,
    never an equal. A pending person's link too: whoever holds it can join AS
    them, with their role. The Admin panel's app tile does not ask this.
    """
    if actor.is_owner:
        return
    if person.pk == actor.pk:
        raise OwnAppAccessError
    if isinstance(person, Invitation):
        held = person.app_grants.filter(app_id=app).select_related("role").first()
    else:
        held = (
            MembershipAppRole.objects.filter(
                app_access__membership=person, app_access__app_id=app
            )
            .select_related("role")
            .first()
        )
    if held is not None and not is_below_own_role(actor, held.role):
        raise RoleNotBelowYoursError("Their role is not below yours, so you cannot change them.")


def _held_grant(membership: Membership, app: str) -> MembershipAppAccess:
    """Their grant for `app`, disabled or not -- 404 if they hold none."""
    try:
        return MembershipAppAccess.objects.get(membership=membership, app_id=app)
    except MembershipAppAccess.DoesNotExist:
        raise not_found("App") from None


@transaction.atomic
def change_app_role(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str,
    role: str,
    position: uuid.UUID | None = None,
    inside_app: bool = False,
) -> Membership | Invitation:
    """
    The app tile's Edit: change the role somebody holds in one app -- and
    their POSITION (step 5, 2026-11-27; required for every app but the Admin
    panel since 2026-12-17, as wherever an app is given).

    SCOPE BEFORE THE FORM: an app they do not hold is 404 before a missing
    position is 422 (CLAUDE.md -- scope fails with 404).

    THE ROLE AND THE POSITION ONLY. Their places in the app stay as they are. In DMS any role
    fits any place (2026-11-24: only app roles); an app without territories
    keeps its organisation-level roles. A disabled grant stays disabled.

    WHICH ROLES (the owner, 2026-12-23): from the Admin panel ANY role of the
    app, to somebody UNDER the actor (`_assert_under_you()`); `inside_app` (the
    app's own Edit) a new role only below the actor's own -- the one they hold
    now may stay.
    """
    person = _person_for_app_action(actor, organization, person_id, app)
    if person.pk == actor.pk:
        raise OwnAppAccessError
    if not inside_app:
        _assert_under_you(actor, person)
    [(_, new_role)] = _resolve_grants(organization, [{"app": app, "role": role}])

    if isinstance(person, Invitation):
        # Pending people's apps are organisation-wide until they join (C83).
        try:
            pending = person.app_grants.get(app_id=app)
        except InvitationAppGrant.DoesNotExist:
            raise not_found("App") from None
        new_position = _resolve_position(organization, app, position)
        _assert_grants_are_legal(organization, None, [(app, new_role)])
        _assert_role_offered(
            actor, organization, new_role, person.territory_id, held_role_id=pending.role_id
        )
        if inside_app and new_role.pk != pending.role_id:
            _assert_may_give_role(actor, new_role)
        pending.role = new_role
        pending.position = new_position
        pending.save(update_fields=["role", "position", "updated_at"])
        return person

    grant = _held_grant(person, app)
    new_position = _resolve_position(organization, app, position)
    places = [p.territory for p in grant.territories.select_related("territory")]
    # WHERE IS THE TERRITORY'S QUESTION, NOT THE ROLE'S (2026-12-16): any app
    # may sit at any territory that runs it, so the role is checked as
    # organisation-wide -- DMS takes any of its roles; the others have only
    # organisation-level roles.
    _assert_grants_are_legal(organization, None, [(app, new_role)])
    held_role_id = grant.roles.values_list("role_id", flat=True).first()
    _assert_role_offered(
        actor,
        organization,
        new_role,
        places[0].pk if places else None,
        held_role_id=held_role_id,
    )
    if inside_app and new_role.pk != held_role_id:
        _assert_may_give_role(actor, new_role)
    grant_app_access(
        membership=person,
        app=app,
        role=new_role,
        territories=places,
        actor_id=actor.user_id,
        position=new_position,
    )
    return person


@transaction.atomic
def set_app_status(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str,
    status: str,
    inside_app: bool = False,
) -> Membership:
    """
    The app tile's Disable, or Enable to undo it.

    A DISABLED GRANT KEEPS EVERYTHING -- role and places -- so Enable gives back
    exactly what was there. While disabled it opens nothing and permits nothing
    (`selectors._membership_data`), and the person still belongs where they
    are placed, so the same admins still manage them.

    Members only: a pending person's apps open nothing yet (`AppNotYetInUseError`).

    `inside_app` (DMS settings): only somebody whose role is below the actor's.
    From the Admin panel: only somebody under the actor (`_assert_under_you()`).
    """
    person = _person_for_app_action(actor, organization, person_id, app)
    if inside_app:
        _assert_role_below_yours(actor, person, app)
    else:
        _assert_under_you(actor, person)
    if isinstance(person, Invitation):
        raise AppNotYetInUseError

    grant = _held_grant(person, app)
    if grant.status != status:
        grant.status = status
        grant.updated_by_user_id = actor.user_id
        grant.save(update_fields=["status", "updated_by_user_id", "updated_at"])
    return person


@transaction.atomic
def unassign_app(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str,
    inside_app: bool = False,
) -> Membership | Invitation:
    """
    The app tile's Unassign: take one app away. Its role and places go with it
    (`revoke_app_access`). A person may be left with no app at all (C73
    retired). For a pending person, the app comes off their invitation.

    From the Admin panel only somebody under the actor (`_assert_under_you()`);
    `inside_app` (the app's own Delete) has asked its own order.
    """
    person = _person_for_app_action(actor, organization, person_id, app)
    if not inside_app:
        _assert_under_you(actor, person)

    if isinstance(person, Invitation):
        deleted, _ = person.app_grants.filter(app_id=app).delete()
        if not deleted:
            raise not_found("App")
        return person

    _held_grant(person, app)
    revoke_app_access(membership=person, app=app)
    return person


# ---------------------------------------------------------------------------
# WHERE SOMEBODY WORKS (the owner, 2026-11-24): a territory's People tab --
# Assign users and Remove from territory, the ONLY two doors since 2026-12-15
# (no Move, and DMS Users -> Edit no longer has a Territory field). ONE
# TERRITORY PER PERSON, THE SAME IN EVERY APP (2026-12-16): to go elsewhere
# somebody is removed, then assigned again, and either moves every app at once.
#
# ONE WRITER, `_place_person()`: their roles stay as they are -- only app
# roles, any role at any territory -- and NO PLACE AT ALL is allowed: they then
# see no records until somebody assigns one. Never the owner (everywhere by
# rule) nor somebody pending (C83: an invitation sits nowhere).
# ---------------------------------------------------------------------------


def _territories_of(organization: Organization, territory_ids: list[uuid.UUID]) -> list[Territory]:
    """These territories of this organisation's tree, or 404 (C49)."""
    wanted = list(dict.fromkeys(territory_ids))
    found = {t.pk: t for t in Territory.objects.of(organization).filter(pk__in=wanted)}
    if len(found) != len(wanted):
        raise not_found("Territory")
    return [found[pk] for pk in wanted]


def _places_grant(
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str,
    *,
    admin_panel: bool = False,
) -> tuple[Membership, MembershipAppAccess]:
    """
    The joined person and their grant for an app placed by territory, or why
    not. The Admin panel only with `admin_panel` -- its ticks (TB1); a person
    is placed through any other app, which moves the Admin panel too.
    """
    if (app == AppCode.ADMIN and not admin_panel) or not App.objects.filter(code=app).exists():
        raise not_found("App")
    person = _person_for_app_action(
        actor, organization, person_id, app, admin_panel=admin_panel
    )
    if isinstance(person, Invitation):
        if person.app_grants.filter(app_id=app).exists():
            raise PendingPersonCannotBePlacedError
        raise not_found("App")
    return person, _held_grant(person, app)


def _current_places(grant: MembershipAppAccess) -> list[Territory]:
    return [p.territory for p in grant.territories.select_related("territory")]


@transaction.atomic
def assign_to_territory(
    *,
    actor: Membership,
    organization: Organization,
    territory: Territory,
    person_ids: list[uuid.UUID],
    apps: list[dict] | None = None,
) -> None:
    """
    A territory's Assign users -- THE ONE DOOR THROUGH WHICH APPS ARE GIVEN
    (the owner, 2026-12-22: "when we place a user in a territory it will ask
    for the app to choose"). Each person is seated HERE and given `apps`, each
    `{app, role, position, can_see}`, in one transaction, ALL OR NOTHING.
    Giving and placing used to be separate acts on separate screens, so
    somebody could hold an app their territory did not run; here only an app
    THIS territory runs can be chosen, so that cannot be built.

    - The apps: running here (the grant writer's rule), bought, never the Admin
      panel (Assign Admin's) nor an owner role; each role one the giver sees
      that fits THIS territory (R2), each position required but the Admin
      panel's (2026-12-17); `can_see` (T4) ticks under this territory.
    - The people: joined (pending people join first -- the owner,
      2026-12-22 (b)), never the owner, only people the actor may manage
      (else 404), and holding none of the apps already (changing a role is
      the app tile's Edit).
    - ONE TERRITORY PER PERSON (2026-12-15/16): somebody working elsewhere --
      the organisation included -- is refused, naming it. Somebody already
      HERE is given more apps (the owner, 2026-12-22 (2)); with none chosen
      there is nothing to do (`AlreadyInTerritoryError`).
    - Somebody holding apps but seated nowhere (older data, (c)) keeps them,
      refused while one does not run here (`_place_person`), and gains those
      chosen. With no app chosen they are seated with what they hold;
      somebody holding nothing must be given one.
    """
    wanted = list(dict.fromkeys(person_ids))
    if not wanted:
        raise InvalidInputError(
            field_errors=[FieldError(field="users", code="required", detail="Choose somebody.")]
        )
    assert_sees_territory(actor, territory)
    assert_has_location(territory)

    apps = list(apps or [])
    grants = _resolve_grants(organization, apps)
    requested = [app for app, _role in grants]
    if len(set(requested)) != len(requested):
        raise InvalidInputError(
            field_errors=[FieldError(field="apps", code="duplicate", detail="Name each app once.")]
        )
    _assert_grants_are_legal(organization, None, grants)
    positions = {
        entry["app"]: _resolve_position(organization, entry["app"], entry.get("position"))
        for entry in apps
    }
    # RUNNING HERE is `grant_app_access()`'s own rule (`_assert_app_runs_at`),
    # checked where every grant is written -- a copy here was revert-checked
    # and could not fail (2026-12-22).
    for _app, role in grants:
        _assert_role_offered(actor, organization, role, territory.pk)
    for entry in apps:
        _assert_ticks_within_reach(actor, entry.get("can_see") or [])

    for person_id in wanted:
        person = find_person(organization, person_id)
        _assert_can_manage_person(actor, person)
        if isinstance(person, Invitation):
            raise PendingPersonCannotBePlacedError
        if person.is_owner:
            raise OwnerHoldsEveryAppError
        # Any role, to OTHER people (the owner, 2026-12-23).
        if requested and person.pk == actor.pk:
            raise OwnAppAccessError
        # Where they work first: "remove them there" says more than any app.
        current = person_territory(person)
        if current is not None and current.pk != territory.pk:
            raise AlreadyPlacedError(
                f"{_person_name(person)} works at {current.display_name}. "
                "Remove them there first.",
                person_id=str(person.pk),
                territory_id=str(current.pk),
            )
        held = set(person.grants.values_list("app_id", flat=True))
        if held & set(requested):
            raise AppAlreadyHeldError
        if not requested and not held:
            raise InvalidInputError(
                field_errors=[
                    FieldError(field="apps", code="required", detail="Choose an app.")
                ]
            )
        if current is not None and not requested:
            raise AlreadyInTerritoryError
        if current is None:
            # What they already hold comes here first -- refused, naming it,
            # while one of those apps does not run here.
            _place_person(person, territory, actor.user_id)
        for app, role in grants:
            grant_app_access(
                membership=person,
                app=app,
                role=role,
                territories=[territory],
                actor_id=actor.user_id,
                position=positions.get(app),
            )
        for entry in apps:
            if entry.get("can_see"):
                _write_ticks(
                    actor,
                    organization,
                    _held_grant(person, entry["app"]),
                    [uuid.UUID(str(t)) for t in entry["can_see"]],
                )


@transaction.atomic
def remove_from_territory(
    *,
    actor: Membership,
    organization: Organization,
    territory: Territory,
    person_id: uuid.UUID,
    app: str,
) -> None:
    """
    Take this territory away from where somebody works -- AND EVERYTHING THEY
    HOLD (the owner, 2026-12-18, R2; reverses 2026-12-16's "their apps and
    roles stay"): every app with its role and position, an Admin panel role
    included, and every tick. They stay a member holding no app, to be given
    apps, roles and a position afresh and placed again -- so nobody is ever
    left holding a territory's role somewhere else. 404 if they do not work
    here; refused for somebody holding an Admin panel role for the whole
    organisation (`AdminSitsAtTheRootError`) -- unassign it first.

    ONLY SOMEBODY UNDER THE ACTOR, never themselves (the owner, 2026-12-23,
    Q156; `_assert_under_you()`): it takes their Admin panel role too, so
    without this it was a way round the role order.
    """
    assert_sees_territory(actor, territory)
    person, _grant = _places_grant(actor, organization, person_id, app)
    current = person_territory(person)
    if current is None or current.pk != territory.pk:
        raise not_found("User")
    _assert_under_you(actor, person)
    admin = person.grants.filter(app_id=AppCode.ADMIN).first()
    admin_role = admin.roles.select_related("role").first().role if admin else None
    if admin_role is not None and organisation_only_in(admin_role):
        raise AdminSitsAtTheRootError(person_id=str(person.pk))
    # Every grant, and with it (cascade) its role, places, ticks and position.
    person.grants.all().delete()


# ---------------------------------------------------------------------------
# THE TERRITORIES A PERSON CAN SEE (T4, the manager's review, the owner
# 2026-12-12/14): their places + the territories ticked for them, EXACTLY, per
# app. Only territories where that app runs may be ticked; their own places are
# seen by rule and never stored as ticks.
# ---------------------------------------------------------------------------


def _write_ticks(
    actor: Membership,
    organization: Organization,
    grant: MembershipAppAccess,
    territory_ids: list[uuid.UUID],
) -> None:
    """
    Exactly these ticks on this grant -- each of this organisation, each
    running the app, and each UNDER THEIR OWN TERRITORY (the owner,
    2026-12-15): never beside it, never above it. Somebody placed nowhere has
    nothing to tick; somebody at the organisation may tick anything.
    """
    wanted = _territories_of(organization, list(territory_ids))
    places = [p.territory for p in grant.territories.select_related("territory")]
    wanted = [t for t in wanted if t.pk not in {p.pk for p in places}]
    for territory in wanted:
        if not any(territory.path.startswith(place.path) for place in places):
            if not places:
                raise NotUnderTheirTerritoryError(
                    "Place them at a territory first, then choose what they can see.",
                    territory_id=str(territory.pk),
                )
            raise NotUnderTheirTerritoryError(
                f"{territory.display_name} is not under {places[0].display_name}. "
                "They can only see territories under their own.",
                territory_id=str(territory.pk),
            )
    # THE ADMIN PANEL'S TICKS ARE WHOSE PEOPLE A TERRITORY ADMIN MANAGES (TB1),
    # not records, so the Admin panel need not run there.
    below = [
        t for t in wanted if _is_below_the_organisation(t) and grant.app_id != AppCode.ADMIN
    ]
    running = set(
        TerritoryApp.objects.filter(
            territory_id__in=[t.pk for t in below], app_id=grant.app_id
        ).values_list("territory_id", flat=True)
    )
    for territory in below:
        if territory.pk not in running:
            raise AppNotRunningHereError(
                f"{_app_names_of([grant.app_id])} does not run at {territory.display_name}, "
                "so nobody can see its records there. Assign it there first.",
                app=grant.app_id,
                territory_id=str(territory.pk),
            )
    grant.view_territories.all().delete()
    MembershipAppViewTerritory.objects.bulk_create(
        [
            MembershipAppViewTerritory(
                app_access=grant, territory=territory, created_by_user_id=actor.user_id
            )
            for territory in wanted
        ]
    )


@transaction.atomic
def set_can_see(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str,
    territory_ids: list[uuid.UUID],
) -> Membership:
    """
    "Can see records of": EXACTLY these territories, under their place, in
    one app. A tick gives that territory only. Refused, naming it, for a
    territory beside or above their own, or where the app does not run;
    another organisation's is a 404; the
    Admin panel is never ticked (it has no territory records). Somebody pending
    has no grant to tick yet: they are given it once they have joined.
    """
    person, grant = _places_grant(actor, organization, person_id, app, admin_panel=True)
    # A territory admin's own ticks are set from above, never by themselves (TB1).
    if person.pk == actor.pk and is_territory_admin(actor):
        raise OwnTicksFromAboveError
    _assert_ticks_within_reach(actor, territory_ids)
    _write_ticks(actor, organization, grant, territory_ids)
    return person


def _assert_own_access_unchanged(
    grant: MembershipAppAccess,
    role: str,
    position: uuid.UUID | None,
    can_see: list[uuid.UUID] | None,
) -> None:
    """One's own Edit sends the whole form: everything but the name must be as it is."""
    held = grant.roles.values_list("role__code", flat=True).first()
    ticked = set(grant.view_territories.values_list("territory_id", flat=True))
    if (
        role != held
        or position != grant.position_id
        or (can_see is not None and set(can_see) != ticked)
    ):
        raise OwnAppAccessError


@transaction.atomic
def update_app_user(
    *,
    actor: Membership,
    organization: Organization,
    app: str,
    person_id: uuid.UUID,
    first_name: str,
    last_name: str,
    email: str,
    role: str,
    position: uuid.UUID | None = None,
    can_see: list[uuid.UUID] | None = None,
) -> Membership | Invitation:
    """
    AN APP'S OWN EDIT (the owner, 2026-11-24: DMS settings -> Users -> Edit):
    the person's basic information AND their role in this app, in one save.

    EXACTLY TWO EXISTING ACTS in one transaction, so their rules hold and
    cannot drift: `update_person_details()` (the Admin panel's Edit -- a
    member's email is how they sign in and is refused if changed, C25) and
    `change_app_role()` (the app tile's Edit -- the role must fit where they
    are placed). Never the owner, who holds every app by rule
    (`OwnerHoldsEveryAppError`); 404 for somebody not holding the app.

    ONLY SOMEBODY WHOSE ROLE IS BELOW THE ACTOR'S, given only a role below it
    (the owner, 2026-12-23). On their own row somebody corrects their name:
    their role, position and what they can see are changed by somebody above.

    NOT WHERE THEY WORK (the owner, 2026-12-15): a person's territory is given
    and taken on the territory's People tab only, so Edit cannot move anybody.
    """
    person = _person_for_app_action(actor, organization, person_id, app)
    grant = _held_grant(person, app) if isinstance(person, Membership) else None
    if grant is None and not person.app_grants.filter(app_id=app).exists():
        raise not_found("App")
    is_self = person.pk == actor.pk
    if is_self:
        _assert_own_access_unchanged(grant, role, position, can_see)
    else:
        _assert_role_below_yours(actor, person, app)

    update_person_details(
        actor=actor,
        organization=organization,
        person_id=person_id,
        first_name=first_name,
        last_name=last_name,
        email=email,
        inside_app=True,
    )
    if is_self:
        return person
    # The role AND the position (step 5): changing somebody's position is
    # this Edit (the owner, 2026-11-27).
    person = change_app_role(
        actor=actor,
        organization=organization,
        person_id=person_id,
        app=app,
        role=role,
        position=position,
        inside_app=True,
    )
    # WHAT THEY CAN SEE (T4), when the form sends it -- exactly these ticks.
    if can_see is not None:
        if isinstance(person, Invitation):
            if can_see:
                raise PendingPersonCannotBePlacedError
        else:
            set_can_see(
                actor=actor,
                organization=organization,
                person_id=person_id,
                app=app,
                territory_ids=can_see,
            )
    return person


@transaction.atomic
def remove_from_app(
    *, actor: Membership, organization: Organization, person_id: uuid.UUID, app: str
) -> None:
    """
    AN APP'S OWN DELETE (the owner, 2026-11-24: DMS settings -> Users ->
    Delete): take the app away -- `unassign_app()`, the app tile's Unassign --
    and nothing else. A member stays in the organisation with their other apps.

    A PENDING PERSON LEFT HOLDING NO APP IS CANCELLED: somebody added from the
    app and removed from it again has nothing left to be invited to, and an
    empty invitation would sit in the Admin panel's Users as a person nobody
    meant to add. One holding another app keeps their invitation.
    """
    _assert_role_below_yours(
        actor, _person_for_app_action(actor, organization, person_id, app), app
    )
    person = unassign_app(
        actor=actor, organization=organization, person_id=person_id, app=app, inside_app=True
    )
    if isinstance(person, Invitation) and not person.app_grants.exists():
        person.delete()


@transaction.atomic
def remove_person(*, actor: Membership, organization: Organization, person_id: uuid.UUID) -> None:
    """
    Take somebody out of this organization.

    NOT "delete the user" (C24). Their account lives in the control database
    and may belong to other organizations; what goes is the MEMBERSHIP. Their
    name therefore stays on what they did --- an enquiry raised by A. Fernandes
    still says so after she leaves, because it references a person who still
    exists.

    For somebody who never accepted, this is simply cancelling the invitation:
    there is no account yet and nothing references them.
    """
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person)

    if isinstance(person, Membership) and person.is_owner:
        # Checked here as well as hidden in the UI: an organization with no
        # owner has nobody who could appoint one (C14), and a request does not
        # have to come from our menu.
        raise OwnerProtectedError
    # Only people under the actor, never themselves (the owner, 2026-12-23; Q68).
    _assert_under_you(actor, person)

    person.delete()


@transaction.atomic
def set_person_status(
    *, actor: Membership, organization: Organization, person_id: uuid.UUID, status: str
) -> Membership:
    """
    Switch somebody off, or back on.

    MEMBERS ONLY. There is nothing to disable about an invitation --- it has
    been sent or it has not --- so this refuses rather than inventing a third
    state for a row that cannot hold one. C51 is what makes that clean: pending
    people are not memberships, so there is no `status` on them to misuse.

    Q17 settled what disabling costs somebody: simplejwt loads the user row on
    every request and refuses an inactive one, so it takes effect on their NEXT
    REQUEST rather than when their token expires.
    """
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person)

    if isinstance(person, Invitation):
        raise NotAnInvitationError

    if person.is_owner:
        # An organization whose owner is switched off has nobody who could
        # switch them back on.
        raise OwnerProtectedError
    # Only people under the actor, never themselves (the owner, 2026-12-23; Q68).
    _assert_under_you(actor, person)

    person.status = status
    person.save(update_fields=["status"])
    return person


@transaction.atomic
def _pending_invitation(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str | None = None,
) -> Invitation:
    """
    The outstanding invitation behind a row in the users list, or a refusal.

    THREE REFUSALS AND THEY ARE DIFFERENT (C56). An id from another
    dealership is 404 via `_assert_can_manage`, because a person the caller
    may not see must look like one who does not exist. An id belonging to
    somebody who has already accepted is 409, because the row is real and the
    screen is stale.

    Shared by resend and the link, so the two cannot disagree about who may
    act on whose invitation --- the kind of drift C54 found between two forms
    asking one question.
    """
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person, app)

    if not isinstance(person, Invitation):
        raise NotAnInvitationError

    return person


def invitation_for_link(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str | None = None,
) -> Invitation:
    """
    Fetch a pending invitation so its link can be shown again (C56).

    `app` (2026-12-16): an app's own Users page asks only for invitations into
    that app -- anything else is not found there.

    A READ, deliberately separate from `resend_invitation()`. Copying the
    link must not change the token --- an admin who presses Copy twice has
    sent one link to one person, and re-minting on read would invalidate the
    message they sent thirty seconds ago.
    """
    invitation = _pending_invitation(
        actor=actor, organization=organization, person_id=person_id, app=app
    )
    if app is not None:
        if not invitation.app_grants.filter(app_id=app).exists():
            raise not_found("User")
        _assert_role_below_yours(actor, invitation, app)
    return invitation


def resend_invitation(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    app: str | None = None,
) -> Invitation:
    """
    Send somebody's invitation again, with a fresh token and a new expiry.

    A NEW TOKEN, not the old one sent twice. The old one stops working, so an
    invitation forwarded to the wrong person cannot still be accepted after an
    admin has resent it to the right one.

    IT SENDS NO EMAIL. The delivery half of the invitation flow does not exist
    --- Phase 2 still owes invite-to-accept end to end --- so this refreshes
    the row and nothing leaves the building. That is deliberately not faked:
    the half this does is the half that has to be right, and a mocked send
    would make the gap invisible.
    """
    person = _pending_invitation(
        actor=actor, organization=organization, person_id=person_id, app=app
    )
    # An app's own Users page resends only invitations into that app (2026-12-16).
    if app is not None:
        if not person.app_grants.filter(app_id=app).exists():
            raise not_found("User")
        _assert_role_below_yours(actor, person, app)

    person.token = secrets.token_urlsafe(INVITATION_TOKEN_BYTES)
    person.expires_at = timezone.now() + INVITATION_LIFETIME
    person.save(update_fields=["token", "expires_at"])
    return person


# ---------------------------------------------------------------------------
# Accepting an invitation (C56).
#
# THERE IS NO EMAIL. The link is handed to the admin and delivered by hand ---
# pasted into a chat, read out, whatever the organisation already uses --- so
# the token in it IS the credential and nothing else guards the door. That is
# true of every "set your password" link ever sent; the only difference here is
# the channel, which is why `invitation_link()` is the one place the URL is
# built and why resending INVALIDATES rather than repeats (C56).
#
# NOT ORG-SCOPED, and it cannot be. Everything under /orgs/<slug>/ inherits
# `OrgScopedAPIView`, which verifies an active membership before the handler
# runs (C49) --- and the person holding this link is precisely somebody with no
# membership yet. So these two live at /api/v1/invitations/<token>/ and the
# token is the only thing that names the organisation.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AcceptResult:
    """
    What accepting created.

    `account_created` is False when the person already had an account and
    signed in to accept, which is the C1 case: one login spanning several
    organisations.
    """

    user: User
    organization: Organization
    membership: Membership
    account_created: bool


def invitation_link(invitation: Invitation) -> str:
    """
    The URL to hand to whoever is being invited.

    ONE PLACE, because the token is a credential and a second place that
    assembles this URL is a second place that can leak it into a log or build
    it against the wrong host. `FRONTEND_BASE_URL` is read from settings and
    must be set: a relative link pasted into a chat message is not a link at
    all, and defaulting to localhost in production would hand every new
    employee an address that only works on the server.
    """
    base = getattr(settings, "FRONTEND_BASE_URL", "") or ""
    if not base:
        # Loud, immediately, rather than returning something broken. This
        # project has lost hours three times to a setting that looked
        # configured and did nothing (BLACKLIST_AFTER_ROTATION, an ESLint
        # extglob, CSRF_TRUSTED_ORIGINS), and an invitation link is noticed
        # only by the person who cannot use it.
        raise ImproperlyConfigured(
            "FRONTEND_BASE_URL is not set, so no invitation link can be built. "
            "Set it to the origin the SPA is served from."
        )
    return f"{base.rstrip('/')}/invite/{invitation.token}"


@transaction.atomic
def accept_invitation(
    *,
    token: str,
    password: str | None = None,
    user: User | None = None,
) -> AcceptResult:
    """
    Redeem an invitation: create the account if there is not one, then join.

    `select_for_update` IS THE POINT OF THIS FUNCTION. A link clicked twice ---
    an impatient double click, a browser prefetching, a chat app unfurling a
    preview --- must not produce two memberships, and the unique constraint on
    (user, organization) would turn the second into an IntegrityError and a
    500. The row is locked before anything is read, so the second caller waits
    and then finds `accepted_at` set.

    TWO WAYS IN, and they are not interchangeable (C56):

    - No account for this address: `password` creates one.
    - An account exists: the caller must BE that account, already signed in.
      Setting a password here would be a password reset triggered by a link,
      which is the account takeover Q23 refuses from the admin side.

    EVERY RULE IS RE-CHECKED, not trusted from invite time. An invitation can
    sit for a week, and in that time the app can be unsubscribed or the
    address can be given a membership another way. So `_assert_email_free` and
    `_assert_grants_are_legal` both run again, and both refuse rather than
    quietly dropping what they cannot honour --- somebody who joins with less
    access than they were promised has nothing to tell them so.
    """
    try:
        invitation = (
            Invitation.objects.select_for_update()
            .select_related("organization")
            .get(token=token)
        )

    except (Invitation.DoesNotExist, DjangoValidationError, ValueError):
        # A token nobody holds is not bad input to report back on; it is an
        # invitation that does not exist for this caller. Same answer as a
        # token that was never minted at all.
        raise not_found("Invitation") from None

    if invitation.accepted_at is not None:
        raise InvitationAlreadyAcceptedError

    if invitation.expires_at <= timezone.now():
        raise InvitationExpiredError

    organization = invitation.organization
    email = User.objects.normalize_email(invitation.email).lower()

    # Somebody may have been added to this organisation by another route while
    # the invitation was outstanding. 409, with the invitation left unspent, so
    # an admin can see both rows and cancel one.
    _assert_email_free(organization, email, excluding_invitation=invitation.id)

    invited_grants = list(invitation.app_grants.select_related("role", "position").all())
    grants = [(grant.app_id, grant.role) for grant in invited_grants]
    # WHERE ON THE CHART they join (2026-11-25): the invitation carries it, and
    # the grant takes it at accept time (re-checked by `grant_app_access()`).
    positions = {grant.app_id: grant.position for grant in invited_grants}
    # Re-checked like the rest. An invitation has no place (C83), so its apps
    # are organisation-wide: an organisation-level role each.
    _assert_grants_are_legal(organization, None, grants)

    existing = User.objects.filter(email__iexact=email).first()

    if existing is not None:
        if user is None or not user.is_authenticated:
            raise InvitationNeedsSignInError
        if user.pk != existing.pk:
            raise InvitationWrongAccountError
        account = existing
        account_created = False
    else:
        if user is not None and user.is_authenticated:
            # Signed in as somebody who is not the invited address, and the
            # invited address has no account at all. Accepting would attach
            # this organisation to the wrong person.
            raise InvitationWrongAccountError
        if not password:
            # The serializer asks for it too, but this function has to be
            # callable from a shell and a test, so the rule lives here as well.
            raise InvalidInputError(
                field_errors=[
                    FieldError(
                        field="password",
                        code="required",
                        detail="Choose a password to finish setting up your account.",
                    )
                ]
            )
        account = User.objects.create_user(
            email=email,
            password=password,
            first_name=invitation.first_name,
            last_name=invitation.last_name,
        )
        account_created = True

    membership = Membership.objects.create(
        user=account,
        organization=organization,
        status=MembershipStatus.ACTIVE,
        # NO `role`, NO `unit` (C72 step 2d-2): where they sit and whether they
        # administer are the grants below. `role` takes its column default.
        #
        # NOT the owner. An owner is founded with the organisation and never
        # invited into it (C41) --- `invite_person` refuses the role outright,
        # so `is_owner` stays NULL here and the one-owner constraint is
        # untouched.
        is_owner=None,
        created_by_user_id=invitation.invited_by_id,
    )

    # WHERE THEY WILL WORK (TC1): the invitation's territory, checked again --
    # it may have closed, or stopped running an app, in the week since.
    # Otherwise nowhere yet: a territory is assigned once they have joined.
    place = invitation.territory
    if place is not None:
        if place.status != UnitStatus.ACTIVE:
            raise InvitationTerritoryGoneError(
                f"{place.display_name} has closed since you were invited. Ask whoever "
                "invited you for a new link."
            )
        for app, _role in grants:
            if not runs_at(place, app):
                raise InvitationTerritoryGoneError(
                    f"{place.display_name} no longer runs {_app_names_of([app])}. Ask "
                    "whoever invited you for a new link."
                )
    for app, role in grants:
        grant_app_access(
            membership=membership,
            app=app,
            role=role,
            territories=[place] if place else [],
            actor_id=invitation.invited_by_id,
            position=positions.get(app),
        )
    # NO ADMINISTRATION FROM AN INVITATION (C83): an invitation is a person,
    # and being made an admin is done once they have joined.

    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at", "updated_at"])

    return AcceptResult(
        user=account,
        organization=organization,
        membership=membership,
        account_created=account_created,
    )


# ---------------------------------------------------------------------------
# THE ROLE BUILDER (C72 piece 5; the owner, 2026-11-20, as Zoho's New Role):
# Admins and Roles -> Roles -> Add Role.
# ---------------------------------------------------------------------------

# Names people already see on the Roles tab for the built-in rows, in both
# spellings: a custom role must not look like one of them in a picker.
_BUILT_IN_PANEL_ROLE_NAMES = {
    "organization owner",
    "organisation owner",
    "organization admin",
    "organisation admin",
}


# THE ROLE BUILDER IS PER APP (2026-11-28: DMS settings -> Roles, "like the
# Admin panel"; SMS's too, 2026-12-24): one set of functions and ONE set of
# rules for every app on the section tree. The Admin panel's names below stay,
# as the same functions with `app=AppCode.ADMIN`.

# What an app's custom role may not be named, beyond the app's own roles (read
# from the table): the built-in rows people see that are not role rows.
_EXTRA_BUILT_IN_NAMES = {
    AppCode.ADMIN: _BUILT_IN_PANEL_ROLE_NAMES,
    AppCode.DMS: {"owner"},
    AppCode.SMS: {"owner"},
}
_CUSTOM_ROLE_LEVEL = {
    AppCode.ADMIN: RoleLevel.ORG,
    # A DMS or SMS role says WHAT, the territory WHERE: its level decides nothing
    # (C82 amended, "only app roles"), so a made role is simply unit-level.
    AppCode.DMS: RoleLevel.UNIT,
    AppCode.SMS: RoleLevel.UNIT,
}


def create_admin_role(
    *,
    actor: Membership,
    organization: Organization,
    name: str,
    description: str,
    permissions: list[str],
) -> Role:
    """New Role on the Admin panel's Roles tab: `create_app_role()` for the Admin panel."""
    return create_app_role(
        actor=actor,
        organization=organization,
        app=AppCode.ADMIN,
        name=name,
        description=description,
        permissions=permissions,
    )


def update_admin_role(
    *,
    actor: Membership,
    organization: Organization,
    code: str,
    name: str,
    description: str,
    permissions: list[str],
) -> Role:
    """Edit Role on the Admin panel: `update_app_role()` for the Admin panel."""
    return update_app_role(
        actor=actor,
        organization=organization,
        app=AppCode.ADMIN,
        code=code,
        name=name,
        description=description,
        permissions=permissions,
    )


def delete_admin_role(*, actor: Membership, organization: Organization, code: str) -> None:
    """Delete Role on the Admin panel: `delete_app_role()` for the Admin panel."""
    delete_app_role(actor=actor, organization=organization, app=AppCode.ADMIN, code=code)


@transaction.atomic
def move_app_role(
    *, actor: Membership, organization: Organization, app: str, code: str, up: bool
) -> None:
    """
    MOVE UP / MOVE DOWN (the owner, 2026-12-23), in the Admin panel and in DMS:
    one of the organisation's own roles goes to the other side of its neighbour
    in the order. Whoever holds a role may give, change and move only those
    below it, so:

    - the role must be below the actor's own (`_own_app_role()`, 403);
    - it never passes a role that is not -- the actor's own (403), or anybody
      could raise a role over themselves;
    - the built-in roles stay first: they are not in this list.

    THE NEIGHBOUR IS THE NEXT ROLE THE ACTOR SEES (R2): one order for the whole
    organisation, but a territory's people do not see another territory's
    roles. The moved role passes any between, whose own order never changes.

    Every role is numbered 1, 2, 3 again, so roles made before there was an
    order (all 100) get their own place on the first move. The rows are LOCKED:
    two people moving at once swap one after the other.
    """
    # Locked before anything else reads them, and ordered FROM the locked rows:
    # a plain read could still see the order as it was before the other move.
    roles = sorted(
        Role.objects.select_for_update()
        .filter(organization_id=organization.id, app_id=app)
        .order_by("pk"),
        key=role_rank,
    )
    role = _own_app_role(organization, app, code, actor)
    seen = roles
    if app in TERRITORY_ROLE_APPS:
        visible = set(
            Role.objects.filter(roles_seen_q(actor, organization), pk__in=[r.pk for r in roles])
            .values_list("pk", flat=True)
        )
        seen = [r for r in roles if r.pk in visible]
    at = seen.index(role)
    to = at - 1 if up else at + 1
    if not 0 <= to < len(seen):
        raise RoleCannotMoveError
    neighbour = seen[to]
    if not is_below_own_role(actor, neighbour):
        raise RoleNotBelowYoursError("A role cannot move above your own.")
    roles.remove(role)
    roles.insert(roles.index(neighbour) + (0 if up else 1), role)
    for place, other in enumerate(roles, start=1):
        if other.display_order != place:
            other.display_order = place
            other.save(update_fields=["display_order", "updated_at"])


#: A NEW ROLE STARTS LAST (the owner, 2026-12-23): above nobody until somebody
#: moves it up. Moving numbers an app's roles 1, 2, 3, so this is after
#: them all; several new ones share it, the oldest first.
_NEW_ROLE_ORDER = 30_000


@transaction.atomic
def create_app_role(
    *,
    actor: Membership,
    organization: Organization,
    app: str,
    name: str,
    description: str,
    permissions: list[str],
    territory: uuid.UUID | None = None,
    shared: bool = False,
) -> Role:
    """
    Make one of this organisation's own roles for `app` (the Admin panel's
    Roles tab, DMS settings -> Roles).

    Every rule is `_checked_app_role()`'s, shared with Edit Role. The role
    belongs to this organisation only (`organization_id`); its code is
    generated (`<app>.custom_<hex>`), so it can never collide with a built-in.

    R2 (a territory app): it belongs to a territory (`_role_home()`) -- the
    owner chooses (default the organisation), anybody else's goes to their
    own -- and may be `shared` only at the organisation.
    """
    home = _role_home(actor, organization, app, territory)
    name, chosen = _checked_app_role(
        actor=actor,
        organization=organization,
        app=app,
        name=name,
        permissions=permissions,
        territory_id=home,
        shared=shared,
    )

    role = Role.objects.create(
        code=f"{app}.custom_{uuid.uuid4().hex[:12]}",
        name=name,
        app_id=app,
        level=_CUSTOM_ROLE_LEVEL[app],
        summary=description.strip(),
        organization_id=organization.id,
        territory_id=home,
        shared=shared,
        display_order=_NEW_ROLE_ORDER,
        created_by_user_id=actor.user_id,
        updated_by_user_id=actor.user_id,
    )
    RolePermission.objects.bulk_create(
        [
            RolePermission(role=role, permission=permission, created_by_user_id=actor.user_id)
            for permission in chosen
        ]
    )
    return role


@transaction.atomic
def update_app_role(
    *,
    actor: Membership,
    organization: Organization,
    app: str,
    code: str,
    name: str,
    description: str,
    permissions: list[str],
    shared: bool | None = None,
) -> Role:
    """
    Edit Role: one of this organisation's own roles for `app` gets a new name,
    description and permission list (the list REPLACES the old one).

    THE SAME RULES AS NEW ROLE (`_checked_app_role()`), because an edited role
    is saved exactly like a new one -- an Edit that skipped a rule would be the
    way round it. The name may stay its own.

    "Never beyond your own access" reads the WHOLE new list, not only what was
    added: you may not save a role more powerful than you are, even by
    renaming one.

    Whoever holds the role gets the new permissions on their next request --
    permissions are read from the role, never copied onto the person.

    R2: its territory is fixed once made; `shared` (None: unchanged) may change
    on the organisation's own. Switching it off stops new giving -- whoever
    holds it keeps it (the owner, 2026-12-17).
    """
    role = _own_app_role(organization, app, code, actor)
    shared = role.shared if shared is None else shared
    name, chosen = _checked_app_role(
        actor=actor,
        organization=organization,
        app=app,
        name=name,
        permissions=permissions,
        keeping=role,
        territory_id=role.territory_id,
        shared=shared,
    )
    if app == AppCode.ADMIN:
        _assert_role_stays_where_held(role, chosen)

    role.name = name
    role.summary = description.strip()
    role.shared = shared
    role.updated_by_user_id = actor.user_id
    role.save(update_fields=["name", "summary", "shared", "updated_by_user_id", "updated_at"])

    # Only what changed: a permission kept keeps its row (and who added it).
    wanted = {permission.id: permission for permission in chosen}
    current = set(role.role_permissions.values_list("permission_id", flat=True))
    role.role_permissions.exclude(permission_id__in=wanted).delete()
    RolePermission.objects.bulk_create(
        [
            RolePermission(role=role, permission=permission, created_by_user_id=actor.user_id)
            for permission_id, permission in wanted.items()
            if permission_id not in current
        ]
    )
    return role


def _assert_role_stays_where_held(role: Role, chosen: list[Permission]) -> None:
    """
    Edit Role may not make a role organisation-only while somebody below the
    organisation holds it (the owner, 2026-12-16) -- the way round "never given
    below the organisation". Refused naming how many.
    """
    adding = sorted({p.label.lower() for p in chosen if p.organisation_only})
    if not adding:
        return
    below = (
        MembershipAppTerritory.objects.filter(app_access__roles__role=role)
        .exclude(territory__depth=1)
        .values("app_access__membership")
        .distinct()
        .count()
    )
    if below:
        raise OrganisationOnlyRoleError(
            f"{role.name} is held by {_counted(below, 'person', 'people')} below the "
            f"organisation, so it cannot include {', '.join(adding)} -- only for the whole "
            "organisation.",
            role=role.code,
        )


@transaction.atomic
def delete_app_role(
    *, organization: Organization, app: str, code: str, actor: Membership | None = None
) -> None:
    """
    Delete Role: one of this organisation's own roles for `app`, REFUSED
    WHILE ANYBODY HOLDS IT (409, `RoleInUseError`).

    "Holds" is both kinds of person:

    - a MEMBER, through their grant (`MembershipAppRole`);
    - a PENDING person, through their invitation (`InvitationAppGrant`).

    Both point at the role with PROTECT. Counting only one of them would send
    the other into the database's refusal -- a `ProtectedError`, an
    IntegrityError, which the handler logs as an error and answers with a
    generic "conflicts with the current state" that tells the admin nothing.
    (Revert-checked: without the invitation count, the pending-person test
    gets exactly that.)

    An ACCEPTED invitation's grant is a spent offer: accepting copied it into
    the member's own grant, which is what is counted. Those rows go with the
    role, or PROTECT would make a role nobody holds undeletable forever.

    THE ROLE ROW IS LOCKED FIRST. A grant being written at the same moment
    checks its foreign key against that row and waits, so nobody can be given
    the role between the count and the delete.

    R2: a territory app's role only by somebody who may edit it (`actor`).
    """
    role = _own_app_role(organization, app, code, actor)

    members = (
        MembershipAppRole.objects.filter(role=role)
        .values("app_access__membership")
        .distinct()
        .count()
    )
    pending = InvitationAppGrant.objects.filter(
        role=role, invitation__accepted_at__isnull=True
    ).count()
    if members or pending:
        people = members + pending
        held_by = "1 person" if people == 1 else f"{people} people"
        waiting = f" ({pending} pending)" if pending else ""
        raise RoleInUseError(
            f"{role.name} is held by {held_by}{waiting}. Take the role away from them first.",
            role_id=str(role.id),
            members=members,
            pending=pending,
        )

    InvitationAppGrant.objects.filter(role=role, invitation__accepted_at__isnull=False).delete()
    role.delete()  # its RolePermission rows cascade


def _own_app_role(
    organization: Organization, app: str, code: str, actor: Membership | None = None
) -> Role:
    """
    The role Edit / Delete Role named, LOCKED for the rest of the transaction.

    LOOKED UP THROUGH `roles_for_organization()`: another organisation's role
    is not found (404), however well its code is known. A built-in role IS
    found -- everybody sees it on the Roles list -- and refused for what it is
    (409). The owner is not a role row at all ("owner" is the list's code for
    the rule), so it is refused the same way.

    R2 (a territory app, `actor` required): a role the actor may not see is
    not found (404); one they see but may not change -- the organisation's
    shared role, seen from a territory -- is 403 (`SharedRoleReadOnlyError`).

    EVERY APP: only a role BELOW the actor's own is theirs to edit, delete or
    move (the owner, 2026-12-23), or somebody could widen the very role they
    hold.
    """
    if code == "owner":
        raise BuiltInRoleUnchangeableError
    roles = roles_for_organization(organization.id).select_for_update().filter(
        app_id=app, code=code
    )
    if actor is None:
        raise ValueError(f"Changing a {app} role needs the actor.")
    if app in TERRITORY_ROLE_APPS:
        roles = roles.filter(roles_seen_q(actor, organization))
    role = roles.first()
    if role is None:
        raise not_found("Role")
    if role.is_built_in:
        raise BuiltInRoleUnchangeableError
    if app in TERRITORY_ROLE_APPS and not may_edit_role(actor, role):
        raise SharedRoleReadOnlyError
    if not is_below_own_role(actor, role):
        raise RoleNotBelowYoursError("You can only change a role below your own.")
    return role


def _role_home(
    actor: Membership, organization: Organization, app: str, territory_id: uuid.UUID | None
) -> uuid.UUID | None:
    """
    WHERE A NEW ROLE BELONGS (R2, the owner 2026-12-18): None for an app whose
    roles have no territory (a territory named there is refused). In a
    territory app: the owner's goes to the territory they choose -- of this
    organisation (404) and running the app -- or the organisation by default;
    anybody else's goes to the territory they work at (naming another is
    404), and somebody placed nowhere builds none.
    """
    if app not in TERRITORY_ROLE_APPS:
        if territory_id is not None:
            raise InvalidInputError(
                field_errors=[
                    FieldError(
                        field="territory",
                        code="invalid",
                        detail="This app's roles do not belong to a territory.",
                    )
                ]
            )
        return None
    root = Territory.objects.root_for(organization)
    if actor.is_owner:
        if territory_id is None:
            return root.pk
        [place] = _territories_of(organization, [territory_id])
        _assert_app_runs_at(app, [place])
        return place.pk
    where = works_at(actor)
    if where is None:
        raise RoleHasNoTerritoryError
    if territory_id is not None and territory_id != where:
        raise not_found("Territory")
    return where


def _checked_admin_role(
    *,
    actor: Membership,
    organization: Organization,
    name: str,
    permissions: list[str],
    keeping: Role | None = None,
) -> tuple[str, list[Permission]]:
    """The Admin panel's: `_checked_app_role()` with `app=AppCode.ADMIN`."""
    return _checked_app_role(
        actor=actor,
        organization=organization,
        app=AppCode.ADMIN,
        name=name,
        permissions=permissions,
        keeping=keeping,
    )


def _checked_app_role(
    *,
    actor: Membership,
    organization: Organization,
    app: str,
    name: str,
    permissions: list[str],
    keeping: Role | None = None,
    territory_id: uuid.UUID | None = None,
    shared: bool = False,
) -> tuple[str, list[Permission]]:
    """
    EVERY RULE A SAVED ROLE OBEYS -- New Role's and Edit Role's, in every app,
    from one place, so a rule added later binds both. Checked here because a
    request does not have to come from the grid:

    - a name;
    - only THIS APP's permissions that are on the section tree (C79) -- for
      DMS, its held modules' old codes cannot be given;
    - at least one;
    - RULE 5: anything on a page needs that page's View;
    - NEVER BEYOND THE BUILDER'S OWN ACCESS: a role cannot grant what its
      builder does not hold (the owner holds everything by rule);
    - a name not already used by this organisation's roles for the app (its
      own or the built-in ones), nor the owner's row. `keeping` is the role
      being edited, which may keep its own name.
    - R2, a territory app (`territory_id` is where the role belongs): the name
      is unique PER TERRITORY, never a built-in's, and never a SHARED
      organisation role's when the role belongs below the organisation;
      `shared` only at the organisation, and a role is not shared under a name
      any territory already uses.

    Returns the cleaned name and the permission rows. Saves nothing.
    """
    name = name.strip()
    if not name:
        raise InvalidInputError(
            field_errors=[FieldError(field="name", code="required", detail="Enter a role name.")]
        )

    codes = list(dict.fromkeys(permissions))
    if not codes:
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="permissions", code="required", detail="Tick at least one permission."
                )
            ]
        )

    chosen = list(Permission.objects.filter(code__in=codes, app_id=app, section__isnull=False))
    if len(chosen) != len(codes):
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="permissions",
                    code="invalid",
                    detail="Only this app's own permissions can be given.",
                )
            ]
        )

    viewed = {p.section_id for p in chosen if p.action_id == VIEW_ACTION}
    if any(p.section_id not in viewed for p in chosen):
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="permissions",
                    code="needs_view",
                    detail="Anything on a page needs that page's View too.",
                )
            ]
        )

    if not actor.is_owner and not set(codes) <= permissions_for(actor):
        raise RoleBeyondOwnAccessError

    others = roles_for_organization(organization.id).filter(app_id=app, name__iexact=name)
    if keeping is not None:
        others = others.exclude(pk=keeping.pk)
    if app in TERRITORY_ROLE_APPS:
        root = root_id_of(organization)
        if shared and territory_id != root:
            raise InvalidInputError(
                field_errors=[
                    FieldError(
                        field="shared",
                        code="invalid",
                        detail="Only an organisation role can be shared with territories.",
                    )
                ]
            )
        clash = Q(organization_id__isnull=True) | Q(territory_id=territory_id)
        if territory_id != root:
            clash |= Q(territory_id=root, shared=True)
        if shared and others.filter(territory_id__isnull=False).exclude(territory_id=root).exists():
            raise RoleNameTakenError(
                f"A territory already has a role named {name}, so it cannot be shared under "
                "that name."
            )
        others = others.filter(clash)
    elif shared:
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="shared",
                    code="invalid",
                    detail="This app's roles are not shared with territories.",
                )
            ]
        )
    taken = {n.lower() for n in _EXTRA_BUILT_IN_NAMES.get(app, set())}
    if name.lower() in taken or others.exists():
        raise RoleNameTakenError

    return name, chosen


# ---------------------------------------------------------------------------
# ASSIGN ADMIN (the owner, 2026-11-23, from Zoho's): Admins and Roles -> Admins
# -> Assign Admin, or a custom role's panel -> Assign Users. Several people, one
# Admin panel role.
# ---------------------------------------------------------------------------


def _assert_may_give_role(actor: Membership, role: Role) -> None:
    """
    GIVING A ROLE, from Assign Admin and Manage Roles, and INSIDE an app (DMS
    settings -> Add User, Edit). Not from the Admin panel's Assign users and app
    tile: whoever may use those gives any app role to other people (the owner,
    2026-12-23), never to themselves.

    1. BELOW THE GIVER'S OWN (the owner, 2026-12-23) -- never an equal one;
    2. NEVER BEYOND THEIR OWN ACCESS (2026-11-23): a role may sit low in the
       order and still hold something strong, so its permissions are asked too.

    The owner is above every role and holds everything.
    """
    if actor.is_owner:
        return
    if not is_below_own_role(actor, role):
        raise RoleNotBelowYoursError
    if not {p.code for p in role.permissions.all()} <= permissions_for(actor):
        raise RoleBeyondOwnAccessError(
            "You cannot give a role with permissions you do not hold yourself."
        )


@transaction.atomic
def assign_admin_role(
    *,
    actor: Membership,
    organization: Organization,
    person_ids: list[uuid.UUID],
    role_code: str,
) -> None:
    """
    Give each of these people the same Admin panel role -- Organization Admin
    or one of the organisation's own (C89) -- at the organisation's root.

    ALL OR NOTHING: one transaction, so one person who cannot be given it means
    nobody is.

    THE ROLE:
    - looked up through `roles_for_organization()`, Admin panel roles only:
      another organisation's role, a DMS role, "owner" or a made-up code is not
      found (404);
    - BELOW THE GIVER'S OWN, AND NEVER BEYOND THEIR ACCESS (403,
      `_assert_may_give_role()`): so only the owner makes an Organization
      Admin.

    EACH PERSON, refused with the reason (409) unless they are:
    - somebody the actor may manage (404 otherwise, as everywhere);
    - a member who has joined -- not a pending invitation (C83);
    - not the owner, who holds everything by rule;
    - holding no Admin panel role yet -- one per person; Assign Admin only
      ADDS, changing one is the admin row's Manage Roles;
    - not placed at a dealership: an Admin panel role reaches the whole
      organisation (C89), which `grant_app_access()` also refuses (C27).
    """
    if not person_ids:
        raise InvalidInputError(
            field_errors=[FieldError(field="users", code="required", detail="Pick somebody.")]
        )
    if len(set(person_ids)) != len(person_ids):
        raise InvalidInputError(
            field_errors=[
                FieldError(field="users", code="duplicate", detail="Name each person once.")
            ]
        )

    role = (
        roles_for_organization(organization.id)
        .filter(app_id=AppCode.ADMIN, code=role_code)
        .prefetch_related("permissions")
        .first()
    )
    if role is None:
        raise not_found("Role")
    _assert_may_give_role(actor, role)

    root = Territory.objects.root_for(organization)
    for person_id in person_ids:
        person = find_person(organization, person_id)
        _assert_can_manage_person(actor, person)
        if isinstance(person, Invitation):
            raise AdminNotJoinedError
        if person.is_owner:
            raise OwnerHoldsEveryAppError
        if admin_panel_role(person) is not None:
            raise AlreadyAnAdminError

        # THE ROLE SITS WHERE THEY WORK (TB1, 2026-12-16): at their one
        # territory, which must run the Admin panel; a role with anything
        # organisation-only only at the organisation (`grant_app_access()`).
        # Somebody placed nowhere is placed at the organisation first, in every
        # app they hold -- one territory per person.
        where = person_territory(person)
        if where is None:
            _place_person(person, root, actor.user_id)
            where = root
        grant_app_access(
            membership=person,
            app=AppCode.ADMIN,
            role=role,
            territories=[where],
            actor_id=actor.user_id,
        )


# ---------------------------------------------------------------------------
# MANAGE ROLES / UNASSIGN (the owner, 2026-11-23): an admin's row on the Admins
# tab -> ⋮. Change the one Admin panel role somebody holds, or take it away.
# ---------------------------------------------------------------------------


def _admin_to_act_on(
    actor: Membership, organization: Organization, person_id: uuid.UUID
) -> tuple[Membership, Role]:
    """
    The admin Manage Roles / Unassign names, and the role they hold -- after
    every refusal both share, in this order:

    - somebody the actor may not manage, or not in this organisation: 404;
    - the owner (holds everything by rule; nothing to change): 409;
    - somebody holding no Admin panel role (use Assign Admin): 409;
    - THE ACTOR THEMSELVES (the owner's choice, 2026-11-23): 409 -- taking
      your own role away locks you out with no way back;
    - somebody whose CURRENT role is not below the actor's (the owner,
      2026-12-23), or grants more than the actor holds (2026-11-23): 403 -- or
      an "Application Admin" with `unassign_admin` could strip a full
      Organization Admin. The owner may act on anybody.
    """
    person = find_person(organization, person_id)
    _assert_can_manage_person(actor, person)
    if isinstance(person, Invitation):
        raise NotAnAdminError
    if person.is_owner:
        raise OwnerHoldsEveryAppError
    current = admin_panel_role(person)
    if current is None:
        raise NotAnAdminError
    if person.pk == actor.pk:
        raise OwnAdminRoleError
    _assert_under_you(actor, person)
    return person, current


@transaction.atomic
def change_admin_role(
    *,
    actor: Membership,
    organization: Organization,
    person_id: uuid.UUID,
    role_code: str,
) -> Membership:
    """
    Manage Roles: replace the Admin panel role somebody holds (one per person,
    C89) -- every `_admin_to_act_on()` refusal, then the new role the same way
    Assign Admin checks it: an Admin panel role of this organisation's (404
    otherwise), below the actor's own and within their access (403). Their grant
    stays at the root; the role row records who changed it (Q71).
    """
    person, _current = _admin_to_act_on(actor, organization, person_id)

    role = (
        roles_for_organization(organization.id)
        .filter(app_id=AppCode.ADMIN, code=role_code)
        .prefetch_related("permissions")
        .first()
    )
    if role is None:
        raise not_found("Role")
    _assert_may_give_role(actor, role)

    # Where they work, as Assign Admin (TB1): the new role must fit there.
    where = person_territory(person)
    grant_app_access(
        membership=person,
        app=AppCode.ADMIN,
        role=role,
        territories=[where] if where else [],
        actor_id=actor.user_id,
    )
    return person


@transaction.atomic
def unassign_admin_role(
    *, actor: Membership, organization: Organization, person_id: uuid.UUID
) -> Membership:
    """
    Unassign: take somebody's Admin panel role away -- every
    `_admin_to_act_on()` refusal first. They stay a member with every other
    app; they leave the Admins tab, and their role's count drops. Their next
    request no longer carries the role's permissions.
    """
    person, _current = _admin_to_act_on(actor, organization, person_id)
    revoke_app_access(membership=person, app=AppCode.ADMIN)
    return person
