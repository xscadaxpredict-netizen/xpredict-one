"""
AMC TYPES with their clauses and documents -- shared: on DMS's AMC quotes and SMS's AMC plans.
"""

from __future__ import annotations

from django.db import models

from products.shared.homes import DEALERSHIP_RECORD
from products.shared.source import SourceAppRecord
from shared.base_models import BaseModel, TerritoryScopedModel
from shared.exceptions import ConflictError


class AmcPlanType(TerritoryScopedModel, SourceAppRecord):
    """
    AN AMC TYPE -- THE ORGANISATION'S OWN (the owner, 2026-12-07: "what if users
    want a new type with defined clauses and documents?"), managed in DMS
    settings -> Masters -> AMC Types.

    FILED AT A TERRITORY (2026-12-08), AND THE ORGANISATION MAY SHARE ITS OWN
    (R4, the owner 2026-12-19, as items and roles): a territory's type is used
    there only; the organisation's at the organisation, and everywhere when
    SHARED -- used there, never changed there. See `amc_types_fitting_q()`.
    The territory is fixed once made.

    - a name (unique at its territory, case ignored) and a short description;
    - COVERS PARTS: what "Comprehensive" really means -- whether a visit's
      parts are part of the contract (later billing reads it);
    - CLAUSES (`AmcPlanTypeClause`, in order): COPIED onto each plan when it is
      made, so a signed plan never changes when the type is edited later;
    - DOCUMENTS (`AmcPlanTypeDocument`): the terms PDF, a brochure, a rate
      card -- read from the type, not copied;
    - Active / Inactive: an inactive type is not offered on new plans; plans
      already on it keep it. A type in use is never deleted.

    Every organisation starts with Comprehensive (covers parts) and
    Non-Comprehensive (does not), shared -- the two fixed choices this replaces.
    """

    home_kinds = DEALERSHIP_RECORD

    name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True, default="")
    covers_parts = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    # "Shared with territories" (R4): only on the organisation's own types.
    # Switched off, it is not offered on new plans there; plans on it keep it.
    shared = models.BooleanField(default=False)

    class Meta:
        db_table = "shared_amc_type"
        ordering = ["name"]
        constraints = [
            # Unique PER TERRITORY: North and South may each have their own
            # "Gold" (case is ignored by the services, which say so by name).
            models.UniqueConstraint(
                fields=["territory_id", "name"], name="uq_amc_plan_type_territory_name"
            ),
        ]

    @classmethod
    def assert_may_move(cls, *, from_id, to_id) -> None:
        """
        DELETE TERRITORY moves its types with its records; names are unique at a
        territory, so a clash refuses first, naming the type (R4).
        """
        there = {
            name.lower()
            for name in cls.all_territories.filter(territory_id=to_id).values_list(
                "name", flat=True
            )
        }
        for name in cls.all_territories.filter(territory_id=from_id).values_list(
            "name", flat=True
        ):
            if name.lower() in there:
                raise ConflictError(
                    code="amc_type_name_clash_at_target",
                    message=f"The chosen territory already has an AMC type named {name}. "
                    "Rename one of them first, or choose another territory.",
                )

    def __str__(self) -> str:
        return self.name


class AmcPlanTypeClause(BaseModel):
    """
    One clause of an AMC type, in order (`position`). NOT territory-scoped on
    purpose: it is only ever reached through its type, which is the gate -- a
    territory filter here would hand a dealership a root type with its clauses
    missing.
    """

    # Made in whichever app its plan type was (`products/shared/source.py`).
    source_follows = "plan_type"

    plan_type = models.ForeignKey(
        AmcPlanType, on_delete=models.CASCADE, related_name="clauses"
    )
    text = models.TextField()
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "shared_amc_type_clause"
        ordering = ["position", "created_at"]

    def __str__(self) -> str:
        return f"{self.plan_type_id} #{self.position}"


class AmcPlanTypeDocument(BaseModel):
    """
    A document of an AMC type: a title and the file. Reached only through its
    type, like the clauses. NOTE (Q48, open): an uploaded file can be opened by
    anybody who has its address today.
    """

    # Made in whichever app its plan type was (`products/shared/source.py`).
    source_follows = "plan_type"

    plan_type = models.ForeignKey(
        AmcPlanType, on_delete=models.CASCADE, related_name="documents"
    )
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="site_services/amc_types/%Y/%m/")

    class Meta:
        db_table = "shared_amc_type_file"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.title
