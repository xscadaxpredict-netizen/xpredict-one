"""
Small forms several apps' actions take.
"""

from __future__ import annotations

from rest_framework import serializers


class ReasonSerializer(serializers.Serializer):
    """Reject a quote / void an order: an optional reason, kept in the history."""

    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)
    # Void only: the caller has seen what it cancels (an AMC's scheduled visits).
    confirm = serializers.BooleanField(required=False, default=False)
