"""
Failures specific to founding an organization and joining one.

Each subclasses a category from `shared.exceptions`, so
`config.exception_handler` already knows the status code and nothing here
imports DRF. Named after the business situation rather than the HTTP shape:
`ActivationCodeSpentError`, not `SignupConflict`.
"""

from __future__ import annotations

from core.permissions.models import AppCode
from shared.exceptions import AuthorizationError, ConflictError, FieldError, InvalidInputError


class ActivationCodeInvalidError(InvalidInputError):
    """
    No such code.

    422, NOT 404, and the frontend decided this before the backend existed.
    404 would be defensible --- a code is a secret and an unknown one should
    not be distinguishable from somebody else's --- but there is no scoping
    here to leak: codes belong to nobody until they are spent. The submitted
    value is simply not valid input, which is what 422 means.

    THE `code` STRING IS THE CONTRACT, not the status. The frontend switches
    on it to choose its own wording, so these three strings match
    `shell/api/signup.ts` exactly. A rename here is a silent fallback to a
    generic message there, which is the whole cost C43 took on.
    """

    code = "activation_code_invalid"
    message = "That activation code is not valid."


class ActivationCodeSpentError(ConflictError):
    """
    The code was real and has already founded an organization.

    DELIBERATELY DISTINGUISHED FROM "invalid" (C14). Login is vague on purpose
    because an attacker is guessing; this is the opposite situation --- you
    handed this code to this customer, so telling them it is already used
    answers their question instead of generating a support call.
    """

    code = "activation_code_used"
    message = "That activation code has already been used."


class ActivationCodeExpiredError(ConflictError):
    """
    The code was real, unspent, and is past its expiry.

    A THIRD STATE THE FRONTEND DOES NOT YET HANDLE. C14 named two --- invalid
    and already used --- because expiry was Q20 and unanswered at the time.
    Q20 chose 90 days (C47), so this is now reachable, and `signup.ts` has no
    case for the string: the signup screen will show its generic fallback
    rather than "your code expired, ask for a new one". Worth a line of
    frontend copy, and deliberately not folded into `invalid` --- telling a
    customer their real code is invalid is the support call C14 set out to
    avoid.
    """

    code = "activation_code_expired"
    message = "That activation code has expired."


class EmailAlreadyRegisteredError(ConflictError):
    """
    Somebody already signs in with this address.

    SIGNUP REFUSES RATHER THAN ATTACHING A NEW ORGANIZATION TO THE EXISTING
    ACCOUNT, and that is a security decision, not a limitation. Signup is
    unauthenticated: anybody holding a valid activation code could otherwise
    create an organization owned by an address they do not control. They would
    not gain access --- they do not have the password --- but they would have
    founded an organization in somebody else's name, and the real owner would
    discover it by surprise.

    An existing user founding a SECOND organization is a real case (C27: a
    dealership wanting other apps founds its own organization, same account,
    one login). It is a different flow, because it must happen while signed in.
    """

    code = "email_taken"
    message = "An account with that email address already exists. Sign in instead."


class OrganizationNameUnusableError(InvalidInputError):
    """
    The name produces no usable slug, or no database name that fits.

    MySQL caps an identifier at 64 characters (C46), and `db_name` is derived
    from the slug, so a long name is caught HERE --- on write, with a message
    about the name --- rather than at provisioning time, where it would surface
    as a failed Celery task nobody is watching.
    """

    code = "organization_name_unusable"
    message = "That organisation name cannot be used."


class TerritoryNameTakenError(ConflictError):
    """
    Another territory in this organization -- of any kind -- has this name.

    ONE NAME PER ORGANIZATION ACROSS EVERY KIND, because the unique constraint
    is on (organization, name) and the tree is one tree (C72). A region called
    "Chennai" and a dealership called "Chennai" would read identically in every
    picker that lists both, and a person placed at the wrong one sees the wrong
    records.
    """

    code = "territory_name_taken"
    message = "Another territory already uses that name."


class TerritoryPlacementError(ConflictError):
    """
    That kind of territory cannot sit there (C72).

    The rule is one table in `services.py`: dealers at the top; branches only
    inside a dealer; warehouses at the top, in a dealer or in a branch. No
    regions (2026-12-22), no sub-dealers yet (Q57).

    409, the state answer: the request is well-formed and the caller may
    arrange territories -- it is the TREE that refuses this arrangement. A
    parent in another organization is not this error; it is a 404, because the
    caller cannot see it.
    """

    code = "territory_placement_not_allowed"
    message = "That kind of territory cannot be placed there."


class RoleNotInAppError(ConflictError):
    """
    A grant's role must belong to the grant's app (C72): no DMS role on a CRM
    grant. The database cannot compare the role row's app with the grant row's,
    so `grant_app_access()` refuses it.
    """

    code = "role_not_in_app"
    message = "That role does not belong to that app."


class TerritoryIsTheOrganisationError(ConflictError):
    """
    The root of the tree is the organisation itself, and is not arranged.

    It cannot be moved -- there is nothing above it -- and it is not renamed
    here: it shows the organisation's name and stores none of its own, so
    renaming the organisation is the only way its name changes. 409, the state
    answer: the caller may arrange territories, just not this one.
    """

    code = "territory_is_the_organisation"
    message = "That is the organisation itself; it cannot be moved or renamed here."


class TerritoryMoveIntoItselfError(ConflictError):
    """
    A territory cannot be moved inside itself or anything under it.

    Moving North under Delhi, which sits under North, would make North its own
    ancestor and cut the branch off the tree. Treebeard refuses it too; this
    says so in our vocabulary before treebeard's exception can become a 500.
    """

    code = "territory_move_into_itself"
    message = "A territory cannot be moved inside itself."


# ---------------------------------------------------------------------------
# DMS settings -> Territory Management (the owner, 2026-11-24). Any kind of
# territory, with the details a dealership has today (C82 amended: every
# territory may carry a code, GSTIN, PAN and an Active / Closed status). The
# dealer-named errors above stay for the Admin panel's Dealers screen until it
# goes (Q79: a later step).
# ---------------------------------------------------------------------------


class TerritoryCodeTakenError(ConflictError):
    """Another territory in DMS's tree already uses this code -- of any kind."""

    code = "territory_code_taken"
    message = "Another territory already uses that code."


class TerritoryGstinRequiredError(InvalidInputError):
    """
    A dealer needs its GSTIN, as it always has (the owner's rule for
    dealerships: a GST-registered place of business). The other kinds may
    carry one and need not. A field error, so the form shows it on the field.
    """

    code = "validation_failed"
    message = "A dealer needs its GSTIN."

    def __init__(self) -> None:
        super().__init__(
            field_errors=[
                FieldError(field="gstin", code="required", detail="A dealer needs its GSTIN.")
            ]
        )


class TerritoryAlreadyClosedError(ConflictError):
    """The territory is already closed (C63). Closing twice is a conflict, not a no-op."""

    code = "territory_already_closed"
    message = "That territory is already closed."


class TerritoryAlreadyOpenError(ConflictError):
    """The territory is already open."""

    code = "territory_already_open"
    message = "That territory is already open."


# ---------------------------------------------------------------------------
# Assigning people to territories (the owner, 2026-11-24): a territory's People
# tab and DMS Users -> Edit.
# ---------------------------------------------------------------------------


class PendingPersonCannotBePlacedError(ConflictError):
    """
    Somebody who has not joined yet has no place to change: an invitation sits
    nowhere (C83). They are assigned to territories once they have joined.
    """

    code = "pending_person_cannot_be_placed"
    message = "They have not joined yet. Assign them to a territory once they have."


# ---------------------------------------------------------------------------
# APPS PER TERRITORY (T3, the owner 2026-12-12). Each refusal NAMES what is in
# the way -- the territories, the app, the counts -- so the admin knows what to
# change first (as Delete territory's refusals do). These replace the old
# "a territory's people hold DMS only" rule (`OtherAppsHeldError`).
# ---------------------------------------------------------------------------


class AppNotRunningHereError(ConflictError):
    """Somebody placed, or a record filed, at a territory where that app is not switched on."""

    code = "app_not_running_here"
    message = "That app does not run at this territory. Assign it there first."


class AppAlreadyRunsHereError(ConflictError):
    code = "app_already_runs_here"
    message = "That app already runs at this territory."


class AppNotRunByParentError(ConflictError):
    """A territory's apps are always among its parent's: a branch runs only what its dealer runs."""

    code = "app_not_run_by_parent"
    message = "A territory can only run apps its parent territory runs."


class AppRunsBelowError(ConflictError):
    """Switching an app off at a parent while a territory below still runs it."""

    code = "app_runs_below"
    message = "A territory below this one still runs that app. Remove it from there first."


class AppInUseHereError(ConflictError):
    """Switching an app off while people are placed there in it, or its records are filed there."""

    code = "app_in_use_here"
    message = "People or records are still here in that app. Move them first."


class MoveLosesAppError(ConflictError):
    """A move under a parent that does not run one of the territory's apps."""

    code = "parent_lacks_app"
    message = "The new parent territory does not run every app this territory runs."


class AppRunsAtTerritoriesError(ConflictError):
    """Unsubscribing from an app while any territory still runs it."""

    code = "app_runs_at_territories"
    message = "Territories still run this app. Remove it from them first."


class TerritoryHasChildrenError(ConflictError):
    """
    DELETE REFUSES A TERRITORY WITH TERRITORIES UNDER IT (the owner,
    2026-11-24): move or delete them first (Edit -> Parent territory). Nothing
    moves that the admin did not move themselves.
    """

    code = "territory_has_children"
    message = "Move or delete the territories under it first (Edit -> Parent territory)."


class TransferToItselfError(ConflictError):
    """Delete's records and people must go to ANOTHER territory."""

    code = "transfer_to_itself"
    message = "Choose another territory to transfer its records and people to."


class AlreadyInTerritoryError(ConflictError):
    """They already work at this territory."""

    code = "already_in_territory"
    message = "They already work at that territory."


# ---------------------------------------------------------------------------
# ONE TERRITORY PER PERSON, NO MOVING (the owner, 2026-12-15). A person sits at
# one territory at most in each app; to go elsewhere they are removed (which
# drops every tick) and assigned again. "Can see records of" ticks only what is
# under their own territory -- never beside it or above it.
# ---------------------------------------------------------------------------


class OneTerritoryOnlyError(ConflictError):
    """A grant written with more than one place: a person sits at one territory at most."""

    code = "one_territory_only"
    message = "A person works at one territory only."


class AlreadyPlacedError(ConflictError):
    """Assign users for somebody already placed elsewhere in this app -- remove them there first."""

    code = "already_placed"
    message = "They already work at another territory. Remove them there first."


class NotUnderTheirTerritoryError(ConflictError):
    """A "Can see records of" tick beside or above the person's own territory, or with none."""

    code = "not_under_their_territory"
    message = "They can only see territories under their own."


class PlacedElsewhereError(ConflictError):
    """
    One app of a person written at a territory their other apps are not at
    (the owner, 2026-12-16): a person sits at ONE territory, the same in every
    app they hold, or at none. Placing a person moves every app at once.
    """

    code = "placed_elsewhere"
    message = "Every app a person holds is at the same territory."


class HoldsAppNotRunHereError(ConflictError):
    """
    Placing somebody at a territory that does not run one of the apps they
    hold (the owner, 2026-12-16): they hold only apps their territory runs.
    """

    code = "holds_app_not_run_here"
    message = "They hold an app that does not run at that territory."


class InvitationTerritoryGoneError(ConflictError):
    """
    Accepting an invitation whose territory has closed, or stopped running one
    of its apps, since it was sent (TC1). Says which; nothing is created.
    """

    code = "invitation_territory_gone"
    message = "The territory you were invited to can no longer take you."


class PeerAdminError(AuthorizationError):
    """
    A territory admin acting on another admin at their OWN territory (the
    owner, 2026-12-16, Q140): peers may not edit, deactivate, delete, unassign
    or re-role each other -- only somebody above them may. 403: they can see
    the person, and the answer is still no.
    """

    code = "peer_admin"
    message = "Only somebody above you can change another admin at your territory."


class OwnTicksFromAboveError(AuthorizationError):
    """A territory admin choosing their own "Can see records of" (2026-12-16): set from above."""

    code = "own_ticks_from_above"
    message = "What you can see is chosen by somebody above you."


class OwnTerritoryReadOnlyError(AuthorizationError):
    """
    A territory admin changing the territory they work at (TB1, the owner
    2026-12-16): it defines what they may do, so only somebody above changes it.
    """

    code = "own_territory_read_only"
    message = "Your own territory is changed by somebody above you."


class OrganisationOnlyRoleError(ConflictError):
    """
    An Admin panel role holding an organisation-only permission (turning apps
    on, building roles, Add User -- `Permission.organisation_only`) given, or
    kept, below the organisation (the owner, 2026-12-16). Names them.
    """

    code = "organisation_only_role"
    message = "That role has permissions only for the whole organisation."


class AdminSitsAtTheRootError(ConflictError):
    """
    Taking somebody whose Admin panel role is for the whole organisation (it
    holds an organisation-only permission -- Organisation admin always does)
    away from the organisation: the role sits there and nowhere else. Unassign
    it first. (A territory admin may be removed: their role then reaches
    nobody, TB1.)
    """

    code = "admin_sits_at_the_root"
    message = "They hold an Admin panel role for the whole organisation. Unassign it first."


class AppNotHeldError(AuthorizationError):
    """
    The caller has not been given the app this address belongs to (the owner,
    2026-12-24): no active grant for it, or the organisation is not subscribed.

    403 and named: they are a member here and know the app exists (the
    organisation's apps are no secret), so the honest answer is which app.
    """

    code = "app_not_held"

    def __init__(self, app: str) -> None:
        super().__init__(f"You have not been given {AppCode(app).label}.", app=app)


class UnitClosedError(AuthorizationError):
    """
    The caller works at a dealership that has been closed (C63).

    403 AND NOT 404, which is the opposite of every other scope refusal here --
    and the difference is who is asking. A 404 hides a record from somebody who
    should not know it exists; this person works here, knows the branch exists,
    and watched it close. Hiding the organisation from them would produce the
    exact screen C58 was written to remove: a correct password, and a message
    saying their access was removed when it was not.

    NOT 401 EITHER. 401 means "authenticate and try again", which sends them to
    the sign-in page to retype a password that is perfectly good -- so they
    would loop. 403 leaves them signed in, where the shell can say what
    actually happened.

    NOTHING WAS WRITTEN TO THEIR MEMBERSHIP to make this true. It is computed
    from the dealership's status on every request, which is what makes
    reopening restore exactly what was there before.
    """

    code = "unit_closed"
    message = "Your dealership has been closed. Contact your administrator."


class OwnerProtectedError(ConflictError):
    """
    The owner cannot be removed, disabled, or demoted.

    An organization with no owner has nobody who could appoint one (C14), so
    this is not a permission question --- not even the owner themselves may do
    it, and no amount of standing makes it allowed. Changing who the owner is
    is a TRANSFER, which is Q23 and does not exist yet.

    THE FRONTEND ALREADY HIDES THESE CONTROLS. This exists because a request
    does not have to come from our menu.
    """

    code = "owner_protected"
    message = "The owner cannot be removed. Transfer ownership to somebody else first."


class PersonEmailTakenError(ConflictError):
    """
    Somebody in this organization already has this address.

    PER ORGANIZATION, not globally: one person may belong to several
    organizations with one account (C1, C27), so a global check would refuse
    an invitation to somebody who already works somewhere else on the platform.
    """

    code = "email_taken"
    message = "That email address already belongs to someone in this organisation."


class SignInAddressLockedError(ConflictError):
    """
    An accepted address is how somebody signs in, and an admin may not change it.

    Editable only while an invitation is outstanding (C25). Once somebody has
    accepted, changing their address from an admin screen is an account
    takeover with extra steps --- the real flow is the person changing it
    themselves with confirmation sent to the new address, which is Q23 and
    does not exist.
    """

    code = "sign_in_address_locked"
    message = "A sign-in address can only be changed while an invitation is outstanding."


class DealerScopedAppError(ConflictError):
    """
    A dealer-scoped person was granted an app that does not understand dealerships.

    C27. DMS is the only unit-aware app (C5), so somebody scoped to one
    dealership holding CRM would see EVERY dealership's customers --- CRM does
    no unit filtering and has no column to filter on. A dealership wanting
    other apps founds its own organization and subscribes; same account, one
    login.

    REFUSED HERE AS WELL AS HIDDEN IN THE FORM. The invite dialog disables the
    other apps once a dealership is picked, and that is a convenience, not the
    rule (C19).
    """

    code = "dealer_scoped_app"
    # EVERY TERRITORY BELOW THE ORGANISATION since 2026-11-24 (the owner), not
    # only dealerships: a region's, branch's or warehouse's people hold DMS only.
    message = "Somebody placed at a territory can only be given DMS."


class RoleScopeMismatchError(ConflictError):
    """
    An org-level role was given to a dealer-scoped person, or the reverse.

    `Role.level` says which one a role is for (C7, C32). A dealer-scoped person
    holding Group operations would act across every dealership, which is the
    scoping undone; an organization-wide person holding Sales representative
    would be scoped to a dealership they do not have.
    """

    code = "role_scope_mismatch"
    message = "That role cannot be held at that scope."


class NotAnInvitationError(ConflictError):
    """
    An invitation action was aimed at somebody who has already accepted.

    Resending is the obvious one: there is nothing to resend to a person who
    is already a member, and the request is almost certainly a stale screen.
    """

    code = "not_an_invitation"
    message = "That person has already accepted their invitation."


class OwnerRoleNotGivenError(ConflictError):
    """
    An app's Owner role (DMS Owner, 2026-12-17) belongs to the organisation's
    owner alone, given at sign-up. Nobody else is given it -- they get the
    app's Admin role, or one of the organisation's own.
    """

    code = "owner_role_not_given"
    message = (
        "That role is the owner's alone. Give the app's Admin role or one of your own instead."
    )


class AdministrationNotGrantableError(ConflictError):
    """
    A payload asked for Administration as if it were a product.

    It is not granted and never has an `AppAccess` row --- the check constraint
    refuses one, and `AppSubscription` refuses to sell it (C44). Administration
    comes from standing, or from a role that grants `admin.*` permissions
    (C40), and `/me` builds that entry rather than reading it.

    REFUSED RATHER THAN IGNORED. A caller sending this is working from the
    wrong model of how administration is conferred, and silently dropping the
    entry would leave them believing it had been granted.
    """

    code = "administration_not_grantable"
    message = "Administration is not an app that can be granted."


class AppNotYetInUseError(ConflictError):
    """
    Disable or Enable was aimed at an app of somebody who has not joined.

    Their apps wait on the invitation and open nothing until they accept, so
    there is nothing to switch off -- Edit or Unassign it instead.
    """

    code = "app_not_yet_in_use"
    message = "They have not joined yet, so their apps cannot be disabled. Unassign it instead."


class AppNotSubscribedError(ConflictError):
    """
    An app was granted that this organization does not pay for.

    THE OTHER HALF OF C16, and it was missing. A grant says this person may
    open the app; `billing.AppSubscription` says the organization bought it.
    Both are required, and `/me` already refuses to open an app whose
    subscription has lapsed --- but nothing stopped the grant being created in
    the first place, so an admin could hand out an app nobody had bought and
    the only symptom was a launcher tile that never became clickable.

    NOT `AuthorizationError`. The caller may well hold `admin.user.update`;
    it is the organization's billing state that does not allow this, which is
    what `ConflictError` is for --- resubmitting the same request after
    subscribing would succeed.
    """

    code = "app_not_subscribed"
    message = "This organisation has not subscribed to that app."


class InvitationExpiredError(ConflictError):
    """
    The link is past `expires_at`.

    NOT 404. An expired invitation is a real one whose window has closed, and
    telling the holder so is what lets them ask for another --- answering "no
    such invitation" would send them to an admin who can see it sitting in the
    list, which is the support call this message prevents.

    The remedy is Resend, which mints a fresh token (C56), so this is a state
    the caller can get out of without anybody re-entering their details.
    """

    code = "invitation_expired"
    message = "This invitation has expired. Ask whoever invited you for a new link."


class InvitationAlreadyAcceptedError(ConflictError):
    """
    The link has been redeemed.

    A LINK IS A ONE-TIME CREDENTIAL and this is the second click. Usually the
    same person pressing back, or a browser prefetching -- so the wording is
    about the account existing rather than about anything going wrong.

    `accept_invitation()` reads the row `FOR UPDATE` before checking, so two
    simultaneous clicks cannot both pass: the second waits, then lands here.
    """

    code = "invitation_already_accepted"
    message = "This invitation has already been accepted. Sign in instead."


class InvitationNeedsSignInError(ConflictError):
    """
    The invited address already has an account, so there is no password to set.

    ONE LOGIN SPANS ORGANISATIONS (C1, C27), so somebody invited into a second
    one already has credentials. Letting this link set a password would be a
    password reset for an existing account with no proof of who is holding the
    link -- an account takeover with extra steps (Q23 refuses the same thing
    from the admin side).

    So they sign in, and accepting is then a single authenticated request.

    NOT `AuthenticationError`/401. The frontend's 401 handling bounces to the
    sign-in screen, which would drop the token out of the URL and lose the
    invitation; this is a state the accept screen explains in place, with the
    token still in hand.
    """

    code = "invitation_needs_sign_in"
    message = "This address already has an account. Sign in to accept the invitation."


class InvitationWrongAccountError(ConflictError):
    """
    Somebody is signed in as a different person from the one invited.

    The likely case is entirely innocent and will happen constantly: an admin
    pastes a link to check it while signed in as themselves. Accepting on the
    signed-in account instead would silently add the WRONG PERSON to the
    organisation, with the invitation consumed and nothing to show what
    happened.

    So it refuses and says which address the invitation is for.
    """

    code = "invitation_wrong_account"
    message = "This invitation is for a different email address. Sign out to accept it."


class AppAlreadyHeldError(ConflictError):
    """
    Assign app named an app the person already has (C83, Assign app).

    Assigning ADDS an app; it never replaces one. Changing the role somebody
    holds in an app is that app tile's Edit, a separate act -- doing it here
    would let "give them CRM" quietly demote them in DMS.
    """

    code = "app_already_held"
    message = "This person already has that app. Change their role from its tile instead."


class OwnerHoldsEveryAppError(ConflictError):
    """
    Assign app named the owner, who holds every app by rule (C72 step 2c) --
    a grant would be a second copy of what they already hold.
    """

    code = "owner_holds_every_app"
    message = "The owner already holds every app."


class RoleNameTakenError(ConflictError):
    """
    New Role (the role builder, C72 piece 5): this organisation already has a
    role by that name in the Admin panel -- its own, or a built-in one. Two
    roles people cannot tell apart in a picker are a mistake waiting to happen.
    """

    code = "role_name_taken"
    message = "A role with that name already exists."


class RoleBeyondOwnAccessError(AuthorizationError):
    """
    New Role: the role would grant something its builder does not hold
    (C72 piece 5's safety rule). Nobody builds a role more powerful than
    themselves -- or they could make one and have it given to them.
    """

    code = "role_beyond_own_access"
    message = "You cannot build a role with permissions you do not hold yourself."


class RoleNotBelowYoursError(AuthorizationError):
    """
    ROLES ARE ORDERED, highest first -- the Admin panel's and DMS's (the owner,
    2026-12-23): you give, change and move only roles BELOW your own in that
    app, and act only on people whose role is below it -- never equal. The
    owner is above every role. `is_below_own_role()` decides.
    """

    code = "role_not_below_yours"
    message = "You can only give a role below your own."


class OwnAppAccessError(ConflictError):
    """
    Nobody gives THEMSELVES an app, or changes their own role in one (the
    owner, 2026-12-23) -- from the Admin panel, where somebody may give any DMS
    role to other people, or inside the app, where only their name is theirs.
    """

    code = "own_app_access"
    message = "You cannot change your own access. Ask somebody above you."


class RoleCannotMoveError(ConflictError):
    """Move up on the first custom role, or Move down on the last one."""

    code = "role_cannot_move"
    message = "This role cannot move any further."


class BuiltInRoleUnchangeableError(ConflictError):
    """
    Edit Role / Delete Role named Organization Owner or Organization Admin.
    Built-in roles are Xpredict's, shared by every organisation (C28, C88):
    nobody edits or deletes them. 409 rather than 404 -- the caller can see
    the role, it is the role's nature that refuses.
    """

    code = "built_in_role_unchangeable"
    message = "Built-in roles cannot be changed or deleted."


class RoleInUseError(ConflictError):
    """
    Delete Role: somebody still holds the role -- a member through their grant,
    or a pending person through their invitation. Both point at the role with
    PROTECT, so deleting it anyway would be a database refusal: an
    IntegrityError, which the handler logs as an error and answers with a
    generic 409 that tells the admin nothing. Take the role away from them
    first.

    The message is built by the service with the counts.
    """

    code = "role_in_use"
    message = "Somebody still holds this role. Take it away from them first."


class AlreadyAnAdminError(ConflictError):
    """
    Assign Admin named somebody who already holds an Admin panel role (C89: one
    per person). Assign Admin only ADDS, like Assign applications; changing
    somebody's role is the admin row's Manage Roles.
    """

    code = "already_an_admin"
    message = "This person already holds an Admin panel role."


class AdminNotJoinedError(ConflictError):
    """
    Assign Admin named a pending person. Nobody is made an admin before they
    have joined (C83): an invitation sits nowhere and administers nothing.
    """

    code = "admin_not_joined"
    message = "They have not joined yet. Make them an admin once they have."


class AdminAtDealershipError(ConflictError):
    """
    Assign Admin named somebody placed at a dealership. Every Admin panel role
    reaches the whole organisation (C89), so giving one would quietly widen a
    dealership's person to everybody's people; C27 refuses it in
    `grant_app_access()` too, in its own words. Place them organisation-wide
    first.
    """

    code = "admin_at_dealership"
    message = "Somebody placed at a territory cannot hold an Admin panel role."


class NotAnAdminError(ConflictError):
    """
    Manage Roles / Unassign named somebody who holds no Admin panel role. There
    is nothing to change or take away; giving them one is Assign Admin.
    """

    code = "not_an_admin"
    message = "This person holds no Admin panel role. Use Assign Admin to give them one."


class OwnAdminRoleError(ConflictError):
    """
    Manage Roles / Unassign on one's own row (the owner, 2026-11-23). Taking
    your own Admin panel role away locks you out of the Admin panel with no way
    back but somebody else; changing it is the same risk. Another admin does it.
    """

    code = "own_admin_role"
    message = "You cannot change your own admin role. Ask another admin."


# ---------------------------------------------------------------------------
# The position chart (C72's WHOSE; step 2, 2026-11-27), managed in
# the Admin panel -> Security & Controls -> Position (one chart per organisation
# since 2026-12-17). Shaped like the territory errors above.
# ---------------------------------------------------------------------------


class PositionNameTakenError(ConflictError):
    """Another position on this app's chart has this name (case-insensitively)."""

    code = "position_name_taken"
    message = "Another position already uses that name."


class PositionIsTheTopError(ConflictError):
    """
    The chart's top is the OWNER position (2026-11-27), which the owner holds by
    rule. It is not edited, moved or deleted, and NOBODY ELSE IS PLACED AT IT:
    a person holding DMS has a real position under it.
    """

    code = "position_is_the_top"
    message = "That is the Owner position: it cannot be changed, and only the owner holds it."


class PositionMoveIntoItselfError(ConflictError):
    """
    "Reports to" cannot be the position itself or anything under it: that would
    make it its own manager and cut the branch off the chart.
    """

    code = "position_move_into_itself"
    message = "A position cannot report to itself or to a position under it."


class PositionHasChildrenError(ConflictError):
    """
    Delete refuses a position with positions reporting to it: move them first
    (Edit -> Reports to). Nothing moves that the admin did not move.
    """

    code = "position_has_children"
    message = "Positions report to this one. Move them to another position first."


class PositionHeldError(ConflictError):
    """
    Delete refuses a position somebody holds -- or a pending invitation will
    give (the owner, 2026-11-25). Checked by name BEFORE the PROTECT foreign
    keys can fire, which would answer a generic 409 and log an error.
    """

    code = "position_held"

    def __init__(self, *, people: int, invitations: int) -> None:
        parts = []
        if people:
            parts.append(f"{people} {'person holds' if people == 1 else 'people hold'} it")
        if invitations:
            parts.append(
                f"{invitations} pending invitation{'' if invitations == 1 else 's'} "
                f"{'gives' if invitations == 1 else 'give'} it"
            )
        super().__init__(
            message=f"This position is in use: {' and '.join(parts)}. "
            "Give them another position first."
        )
        self.people = people
        self.invitations = invitations


class LocationNameTakenError(ConflictError):
    """Another location on this organisation's map has this name (case-insensitively)."""

    code = "location_name_taken"
    message = "Another location already uses that name."


class LocationIsTheTopError(ConflictError):
    """
    The map's top reads "All locations" and is not a place: it is not edited,
    moved or deleted, and no territory is assigned to it.
    """

    code = "location_is_the_top"
    message = "That is the top of the map: choose a location under it."


class LocationMoveIntoItselfError(ConflictError):
    """A location cannot move under itself or anything under it."""

    code = "location_move_into_itself"
    message = "A location cannot move under itself or a location under it."


class LocationHasChildrenError(ConflictError):
    """Delete refuses a location with locations under it: move or delete them first."""

    code = "location_has_children"
    message = "Locations sit under this one. Move or delete them first."


class LocationHasTerritoriesError(ConflictError):
    """
    Delete refuses a location territories are assigned to (the owner,
    2026-12-22): assign them elsewhere first. Checked by name before the
    PROTECT foreign key could fire.
    """

    code = "location_has_territories"

    def __init__(self, *, territories: int) -> None:
        super().__init__(
            message=f"{territories} {'territory is' if territories == 1 else 'territories are'} "
            "assigned to this location. Assign them to another location first."
        )
        self.territories = territories


class TerritoryHasNoLocationError(ConflictError):
    """
    A territory with no location gets no apps and no people (the owner,
    2026-12-22): assign it to a location in Geography first. The
    organisation's own box is not held up by it.
    """

    code = "territory_has_no_location"

    def __init__(self, *, territory: str) -> None:
        super().__init__(
            message=f"{territory} has no location yet. Assign it to one in Geography first."
        )


class AppTakesNoPositionError(ConflictError):
    """
    A position given for the Admin panel: it has no records for a reporting
    chart to filter, so it takes none (the owner, 2026-12-17). Every other app
    takes one from the organisation's chart.
    """

    code = "app_takes_no_position"
    message = "The Admin panel takes no position."


# --- R2: DMS roles belong to a territory (the owner, 2026-12-18) -------------


class RoleNotForThisTerritoryError(ConflictError):
    """
    A territory app's role given to somebody it does not fit
    (`role_fits_territory()`): a territory's role to somebody working
    elsewhere, the organisation's unshared role below the organisation, or
    anything but a built-in or shared role to somebody placed nowhere.
    """

    code = "role_not_for_this_territory"
    message = "That role belongs to another territory."


class SharedRoleReadOnlyError(AuthorizationError):
    """
    Edit / Delete Role on a role the viewer may see but not change: the
    organisation's shared role seen from a territory. Only the organisation
    edits it (R2).
    """

    code = "shared_role_read_only"
    message = "Only the organisation can change a shared role."


class RoleHasNoTerritoryError(ConflictError):
    """
    New Role from somebody placed nowhere: a role belongs to the territory its
    builder works at, and they work at none (R2).
    """

    code = "role_has_no_territory"
    message = "You work at no territory yet, so a role you build would belong nowhere."


class RoleNameClashAtTargetError(ConflictError):
    """
    Delete territory: its roles move to the transfer territory (R2, the owner
    2026-12-18), and one of their names is already used there. Refused before
    anything moves.
    """

    code = "role_name_clash_at_target"
    message = "A role of that name already exists at the territory chosen."
