"""
AMC TYPES -- the organisation's own (the owner, 2026-12-07: "what if users want
a new type with defined clauses and documents?"). Services only.

Pinned here: a type needs a name, unique in the organisation
(case ignored); its clauses are kept in order, blanks dropped; documents are
added and removed with their files; a type in use is never deleted (made
inactive instead); an inactive type is not picked for a plan, but a plan
already on it keeps it.

AND THE RULE THAT MATTERS MOST: A TYPE'S CLAUSES ARE COPIED ONTO A PLAN WHEN IT
IS MADE. Editing the type later never changes a plan already made; clauses the
form sends replace the copy; a plan moved to another type takes that type's
clauses unless it sends its own.
"""

from __future__ import annotations

import datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from conftest import TEST_TENANT_ALIAS
from products.dms.site_services import services
from products.dms.site_services.models import (
    AmcPlan,
    AmcPlanClause,
    AmcPlanType,
    AmcPlanTypeDocument,
)
from products.dms.site_services.tests.test_amc_plans import amc_type, dms_root
from products.dms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    ME,
    tenant,
    world,
)
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

# THE TWO STARTING TYPES (Comprehensive, Non-Comprehensive) are made by
# `0030`'s data step, which the test database does not keep: it is checked on
# a real database after `migrate_all_tenants` instead (2026-12-07).

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    """Uploaded documents land in a throwaway folder."""
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture(autouse=True)
def organisation(tenant, world):  # noqa: F811
    """Every test has its organisation: a type is filed at a territory (2026-12-08)."""
    return world


def _clauses_of(plan: AmcPlan) -> list[str]:
    return list(
        AmcPlanClause.all_territories.filter(plan=plan)
        .order_by("position")
        .values_list("text", flat=True)
    )


def _type(name="Gold", **fields) -> AmcPlanType:
    data = {
        "territory_id": dms_root().id,
        "actor_user_id": ME,
        "name": name,
        "description": "Two visits a year, parts included",
        "covers_parts": True,
        "clauses": ["Two preventive visits a year.", "  ", "Response within 48 hours."],
    }
    data.update(fields)
    return services.create_amc_type(**data)


def _plan(world, plan_type, **overrides) -> AmcPlan:  # noqa: F811
    data = {
        "territory_id": world["here"].id,
        "actor_user_id": ME,
        "customer_id": world["narang"].id,
        "asset_ids": [world["peenya_ro"].id],
        "plan_type_id": plan_type.id,
        "start_date": datetime.date(2026, 4, 1),
        "tenure_months": 12,
    }
    data.update(overrides)
    return services.create_amc_plan(**data)


class TestTheType:
    def test_made_with_its_clauses_in_order_blanks_dropped(self):
        gold = _type()
        assert (gold.name, gold.covers_parts, gold.is_active) == ("Gold", True, True)
        assert list(gold.clauses.order_by("position").values_list("text", flat=True)) == [
            "Two preventive visits a year.",
            "Response within 48 hours.",
        ]

    def test_needs_a_name_unique_in_the_organisation(self):
        with pytest.raises(InvalidInputError):
            _type(name="  ")
        _type()
        with pytest.raises(ConflictError) as refused:
            _type(name="gold")
        assert refused.value.code == "amc_type_name_taken"
        silver = _type(name="Silver")
        with pytest.raises(ConflictError):
            services.update_amc_type(type_id=silver.id, actor_user_id=ME, name="GOLD")
        # Its own name again is fine.
        services.update_amc_type(type_id=silver.id, actor_user_id=ME, name="Silver")

    def test_edits_only_what_is_sent_and_clauses_replace(self):
        gold = _type()
        services.update_amc_type(type_id=gold.id, actor_user_id=ME, covers_parts=False)
        gold.refresh_from_db()
        assert (gold.covers_parts, gold.clauses.count()) == (False, 2)
        services.update_amc_type(type_id=gold.id, actor_user_id=ME, clauses=["Only this."])
        assert list(gold.clauses.values_list("text", flat=True)) == ["Only this."]

    def test_documents_come_and_go_with_their_files(self):
        gold = _type()
        doc = services.add_amc_type_document(
            type_id=gold.id,
            actor_user_id=ME,
            file=SimpleUploadedFile("terms.pdf", b"%PDF-1.4 terms"),
        )
        assert doc.title == "terms.pdf"  # the file's name unless given
        stored = doc.file.path
        with pytest.raises(InvalidInputError):
            services.add_amc_type_document(type_id=gold.id, actor_user_id=ME, file=None)
        services.delete_amc_type_document(type_id=gold.id, document_id=doc.id)
        assert not AmcPlanTypeDocument.objects.filter(id=doc.id).exists()
        import os

        assert not os.path.exists(stored)
        with pytest.raises(NotFoundError):
            services.delete_amc_type_document(type_id=gold.id, document_id=doc.id)


class TestPlansAndTheirClauses:
    def test_a_plan_copies_its_types_clauses_and_keeps_them(self, world):  # noqa: F811
        gold = _type()
        plan = _plan(world, gold)
        assert _clauses_of(plan) == ["Two preventive visits a year.", "Response within 48 hours."]

        # The type changes later: a plan already made keeps what it was made with.
        services.update_amc_type(type_id=gold.id, actor_user_id=ME, clauses=["New wording."])
        assert _clauses_of(plan) == ["Two preventive visits a year.", "Response within 48 hours."]
        assert _clauses_of(_plan(world, gold, asset_ids=[world["ravis_ro"].id],
                                 customer_id=world["walk_in"].id)) == ["New wording."]

    def test_clauses_sent_replace_the_copy(self, world):  # noqa: F811
        gold = _type()
        plan = _plan(world, gold, clauses=["Edited for this customer.", ""])
        assert _clauses_of(plan) == ["Edited for this customer."]
        services.update_amc_plan(plan_id=plan.id, actor_user_id=ME, clauses=["Again."])
        assert _clauses_of(plan) == ["Again."]
        # An edit that sends no clauses leaves them.
        services.update_amc_plan(plan_id=plan.id, actor_user_id=ME, notes="Gate 4411")
        assert _clauses_of(plan) == ["Again."]

    def test_a_new_type_brings_its_clauses_unless_some_are_sent(self, world):  # noqa: F811
        gold = _type()
        silver = _type(name="Silver", clauses=["Silver clause."])
        plan = _plan(world, gold)
        services.update_amc_plan(plan_id=plan.id, actor_user_id=ME, plan_type_id=silver.id)
        plan.refresh_from_db()
        assert (plan.plan_type.name, _clauses_of(plan)) == ("Silver", ["Silver clause."])
        services.update_amc_plan(
            plan_id=plan.id, actor_user_id=ME, plan_type_id=gold.id, clauses=["Mine."]
        )
        assert _clauses_of(plan) == ["Mine."]

    def test_an_inactive_type_is_not_picked_but_a_plan_keeps_it(self, world):  # noqa: F811
        gold = _type()
        plan = _plan(world, gold)
        services.update_amc_type(type_id=gold.id, actor_user_id=ME, is_active=False)
        with pytest.raises(InvalidInputError, match="inactive"):
            _plan(world, gold, asset_ids=[world["ravis_ro"].id], customer_id=world["walk_in"].id)
        # The plan on it can still be edited, and say it again.
        services.update_amc_plan(
            plan_id=plan.id, actor_user_id=ME, plan_type_id=gold.id, notes="Still Gold"
        )
        plan.refresh_from_db()
        assert (plan.plan_type_id, plan.notes) == (gold.id, "Still Gold")

    def test_a_type_in_use_is_not_deleted(self, world):  # noqa: F811
        gold = _type()
        services.add_amc_type_document(
            type_id=gold.id, actor_user_id=ME, file=SimpleUploadedFile("t.pdf", b"x")
        )
        plan = _plan(world, gold)
        with pytest.raises(ConflictError) as refused:
            services.delete_amc_type(type_id=gold.id)
        assert refused.value.code == "amc_type_in_use"
        assert "1 AMC plan is on Gold" in str(refused.value)

        services.delete_amc_plan(plan_id=plan.id)
        services.delete_amc_type(type_id=gold.id)
        assert not AmcPlanType.objects.filter(id=gold.id).exists()
        assert not AmcPlanTypeDocument.objects.filter(plan_type_id=gold.id).exists()

    def test_another_types_plan_counts_but_unused_types_delete(self):
        unused = amc_type("Bronze")
        services.delete_amc_type(type_id=unused.id)
        assert not AmcPlanType.objects.filter(name="Bronze").exists()


class TestFiledAtATerritory:
    """
    THE OWNER, 2026-12-08: "the types created by the territory are shown only
    to its own territory". A type is filed at a territory and offered there and
    everywhere BELOW it -- never at a sibling; the organisation's (root's) are
    offered everywhere.
    """

    def test_a_plan_takes_a_type_from_its_own_territory_or_above_never_a_siblings(
        self, world  # noqa: F811
    ):
        at_root = _type("Head office plan")
        own = _type("Peenya plan", territory_id=world["here"].id)
        siblings = _type("Hosur plan", territory_id=world["elsewhere"].id)

        assert _plan(world, at_root).plan_type == at_root
        assert _plan(world, own, asset_ids=[world["ravis_ro"].id], customer_id=world["walk_in"].id)
        with pytest.raises(InvalidInputError, match="no longer exists"):
            _plan(world, siblings, start_date=datetime.date(2028, 4, 1))

    def test_a_dealership_is_offered_its_own_its_regions_and_the_organisations(
        self, world  # noqa: F811
    ):
        from conftest import add_dealer
        from core.organizations.services import add_territory
        from products.dms.site_services import selectors

        org = world["here"].organization
        south = add_territory(organization=org, kind="region", name="South", code="STH")
        chennai = add_dealer(organization=org, name="Chennai Dealer", parent_id=south.id)
        madurai = add_dealer(organization=org, name="Madurai Dealer", parent_id=south.id)
        _type("Everywhere")
        _type("South only", territory_id=south.id)
        _type("Chennai only", territory_id=chennai.id)
        _type("Madurai only", territory_id=madurai.id)
        _type("Peenya only", territory_id=world["here"].id)

        offered = {t.name for t in selectors.amc_type_choices(territory_id=chennai.id)}
        assert offered == {"Everywhere", "South only", "Chennai only"}
        at_region = {t.name for t in selectors.amc_type_choices(territory_id=south.id)}
        assert at_region == {"Everywhere", "South only"}

    def test_the_name_is_unique_per_territory_case_ignored(self, world):  # noqa: F811
        _type("Gold")
        _type("Gold", territory_id=world["here"].id)
        _type("Gold", territory_id=world["elsewhere"].id)
        with pytest.raises(ConflictError, match="at this territory"):
            _type("gold", territory_id=world["here"].id)
