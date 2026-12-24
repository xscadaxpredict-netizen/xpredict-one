"""
Shape for the role catalogue. No business rules here.
"""

from __future__ import annotations

from rest_framework import serializers


class RoleSerializer(serializers.Serializer):
    """
    One built-in role, as the Roles page and every role picker read it.

    THIS CLASS IS THE CONTRACT. C43 removed drf-spectacular, so the matching
    TypeScript in `apps/web/src/shell/admin/api/roles.ts` is hand-written and
    nothing checks that the two agree. Renaming a field here is a frontend
    change, and the only thing that will tell you is an empty picker.

    `administers` IS COMPUTED, NOT STORED (C40, C44). The model property asks
    "does this role grant any `admin.*` permission", so the badge on the Roles
    page cannot disagree with what the role actually confers -- which a
    boolean column somebody had to remember to set eventually would.

    WHAT EACH ROLE GRANTS IS NOT HERE. The Roles page is a reference showing
    names and summaries (C28, C37); the permission list behind a role is a
    bigger payload and a separate question, and nothing asks for it yet.
    """

    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    # The code, not the App row: `app_id` IS the code (C71's `to_field`).
    app = serializers.CharField(source="app_id", read_only=True)
    level = serializers.CharField(read_only=True)
    summary = serializers.CharField(read_only=True)
    administers = serializers.BooleanField(read_only=True)
    # R2 (DMS's custom roles): whose role it is (null: built-in or an app whose
    # roles have no territory) and whether the organisation shares it -- the
    # Admin panel's pickers narrow to what fits where the person works.
    territory_id = serializers.UUIDField(read_only=True, allow_null=True)
    shared = serializers.BooleanField(read_only=True)
