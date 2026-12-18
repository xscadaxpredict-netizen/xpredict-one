"""
Shapes for the Admin panel's Security & Controls -> Position (the owner,
2026-12-17; moved from DMS settings). Field-level only; no rules live here.
"""

from __future__ import annotations

from rest_framework import serializers


class PositionSerializer(serializers.Serializer):
    """
    One position of the organisation's chart, for the chart and its side
    panel. A flat list in chart order -- each after the one it reports to --
    built into the chart from `parent_id`. The top is the Owner position.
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


class PositionWriteSerializer(serializers.Serializer):
    """
    New Position / Edit. `reports_to_id`: null = the top; LEFT OUT on Edit, it
    stays where it is (a new one moves it -- no separate Move).
    """

    name = serializers.CharField(max_length=200, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    share_with_peers = serializers.BooleanField(required=False, default=False)
    reports_to_id = serializers.UUIDField(required=False, allow_null=True)


class _RoleSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


class PositionPersonSerializer(serializers.Serializer):
    """One person holding the position IN ONE APP (`app` "" for the owner)."""

    id = serializers.UUIDField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    app = serializers.CharField(read_only=True)
    app_name = serializers.CharField(read_only=True)
    role = _RoleSerializer(read_only=True, allow_null=True)
    places = serializers.ListField(child=serializers.CharField(), read_only=True)
    access_status = serializers.CharField(read_only=True)
