"""
Shape and field-level validation for the Administration endpoints.

No business rules. A serializer says whether the request LOOKS like a request
to add a person; whether that address is already taken is the service's
question, because it needs the database and it needs a transaction.

THESE CLASSES ARE THE CONTRACT. C43 removed drf-spectacular, so the matching
TypeScript in `apps/web/src/shell/admin/api/*.ts` is hand-written and nothing
checks that the two agree. A renamed field here is a frontend change, and the
only thing that will tell you is a column going blank.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import serializers

from core.accounts.api.serializers import validate_password_strength


class AppGrantSerializer(serializers.Serializer):
    """
    One app somebody holds, and the role they hold it with.

    BOTH THE CODE AND THE NAME, which is a change from the fake. The list
    displays the name and the edit form matches the code; sending only the name
    made that form compare display strings to decide which role somebody
    already held --- it said so in a comment, and it breaks silently the first
    time a role is renamed.
    """

    app = serializers.CharField(read_only=True)
    role_code = serializers.CharField(read_only=True)
    role_name = serializers.CharField(read_only=True)
    # "active" or "disabled": the tile's Disabled badge and its Enable button.
    status = serializers.CharField(read_only=True)
    # Their place on the app's chart (step 5, 2026-11-27): the tile shows it,
    # and its Edit starts from it. Null where the app has no chart.
    position_id = serializers.UUIDField(read_only=True, allow_null=True)
    position_name = serializers.CharField(read_only=True, allow_null=True)


class AdminRoleSerializer(serializers.Serializer):
    """
    The Admin panel role somebody holds (C89): `code` matches the Roles tab's
    row ("owner" for the owner), `name` is what the screens call them.
    """

    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


class PlaceSerializer(serializers.Serializer):
    """A territory as the users list shows it: id and name."""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)


class OrgUserSerializer(serializers.Serializer):
    """
    One row of the Administration users list.

    A UNION OF TWO TABLES (C51), so `id` is a membership id for an active or
    disabled person and an INVITATION id for a pending one. `status` is what
    says which, and every write endpoint resolves it through `find_person()`.
    """

    id = serializers.UUIDField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.CharField(read_only=True)

    unit_id = serializers.UUIDField(read_only=True, allow_null=True)
    # The label as well as the id, because an id is not a name. The server does
    # this with a join, which is why the field exists at all -- the frontend
    # fake kept its own hardcoded map and reported `null` for any dealership
    # created in the session, which looks exactly like a scoping bug.
    unit_name = serializers.CharField(read_only=True, allow_null=True)

    role = serializers.CharField(read_only=True)
    # The Admin panel role they hold, by name (C89), or null. `role` above is
    # "admin" only for the built-in Organisation admin.
    admin_role = AdminRoleSerializer(read_only=True, allow_null=True)
    status = serializers.CharField(read_only=True)
    apps = AppGrantSerializer(many=True, read_only=True)

    # "organisation", "dealer", or null -- the FACT, not the words (C53). The
    # browser turns this into "Organisation admin" or "Dealer admin", because
    # there is no Role row for Administration and those strings are copy
    # describing a derived state.
    administers = serializers.CharField(read_only=True, allow_null=True)

    # The one territory they work at, in every app (2026-12-16), or null; and
    # the apps that run there, by code -- what Assign applications may give.
    territory = PlaceSerializer(read_only=True, allow_null=True)
    territory_apps = serializers.ListField(child=serializers.CharField(), read_only=True)
    # They work at the organisation itself (TB2): organisation-only roles fit only there.
    territory_is_root = serializers.BooleanField(read_only=True)
    # Why the viewer may not act on them (2026-12-23): "self", "peer",
    # "not_below", "more_than_you", or null -- the FACT; the screen has the words.
    why_not = serializers.CharField(read_only=True, allow_null=True)


class PositionChoiceSerializer(serializers.Serializer):
    """A position a form may give (step 5). Mirrors `PositionChoice` in the screens."""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    reports_to = serializers.CharField(read_only=True)


class AppGrantInputSerializer(serializers.Serializer):
    """
    One app being granted, and the role code to grant it with -- since
    2026-12-22 by placing somebody (a territory's Assign users,
    `PlacedAppSerializer`).
    """

    app = serializers.CharField(max_length=20)
    # A CODE, not a name. The backend owns the vocabulary (C19) and the form
    # sends what it was given in the catalogue.
    role = serializers.CharField(max_length=60)
    # The position on that app's chart (step 5, 2026-11-27): required for DMS,
    # refused for an app with no chart -- the services' rule.
    position = serializers.UUIDField(required=False, allow_null=True, default=None)


class AppRoleSerializer(serializers.Serializer):
    """The app tile's Edit: the new role code for that one app, and its position."""

    role = serializers.CharField(max_length=60)
    # The position on that app's chart (step 5, 2026-11-27): required for DMS,
    # refused for an app with no chart -- the services' rule.
    position = serializers.UUIDField(required=False, allow_null=True, default=None)


class _PersonOnlySerializer(serializers.Serializer):
    """
    A person -- first name, last name, email -- and nothing else (C83).

    REFUSED, NOT IGNORED. A stale screen still sending `role`, `unit_id` or
    `apps` must not believe it set them -- the same rule as asking for
    Administration in `apps` (C40).
    """

    #: Ends the refusal: "<what> takes first name, last name and email only."
    action_name: ClassVar[str]

    first_name = serializers.CharField(max_length=150, allow_blank=True)
    last_name = serializers.CharField(max_length=150, allow_blank=True)
    email = serializers.EmailField()

    def validate(self, attrs: dict) -> dict:
        unexpected = sorted(set(self.initial_data) - set(self.fields))
        if unexpected:
            raise serializers.ValidationError(
                dict.fromkeys(
                    unexpected, f"{self.action_name} takes first name, last name and email only."
                )
            )
        return attrs


class PersonDetailsSerializer(_PersonOnlySerializer):
    """
    Edit in the Admin panel (the owner, 2026-11-20): basic information only.
    Apps, place and standing each have their own action.
    """

    action_name = "Edit"


class InviteSerializer(_PersonOnlySerializer):
    """
    Add User in the Admin panel (C83, the owner 2026-11-20): a person -- first
    name, last name, email -- and nothing else. No role, no place, no apps:
    those are assigned afterwards, or by an app's own invite.
    """

    action_name = "Add User"


# ---------------------------------------------------------------------------
# Invitations: the link, and redeeming it (C56).
# ---------------------------------------------------------------------------


class InviteLinkSerializer(serializers.Serializer):
    """
    The link an admin copies and sends by hand.

    THIS IS A CREDENTIAL IN A RESPONSE BODY, which is why it has its own
    endpoint instead of riding along on the users list. The list is fetched on
    every visit to the screen; this is fetched when somebody presses Copy, so
    the token travels when it is asked for and nowhere else --- and there is
    one place to hang an audit record on the day C38's audit log arrives.
    """

    link = serializers.CharField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)


class InvitationPreviewSerializer(serializers.Serializer):
    """
    What the accept screen may show before anybody is authenticated.

    Deliberately thin --- see `selectors.invitation_preview`. The dealership,
    the apps and the role are all absent: they are the organisation's staffing
    arrangements, and the holder of a link does not need them to decide whether
    to accept.
    """

    organization_name = serializers.CharField(read_only=True)
    organization_slug = serializers.CharField(read_only=True)
    email = serializers.CharField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    is_accepted = serializers.BooleanField(read_only=True)
    requires_sign_in = serializers.BooleanField(read_only=True)
    invited_by = serializers.CharField(read_only=True)


class AcceptInvitationSerializer(serializers.Serializer):
    """
    What the accept form sends.

    THE PASSWORD IS OPTIONAL HERE AND THE SERVICE DECIDES. Somebody whose
    address already has an account signs in and sends nothing (C56); somebody
    new sends a password. A serializer cannot tell which case it is holding
    without hitting the database, and putting that query here would mean two
    places answering one question --- so this checks the shape and
    `accept_invitation()` checks the rule.

    VALIDATED AGAINST `AUTH_PASSWORD_VALIDATORS`, through the same helper
    signup uses. This was the first code path in the project to call them at
    all --- the setting had been in `base.py` since Phase 1 and nothing reached
    it --- which briefly meant an invited colleague was held to rules the owner
    who invited them was not. Signup calls it too now.
    """

    password = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate_password(self, value: str) -> str:
        # ONLY WHEN THERE IS ONE. An empty password is not a weak password: it
        # is somebody who already has an account and signed in to accept, and
        # `accept_invitation()` is what decides whether that is allowed.
        if not value:
            return value
        return validate_password_strength(value)


class AcceptResultSerializer(serializers.Serializer):
    """
    Where to go next, and whether an account was made along the way.

    `org_slug` is what the frontend navigates to. NO TOKEN FIELD --- accepting
    signs the person in through the same httpOnly cookies as login and signup
    (C12), so there is nothing here for JavaScript to hold.
    """

    org_slug = serializers.CharField(read_only=True)
    account_created = serializers.BooleanField(read_only=True)


class OwnerSerializer(serializers.Serializer):
    name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)


class OrganizationProfileSerializer(serializers.Serializer):
    """
    The Admin panel's Organization -> Profile page (C78). Read-only: the page
    shows what the platform stores and edits nothing. Mirrors
    `OrganizationProfile` in `shell/admin/api/organization.ts`.
    """

    name = serializers.CharField(read_only=True)
    slug = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    is_ready = serializers.BooleanField(read_only=True)
    owner = OwnerSerializer(read_only=True, allow_null=True)


class ApplicationSerializer(serializers.Serializer):
    """
    One row of the Admin panel's Applications page (C78). Mirrors
    `Application` in `shell/admin/api/applications.ts`.
    """

    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    active = serializers.BooleanField(read_only=True)
    members = serializers.IntegerField(read_only=True)
    owner = OwnerSerializer(read_only=True, allow_null=True)


class ApplicationMemberSerializer(serializers.Serializer):
    """
    One person in an app's panel on the Applications page (C78). Mirrors
    `ApplicationMember` in `shell/admin/api/applications.ts`.
    """

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    is_owner = serializers.BooleanField(read_only=True)
    role = serializers.CharField(read_only=True, allow_null=True)
    places = serializers.ListField(child=serializers.CharField(), read_only=True)


class PanelRoleSerializer(serializers.Serializer):
    """
    One row of the Admin panel's Roles tab (C78). Mirrors `PanelRole` in
    `shell/admin/api/roles.ts` -- hand-written on both sides (C43), so a
    renamed field here is an empty column there.
    """

    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    summary = serializers.CharField(read_only=True)
    built_in = serializers.BooleanField(read_only=True)
    users = serializers.IntegerField(read_only=True)
    modified_by = serializers.CharField(read_only=True, allow_null=True)
    # Whether the person ASKING may give it in Assign Admin (C89): it grants
    # nothing they do not hold. Greys the picker; the server checks again.
    grantable = serializers.BooleanField(read_only=True)
    # It holds an organisation-only permission (2026-12-16): never given below
    # the organisation. Greys people below it in Assign Admin; the server checks.
    organisation_only = serializers.BooleanField(read_only=True)
    # R2 (DMS's roles): whose role it is (null: built-in), its name, whether
    # the organisation shares it, and whether THE VIEWER may edit and delete it.
    territory_id = serializers.UUIDField(read_only=True, allow_null=True)
    territory_name = serializers.CharField(read_only=True, allow_null=True)
    shared = serializers.BooleanField(read_only=True)
    editable = serializers.BooleanField(read_only=True)
    # THE ORDER (Admin panel roles, the owner 2026-12-23): 1 is the highest,
    # null for the owner's row; whether it is below THE VIEWER's own role (they
    # give and change only those); which way they may move it.
    order = serializers.IntegerField(read_only=True, allow_null=True)
    below_yours = serializers.BooleanField(read_only=True)
    can_move_up = serializers.BooleanField(read_only=True)
    can_move_down = serializers.BooleanField(read_only=True)


class MoveRoleSerializer(serializers.Serializer):
    """Move up / Move down on a role's row."""

    direction = serializers.ChoiceField(choices=["up", "down"])


class NewPanelRoleSerializer(serializers.Serializer):
    """New Role (the role builder, C72 piece 5): what the form sends."""

    name = serializers.CharField(max_length=100)
    description = serializers.CharField(
        max_length=500, allow_blank=True, required=False, default=""
    )
    permissions = serializers.ListField(child=serializers.CharField(max_length=80))


class NewTerritoryRoleSerializer(NewPanelRoleSerializer):
    """
    New Role in an app whose roles belong to a territory (DMS, R2): where it
    belongs -- the owner's to choose, null for the organisation -- and whether
    the organisation shares it with territories.
    """

    territory = serializers.UUIDField(required=False, allow_null=True, default=None)
    shared = serializers.BooleanField(required=False, default=False)


class EditTerritoryRoleSerializer(NewPanelRoleSerializer):
    """Edit Role there: the territory is fixed once made; `shared` left out stays as it is."""

    shared = serializers.BooleanField(required=False)


class _BuilderActionSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    # "basic" (the fixed View / Create / Edit / Delete columns) or "special"
    # (More Permissions).
    kind = serializers.CharField(read_only=True)
    permission = serializers.CharField(read_only=True)
    # Only for the whole organisation (2026-12-16): the grid tags it.
    organisation_only = serializers.BooleanField(read_only=True)


class _BuilderRowSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    actions = _BuilderActionSerializer(many=True, read_only=True)


class _BuilderModuleSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    rows = _BuilderRowSerializer(many=True, read_only=True)


class _BuilderTemplateSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    permissions = serializers.ListField(child=serializers.CharField(), read_only=True)


class RoleBuilderSerializer(serializers.Serializer):
    """
    The New Role grid. Mirrors `RoleBuilder` in `shell/admin/api/roles.ts`.
    """

    modules = _BuilderModuleSerializer(many=True, read_only=True)
    templates = _BuilderTemplateSerializer(many=True, read_only=True)


class ManagedAppSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


class AssignAdminSerializer(serializers.Serializer):
    """Assign Admin: `{"users": [ids], "role": "<Admin panel role code>"}`."""

    users = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    role = serializers.CharField(max_length=60)


class ChangeAdminRoleSerializer(serializers.Serializer):
    """Manage Roles: `{"role": "<Admin panel role code>"}`."""

    role = serializers.CharField(max_length=60)


class AdminSerializer(serializers.Serializer):
    """
    One row of the Admin panel's Admins tab (C78). Mirrors `Admin` in
    `shell/admin/api/admins.ts` -- hand-written on both sides (C43).
    """

    id = serializers.UUIDField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    # "owner", "admin" or "custom" (C89) -- the tab's filter.
    role = serializers.CharField(read_only=True)
    admin_role = AdminRoleSerializer(read_only=True)
    status = serializers.CharField(read_only=True)
    apps_managed = ManagedAppSerializer(many=True, read_only=True)

