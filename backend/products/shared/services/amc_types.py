"""
The rules for AMC types, and for the type a quote, an order or a plan names.
"""

from __future__ import annotations

import uuid

from django.db.models import Count

from config.transactions import tenant_atomic
from products.dms.sales.models import Quotation
from products.shared.models import AmcPlanType, AmcPlanTypeClause, AmcPlanTypeDocument, SalesOrder
from products.shared.selectors.amc_types import amc_types_at, root_above
from shared.base_models import ItemPlace, item_place, whole_deal
from shared.exceptions import ConflictError, InvalidInputError, not_found

NO_AMC_TYPE = {"amc_type": "", "amc_type_id": None}


def amc_type_fields(type_id, territory_id, *, current=None) -> dict:
    """
    AN AMC QUOTE'S OR ORDER'S TYPE (Q123, the owner 2026-12-19): one that fits
    the record's territory (`amc_type_for_record()`), its name copied as of this
    save. `current`: the record being edited, which may keep the type it has --
    and, named before the types were the organisation's own, keeps that wording
    when none is picked.
    """
    if not type_id and current is not None and current.amc_type:
        return {"amc_type": current.amc_type, "amc_type_id": current.amc_type_id}
    plan_type = amc_type_for_record(
        type_id, territory_id, kept_id=current.amc_type_id if current is not None else None
    )
    return {"amc_type": plan_type.name, "amc_type_id": plan_type.id}


def amc_type_use() -> dict[uuid.UUID, tuple[int, int]]:
    """
    How many quotations and sales orders name each AMC type, every territory's
    (counts, not the records): a type in use is not deleted, and Masters -> AMC
    Types says so. A type nothing names is not in it.
    """
    with whole_deal():
        quotes, orders = (
            dict(
                model.objects.exclude(amc_type_id=None)
                .order_by()
                .values_list("amc_type_id")
                .annotate(Count("id"))
            )
            for model in (Quotation, SalesOrder)
        )
    return {key: (quotes.get(key, 0), orders.get(key, 0)) for key in {*quotes, *orders}}


def clean_clauses(clauses) -> list[str]:
    """Clauses as sent: each stripped, empty ones dropped, in the order given."""
    return [text for text in ((c or "").strip() for c in clauses or ()) if text]


# ============================================================================
# AMC types -- the organisation's own (DMS settings -> Masters, 2026-12-07)
# ============================================================================


def _get_amc_type(type_id: uuid.UUID | str) -> AmcPlanType:
    """
    A type this person may CHANGE (R4): one filed where they work; the owner,
    any. A shared one is read-only elsewhere, and looks missing here.
    """
    types = AmcPlanType.objects.all()
    place = item_place.get()
    if isinstance(place, ItemPlace) and not place.sees_everything:
        types = AmcPlanType.all_territories.filter(territory_id=place.territory_id)
    plan_type = types.filter(id=type_id).first()
    if plan_type is None:
        raise not_found("AMC type")
    return plan_type


def _set_amc_type_fields(plan_type: AmcPlanType, fields: dict) -> None:
    """
    Name (required), description, covers parts, shared (R4: only on the
    organisation's own). NAMES, ignoring case, as items: unique at a territory;
    a territory's type never takes a SHARED organisation type's name; and one
    is not shared under a name a territory uses.
    """
    if "name" in fields:
        plan_type.name = (fields["name"] or "").strip()[:100]
    if "description" in fields:
        plan_type.description = (fields["description"] or "").strip()[:255]
    if "covers_parts" in fields:
        plan_type.covers_parts = bool(fields["covers_parts"])
    if "shared" in fields:
        plan_type.shared = bool(fields["shared"])
    if not plan_type.name:
        raise InvalidInputError(message="Give the AMC type a name.")
    root_id = root_above(plan_type.territory_id)
    at_the_root = plan_type.territory_id == root_id
    if plan_type.shared and not at_the_root:
        raise InvalidInputError(
            message="Only the organisation's AMC types can be shared with territories."
        )
    same_name = AmcPlanType.all_territories.filter(name__iexact=plan_type.name).exclude(
        id=plan_type.id
    )
    refusal = None
    if same_name.filter(territory_id=plan_type.territory_id).exists():
        refusal = f"There is already an AMC type called {plan_type.name} at this territory."
    elif not at_the_root and same_name.filter(territory_id=root_id, shared=True).exists():
        refusal = (
            f"The organisation shares an AMC type called {plan_type.name}: use that one."
        )
    elif at_the_root and plan_type.shared and same_name.exists():
        refusal = (
            f"A territory already has an AMC type called {plan_type.name}, so it cannot be "
            "shared under that name."
        )
    if refusal:
        raise ConflictError(code="amc_type_name_taken", message=refusal)


def _write_type_clauses(plan_type: AmcPlanType, clauses: list[str], actor_user_id) -> None:
    """The type's clauses become exactly these, in this order. Plans keep their own copies."""
    AmcPlanTypeClause.objects.filter(plan_type=plan_type).delete()
    for position, text in enumerate(clauses, start=1):
        AmcPlanTypeClause.objects.create(
            plan_type=plan_type, text=text, position=position, created_by_user_id=actor_user_id
        )


@tenant_atomic
def create_amc_type(
    *, territory_id: uuid.UUID, actor_user_id: uuid.UUID, clauses=(), **fields
) -> AmcPlanType:
    """
    NEW AMC TYPE (the owner, 2026-12-07): a name, a description, whether it
    covers parts, and its clauses in order. Documents are added to it after.
    FILED AT `territory_id`, fixed; `shared` offers it everywhere (R4).
    """
    plan_type = AmcPlanType(territory_id=territory_id, created_by_user_id=actor_user_id)
    _set_amc_type_fields(plan_type, fields)
    plan_type.save()
    _write_type_clauses(plan_type, clean_clauses(clauses), actor_user_id)
    return plan_type


@tenant_atomic
def update_amc_type(
    *, type_id: uuid.UUID | str, actor_user_id: uuid.UUID, **fields
) -> AmcPlanType:
    """
    Edit a type; only the keys given change (never its territory). `clauses` replaces its list --
    PLANS ALREADY MADE KEEP THE CLAUSES THEY WERE MADE WITH. `is_active` makes
    it offered (or not) on new plans; plans already on it keep it.
    """
    plan_type = _get_amc_type(type_id)
    _set_amc_type_fields(plan_type, fields)
    if "is_active" in fields:
        plan_type.is_active = bool(fields["is_active"])
    plan_type.updated_by_user_id = actor_user_id
    plan_type.save()
    if fields.get("clauses") is not None:
        _write_type_clauses(plan_type, clean_clauses(fields["clauses"]), actor_user_id)
    return plan_type


@tenant_atomic
def delete_amc_type(*, type_id: uuid.UUID | str) -> None:
    """
    Delete a type made by mistake -- refused while ANY plan, quotation or sales
    order is on it (every territory's, seen or not): make it inactive instead.
    """
    plan_type = _get_amc_type(type_id)
    quotes, orders = amc_type_use().get(plan_type.id, (0, 0))
    with whole_deal():  # SMS's plans on it, every territory's
        plans = plan_type.plans.count()
    used = [
        (plans, "AMC plan"),
        (quotes, "quotation"),
        (orders, "sales order"),
    ]
    parts = [f"{count} {what}{'s' if count != 1 else ''}" for count, what in used if count]
    if parts:
        listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
        verb = "is" if sum(count for count, _ in used) == 1 else "are"
        raise ConflictError(
            code="amc_type_in_use",
            message=f"{listed} {verb} on {plan_type.name}, "
            "so it cannot be deleted. Make it inactive instead.",
        )
    for document in plan_type.documents.all():
        document.file.delete(save=False)
    plan_type.delete()


@tenant_atomic
def add_amc_type_document(
    *, type_id: uuid.UUID | str, actor_user_id: uuid.UUID, file, title: str = ""
) -> AmcPlanTypeDocument:
    """
    A document for a type: the file and a title (the file's name unless given).
    NOTE (Q48, open): anybody with an uploaded file's address can open it today.
    """
    plan_type = _get_amc_type(type_id)
    if not file:
        raise InvalidInputError(message="Choose the file to upload.")
    title = (title or "").strip() or getattr(file, "name", "") or "Document"
    return AmcPlanTypeDocument.objects.create(
        plan_type=plan_type, title=title[:255], file=file, created_by_user_id=actor_user_id
    )


@tenant_atomic
def delete_amc_type_document(*, type_id: uuid.UUID | str, document_id: uuid.UUID | str) -> None:
    """Take a document off a type, and its file with it."""
    plan_type = _get_amc_type(type_id)
    document = plan_type.documents.filter(id=document_id).first()
    if document is None:
        raise not_found("Document")
    document.file.delete(save=False)
    document.delete()


def amc_type_for_record(type_id, territory_id, *, kept_id=None):
    """
    The type a record is being saved with. `kept_id`: the one it already has,
    which it may keep. One that does not fit the record's territory looks like
    one that does not exist.
    """
    if not type_id:
        raise InvalidInputError(message="Choose the AMC type.")
    keeping = kept_id is not None and str(kept_id) == str(type_id)
    types = AmcPlanType.all_territories.filter(id=type_id)
    if not keeping:
        types = types.filter(amc_types_at(territory_id))
    plan_type = types.first()
    if plan_type is None:
        raise InvalidInputError(message="That AMC type no longer exists. Pick it again.")
    if not keeping and not plan_type.is_active:
        raise InvalidInputError(message=f"The AMC type {plan_type.name} is inactive.")
    return plan_type
