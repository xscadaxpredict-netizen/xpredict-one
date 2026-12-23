"""
Shapes for the Admin panel's Security & Controls -> Territory Management (T2b,
the owner 2026-12-14; moved from DMS settings). Field-level only; no rules
live here. Mirrors `shell/admin/api/territories.ts`.
"""

from __future__ import annotations

import re

from rest_framework import serializers

from core.organizations.api.serializers import AppGrantInputSerializer
from core.organizations.identifiers import (
    TERRITORY_CODE_PATTERN,
    is_valid_gstin,
    is_valid_pan,
)
from core.organizations.models import TerritoryKind


class RoleNameSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


# ---------------------------------------------------------------------------
# Territory Management (2026-11-24; the Admin panel's since T2b, 2026-12-14).
# Mirrors `Territory` in the frontend's `shell/admin/api/territories.ts`.
# ---------------------------------------------------------------------------


class TerritorySerializer(serializers.Serializer):
    """
    One box of the organisation's tree with everything the side panel shows. A flat list in
    tree order -- each box after its parent -- so the screen builds the tree
    from `parent_id` in one pass. No `path`: it is treebeard's bookkeeping.
    """

    id = serializers.UUIDField(read_only=True)
    kind = serializers.CharField(read_only=True)
    # The root shows the organisation's name; it stores none of its own.
    name = serializers.CharField(source="display_name", read_only=True)
    parent_id = serializers.UUIDField(read_only=True, allow_null=True)
    is_root = serializers.SerializerMethodField()
    status = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True, allow_null=True)
    gstin = serializers.CharField(read_only=True)
    pan = serializers.CharField(read_only=True)
    contact_person = serializers.CharField(read_only=True)
    email = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    city = serializers.CharField(read_only=True)
    state = serializers.CharField(read_only=True)
    postal_code = serializers.CharField(read_only=True)
    # People placed AT this box, in any app, counted once each (`territory_tree()`).
    people_count = serializers.IntegerField(read_only=True)
    # The apps that run here (T3), `{code, name}` by name -- the organisation's
    # box lists every app it subscribes to.
    apps = serializers.ListField(
        child=serializers.DictField(), source="running_apps", read_only=True
    )
    # Where it is on the map (the geography tree, 2026-12-22), or null.
    location = serializers.SerializerMethodField()

    def get_is_root(self, territory) -> bool:
        # The column is True or NULL (MySQL has no partial unique index).
        return bool(territory.is_root)

    def get_location(self, territory) -> dict | None:
        location = territory.location
        return None if location is None else {"id": str(location.pk), "name": location.name}


class TerritoryEditSerializer(serializers.Serializer):
    """
    Edit: the details and its PARENT TERRITORY (2026-11-24: moving is done in
    Edit). Not the kind or the status -- the payload has neither, so an edit
    cannot change a kind or close anything.
    """

    # Left out, the parent stays; null is the organisation. A new one moves it.
    parent_id = serializers.UUIDField(required=False, allow_null=True)

    name = serializers.CharField(max_length=200)
    # REQUIRED SINCE 2026-11-26 (the owner): the code is in every number filed
    # there -- ENQ/DLM/26-27/0001 -- and makes those numbers unique across the
    # organisation. Shape and capitals: `clean_territory_code()`.
    code = serializers.CharField(max_length=20)
    # Optional here; a DEALER needs one, which is the service's rule (it knows the kind).
    gstin = serializers.CharField(max_length=15, required=False, allow_blank=True, default="")
    # Blank = derived from the GSTIN by the service.
    pan = serializers.CharField(max_length=10, required=False, allow_blank=True, default="")
    contact_person = serializers.CharField(
        max_length=150, required=False, allow_blank=True, default=""
    )
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    state = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    postal_code = serializers.CharField(
        max_length=20, required=False, allow_blank=True, default=""
    )

    def validate_code(self, value: str) -> str:
        return validated_territory_code(value)

    # The Dealers form's checks, word for word: uppercased first, one message
    # for a bad shape or a bad check digit.
    def validate_gstin(self, value: str) -> str:
        if not value:
            return ""
        gstin = value.upper()
        if not is_valid_gstin(gstin):
            raise serializers.ValidationError(
                "That is not a valid GSTIN. Check it against the registration certificate."
            )
        return gstin

    def validate_pan(self, value: str) -> str:
        if not value:
            return ""
        pan = value.upper()
        if not is_valid_pan(pan):
            raise serializers.ValidationError(
                "A PAN is five letters, four digits and one letter — AAPFU0939F."
            )
        return pan

    def validate(self, attrs: dict) -> dict:
        # REFUSED, NOT IGNORED: an edit naming `kind`, `parent_id` or `status`
        # must not believe it changed them.
        unexpected = sorted(set(self.initial_data) - set(self.fields))
        if unexpected:
            raise serializers.ValidationError(
                dict.fromkeys(unexpected, "This field cannot be set here.")
            )
        return attrs


class RootCodeSerializer(serializers.Serializer):
    """
    Edit on the ORGANISATION's box (2026-11-26): its code and nothing else --
    the box is the organisation, named by it, and never moves. Records the owner
    files there are numbered with this code (ENQ/HO/26-27/0001).
    """

    code = serializers.CharField(max_length=20)

    def validate_code(self, value: str) -> str:
        return validated_territory_code(value)

    def validate(self, attrs: dict) -> dict:
        unexpected = sorted(set(self.initial_data) - set(self.fields))
        if unexpected:
            raise serializers.ValidationError(
                dict.fromkeys(unexpected, "The organisation's box takes only its code.")
            )
        return attrs


def validated_territory_code(value: str) -> str:
    """
    A territory's code, as it will appear in numbers: 2 to 10 letters, digits
    or hyphens, starting with a letter or digit, stored in capitals (`dlm-01`
    -> `DLM-01`). No slashes or spaces -- the code sits between the slashes of
    ENQ/DLM-01/26-27/0001.
    """
    code = value.strip().upper()
    # EXACTLY THREE (the owner, 2026-11-30): the code is the middle of every
    # tax invoice number, IN/DLM/2627/0001, and GST allows an invoice number at
    # most 16 characters -- three is what leaves room (Rule 46).
    if not re.fullmatch(TERRITORY_CODE_PATTERN, code):
        raise serializers.ValidationError(
            "A code is exactly 3 letters or digits, like DLM. It appears in every number "
            "filed here: ENQ/DLM/26-27/0001, IN/DLM/2627/0001."
        )
    return code


class TerritoryNewSerializer(TerritoryEditSerializer):
    """
    New Territory: the details, plus its kind and where it sits. FIXED KINDS
    (the owner, 2026-11-24); never `organisation` -- there is one, sign-up
    made it. `parent_id` null = directly under the organisation.
    """

    # Every kind but the organisation, FROM THE KIND LIST ITSELF so this cannot
    # drift from it (no region since 2026-12-22, Q152). Where each may sit is
    # the services' rule (`assert_placement_allowed`).
    kind = serializers.ChoiceField(
        choices=[kind.value for kind in TerritoryKind if kind != TerritoryKind.ORGANISATION]
    )
    parent_id = serializers.UUIDField(allow_null=True)
    # The apps it runs from the start (T3), each one its parent runs. None
    # ticked: it runs nothing until they are switched on.
    apps = serializers.ListField(
        child=serializers.CharField(max_length=20), required=False, default=list
    )


# ---------------------------------------------------------------------------
# A territory's People tab (2026-11-24). Mirrors `TerritoryPerson` in
# `shell/admin/api/territories.ts`.
# ---------------------------------------------------------------------------


class PlaceRowSerializer(serializers.Serializer):
    """A territory as a person's lists show it: id and name."""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)


class TerritoryPersonSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    role = RoleNameSerializer(read_only=True, allow_null=True)
    other_places = serializers.ListField(child=serializers.CharField(), read_only=True)
    access_status = serializers.CharField(read_only=True)
    # The territories ticked for them in this app (T4), beside their places.
    can_see = PlaceRowSerializer(many=True, read_only=True)
    # Every place they work at in this app, with ids: the picker locks them (T4b).
    places = PlaceRowSerializer(many=True, read_only=True)
    # Assign users only: the apps they hold that this territory does not run (2026-12-16).
    apps_not_run_here = serializers.ListField(child=serializers.CharField(), read_only=True)
    # Every app they hold, by name: placing and removing move all of them (2026-12-16).
    apps = serializers.ListField(child=serializers.CharField(), read_only=True)
    # Assign users only: the apps they hold BY CODE, so the dialog greys them (2026-12-22).
    held_apps = serializers.ListField(child=serializers.CharField(), read_only=True)
    # The People tab: why the viewer may not remove them, or null (2026-12-23) --
    # the same four facts as the Users list's `why_not`.
    why_not = serializers.CharField(read_only=True, allow_null=True)


class AppChoiceSerializer(serializers.Serializer):
    """Which app -- a territory's People tab is per app (T3); Switch on names one too."""

    app = serializers.CharField(max_length=20)


class PlacedAppSerializer(AppGrantInputSerializer):
    """
    One app given by placing somebody: its role and position, and `can_see`
    (T4) -- the territories under this one they may ALSO see in it.
    """

    can_see = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, default=list
    )


class AssignPeopleSerializer(serializers.Serializer):
    """
    Assign users (the owner, 2026-12-22): who, and the apps of this territory
    each is given -- the one door through which apps are given. `apps` may be
    empty only for somebody who already holds one (older data, seated with
    what they hold); the services say so.

    REFUSED, NOT IGNORED: the old body named ONE app (`app`, `can_see`) whose
    holders were placed. A stale screen still sending it must not believe it
    gave anything.
    """

    users = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    apps = PlacedAppSerializer(many=True, required=False, default=list)

    def validate(self, attrs):
        stale = sorted({"app", "can_see"} & set(self.initial_data))
        if stale:
            raise serializers.ValidationError(
                dict.fromkeys(stale, "Name the apps in `apps`, each with its role and position.")
            )
        return attrs


class CanSeeSerializer(serializers.Serializer):
    """"Can see records of" (T4): EXACTLY these territories, beside their places."""

    territories = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)

class DeleteTerritorySerializer(serializers.Serializer):
    """Delete territory: where its records and people go."""

    transfer_to = serializers.UUIDField()
