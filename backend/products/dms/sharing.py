"""
DATA SHARING DOWN, AS THE SCREENS SEE IT (who-sees-what step 2, piece 2b-1).

The managers decide WHICH records a person sees (`shared.base_models`); this
tells the screens that a record came to them by sharing, and how far they may
go with it -- so a panel can say "Shared by North -- read only" and grey what
the level does not allow (2d draws it).
"""

from __future__ import annotations

from core.organizations.models import SharingLevel
from shared.base_models import SHARE_DELETE, SHARE_READ, SHARE_WRITE, shared_rank

_LEVEL_OF_RANK = {
    SHARE_READ: SharingLevel.READ,
    SHARE_WRITE: SharingLevel.READ_WRITE,
    SHARE_DELETE: SharingLevel.READ_WRITE_DELETE,
}


def shared_marker(record) -> dict | None:
    """
    `{"territory_id", "level"}` for a record shared down to the caller from a
    territory above; None for one of their own (or not a shared type).
    """
    rank = shared_rank(record)
    if rank is None:
        return None
    return {"territory_id": str(record.territory_id), "level": str(_LEVEL_OF_RANK[rank])}


class SharedMarkerMixin:
    """
    Adds `shared` (see `shared_marker()`) to a record serializer's output.
    First in the bases: `class EnquiryReadSerializer(SharedMarkerMixin, ...)`.
    """

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["shared"] = shared_marker(instance)
        return data
