"""The geography tree's shapes (the owner, 2026-12-22). Mirrors `api-client`'s `geography`."""

from __future__ import annotations

from rest_framework import serializers


class LocationSerializer(serializers.Serializer):
    """
    One location of the organisation's map, for the chart and its side panel.
    A flat list in tree order -- each after its parent -- built into the tree
    from `parent_id`. The top shows the organisation's name.
    """

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(source="display_name", read_only=True)
    parent_id = serializers.UUIDField(read_only=True, allow_null=True)
    is_root = serializers.SerializerMethodField()
    # The territories assigned AT it.
    territory_count = serializers.IntegerField(read_only=True)

    def get_is_root(self, location) -> bool:
        return bool(location.is_root)


class LocationWriteSerializer(serializers.Serializer):
    """
    New Location / Edit. `parent_id`: null = the top of the map; LEFT OUT on
    Edit, it stays where it is (a new one moves it -- no separate Move).
    """

    name = serializers.CharField(max_length=200, allow_blank=True)
    parent_id = serializers.UUIDField(required=False, allow_null=True)


class LocationTerritorySerializer(serializers.Serializer):
    """A territory assigned to a location: what the location's Territories tab lists."""

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(source="display_name", read_only=True)
    kind = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    # The territory it sits under, so two of one name are told apart.
    parent_name = serializers.CharField(read_only=True)


class AssignTerritoriesSerializer(serializers.Serializer):
    """+ Assign territories: the territories that are now at this location (they move here)."""

    territories = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
