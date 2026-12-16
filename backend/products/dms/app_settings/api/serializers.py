"""Shapes for DMS settings. Field-level only; no rules live here."""

from __future__ import annotations

from rest_framework import serializers


class AppRoleSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


# ---------------------------------------------------------------------------
# Position and Sharing -> Position (2026-11-27, position chart step 3).
# ---------------------------------------------------------------------------


class DmsPositionSerializer(serializers.Serializer):
    """
    One position of DMS's chart, for the chart and its side panel. A flat list
    in chart order -- each after the one it reports to -- built into the chart
    from `parent_id`. The top shows the organisation's name.
    """

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(source="display_name", read_only=True)
    description = serializers.CharField(read_only=True)
    share_with_peers = serializers.BooleanField(read_only=True)
    parent_id = serializers.UUIDField(read_only=True, allow_null=True)
    is_root = serializers.SerializerMethodField()
    people_count = serializers.IntegerField(read_only=True)

    def get_is_root(self, position) -> bool:
        return bool(position.is_root)


class DmsPositionWriteSerializer(serializers.Serializer):
    """
    New Position / Edit. `reports_to_id`: null = the organisation; LEFT OUT on
    Edit, it stays where it is (a new one moves it -- no separate Move).
    """

    name = serializers.CharField(max_length=200, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    share_with_peers = serializers.BooleanField(required=False, default=False)
    reports_to_id = serializers.UUIDField(required=False, allow_null=True)


class PositionPersonSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    role = AppRoleSerializer(read_only=True, allow_null=True)
    places = serializers.ListField(child=serializers.CharField(), read_only=True)
    access_status = serializers.CharField(read_only=True)


class PlaceSerializer(serializers.Serializer):
    """A territory somebody works at: id and name."""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)


class AppUserSerializer(serializers.Serializer):
    """
    One row of DMS settings -> Users. Mirrors `AppUser` in
    `frontend/apps/web/src/products/dms/app-settings/api.ts`.
    """

    id = serializers.UUIDField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    is_owner = serializers.BooleanField(read_only=True)
    role = AppRoleSerializer(read_only=True, allow_null=True)
    # Their DMS position (step 5): "Owner" for the owner, by rule.
    position = PlaceSerializer(read_only=True, allow_null=True)
    territories = serializers.ListField(child=serializers.CharField(), read_only=True)
    # The same places with their ids, for Edit's Territory field (2026-11-24).
    places = PlaceSerializer(many=True, read_only=True)
    # The territories ticked for them (T4): what they see beside their places.
    can_see = PlaceSerializer(many=True, read_only=True)
    status = serializers.CharField(read_only=True)
    access_status = serializers.CharField(read_only=True, allow_null=True)


class DmsInviteSerializer(serializers.Serializer):
    """
    Add User in DMS settings (the owner, 2026-11-24): a person and their DMS
    role. DMS itself is implied -- they are invited FROM DMS, so they get DMS.

    REFUSED, NOT IGNORED, like the Admin panel's Add User: a request naming
    `app`, `unit_id` or `territories` must not believe it set them.
    """

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, allow_blank=True)
    email = serializers.EmailField()
    role = serializers.CharField(max_length=80)
    # Their DMS position (step 5, 2026-11-27): required -- the services' rule.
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


class DmsEditSerializer(serializers.Serializer):
    """
    Edit in DMS settings (the owner, 2026-11-24): basic information AND their
    DMS role -- the Admin panel's Edit plus the app tile's role change.

    REFUSED, NOT IGNORED: a request naming `app`, `status` or `territories`
    must not believe it set them. NO TERRITORY (the owner, 2026-12-15): where
    somebody works is given and taken on the territory's People tab only.
    """

    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, allow_blank=True)
    email = serializers.EmailField()
    role = serializers.CharField(max_length=80)
    # Their DMS position (step 5): changing it is this Edit (the owner, 2026-11-27).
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
