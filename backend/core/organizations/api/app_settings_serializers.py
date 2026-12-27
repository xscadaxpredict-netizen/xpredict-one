"""Shapes for an app's own Users & Roles pages. Field-level only; no rules live here."""

from __future__ import annotations

from rest_framework import serializers


class AppRoleSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


class PlaceSerializer(serializers.Serializer):
    """A territory somebody works at: id and name."""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)


class AppUserSerializer(serializers.Serializer):
    """
    One row of an app's settings -> Users. Mirrors `AppUser` in
    `frontend/apps/web/src/shared/app-settings/api.ts`.
    """

    id = serializers.UUIDField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    is_owner = serializers.BooleanField(read_only=True)
    role = AppRoleSerializer(read_only=True, allow_null=True)
    # Their position in this app (step 5): "Owner" for the owner, by rule.
    position = PlaceSerializer(read_only=True, allow_null=True)
    territories = serializers.ListField(child=serializers.CharField(), read_only=True)
    # The same places with their ids, for Edit's Territory field (2026-11-24).
    places = PlaceSerializer(many=True, read_only=True)
    # The territories ticked for them (T4): what they see beside their places.
    can_see = PlaceSerializer(many=True, read_only=True)
    status = serializers.CharField(read_only=True)
    access_status = serializers.CharField(read_only=True, allow_null=True)
    # Their role is below THE VIEWER's, so theirs to change; and the viewer's
    # own row, where only the name is (2026-12-23).
    below_yours = serializers.BooleanField(read_only=True)
    is_you = serializers.BooleanField(read_only=True)


class AppInviteSerializer(serializers.Serializer):
    """
    Add User in an app's settings (the owner, 2026-11-24): a person and their
    role in the app. The app itself is implied -- they are invited FROM it.

    REFUSED, NOT IGNORED, like the Admin panel's Add User: a request naming
    `app`, `unit_id` or `territories` must not believe it set them.
    """

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, allow_blank=True)
    email = serializers.EmailField()
    role = serializers.CharField(max_length=80)
    # Their position in the app (step 5, 2026-11-27): required -- the services' rule.
    position = serializers.UUIDField(required=False, allow_null=True, default=None)
    # Where they will work (TC1, 2026-12-16): required of anybody narrower than
    # the organisation -- the services' rule.
    territory = serializers.UUIDField(required=False, allow_null=True, default=None)

    def validate(self, attrs: dict) -> dict:
        unexpected = sorted(set(self.initial_data) - set(self.fields))
        if unexpected:
            raise serializers.ValidationError(
                dict.fromkeys(
                    unexpected,
                    "Add User takes first name, last name, email, role, position and territory "
                    "only.",
                )
            )
        return attrs


class InvitableRoleSerializer(serializers.Serializer):
    """A role Add User may give. Mirrors `InvitableRole` in `api.ts`."""

    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    summary = serializers.CharField(read_only=True)
    # R2: whose role it is (null: built-in) and whether the organisation shares
    # it -- a form placing somebody narrows the list to what fits there.
    territory_id = serializers.UUIDField(read_only=True, allow_null=True)
    shared = serializers.BooleanField(read_only=True)
    # Whether THE VIEWER may give it, and whether it is below their own role --
    # which says why not (2026-12-23). The server checks again.
    grantable = serializers.BooleanField(read_only=True)
    below_yours = serializers.BooleanField(read_only=True)


class AppUserEditSerializer(serializers.Serializer):
    """
    Edit in an app's settings (the owner, 2026-11-24): basic information AND
    their role in it -- the Admin panel's Edit plus the app tile's role change.

    REFUSED, NOT IGNORED: a request naming `app`, `status` or `territories`
    must not believe it set them. NO TERRITORY (the owner, 2026-12-15): where
    somebody works is given and taken on the territory's People tab only.
    """

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, allow_blank=True)
    email = serializers.EmailField()
    role = serializers.CharField(max_length=80)
    # Their position in the app (step 5): changing it is this Edit (the owner, 2026-11-27).
    position = serializers.UUIDField(required=False, allow_null=True, default=None)
    # WHAT THEY CAN SEE (T4): exactly these territories, under their place.
    # Left out, their ticks stay as they are.
    can_see = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True
    )

    def validate(self, attrs: dict) -> dict:
        unexpected = sorted(set(self.initial_data) - set(self.fields))
        if unexpected:
            raise serializers.ValidationError(
                dict.fromkeys(
                    unexpected,
                    "Edit takes first name, last name, email, role, position "
                    "and what they can see only.",
                )
            )
        return attrs
