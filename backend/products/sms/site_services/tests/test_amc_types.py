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
from products.shared.models import AmcPlanType, AmcPlanTypeDocument
from products.shared.selectors import amc_types as amc_type_selectors
from products.shared.services import amc_types as amc_type_services
from products.sms.site_services import services
from products.sms.site_services.models import AmcPlan, AmcPlanClause
from products.sms.site_services.tests.test_amc_plans import amc_type, dms_root
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    ME,
    tenant,
    world,
)
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError
from tests.old_places import apps_before_the_move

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
    # The organisation's are shared unless said (R4), as the form ticks it.
    data.setdefault("shared", "territory_id" not in fields)
    return amc_type_services.create_amc_type(**data)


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
            amc_type_services.update_amc_type(type_id=silver.id, actor_user_id=ME, name="GOLD")
        # Its own name again is fine.
        amc_type_services.update_amc_type(type_id=silver.id, actor_user_id=ME, name="Silver")

    def test_edits_only_what_is_sent_and_clauses_replace(self):
        gold = _type()
        amc_type_services.update_amc_type(type_id=gold.id, actor_user_id=ME, covers_parts=False)
        gold.refresh_from_db()
        assert (gold.covers_parts, gold.clauses.count()) == (False, 2)
        amc_type_services.update_amc_type(type_id=gold.id, actor_user_id=ME, clauses=["Only this."])
        assert list(gold.clauses.values_list("text", flat=True)) == ["Only this."]

    def test_documents_come_and_go_with_their_files(self):
        gold = _type()
        doc = amc_type_services.add_amc_type_document(
            type_id=gold.id,
            actor_user_id=ME,
            file=SimpleUploadedFile("terms.pdf", b"%PDF-1.4 terms"),
        )
        assert doc.title == "terms.pdf"  # the file's name unless given
        stored = doc.file.path
        with pytest.raises(InvalidInputError):
            amc_type_services.add_amc_type_document(type_id=gold.id, actor_user_id=ME, file=None)
        amc_type_services.delete_amc_type_document(type_id=gold.id, document_id=doc.id)
        assert not AmcPlanTypeDocument.objects.filter(id=doc.id).exists()
        import os

        assert not os.path.exists(stored)
        with pytest.raises(NotFoundError):
            amc_type_services.delete_amc_type_document(type_id=gold.id, document_id=doc.id)


class TestPlansAndTheirClauses:
    def test_a_plan_copies_its_types_clauses_and_keeps_them(self, world):  # noqa: F811
        gold = _type()
        plan = _plan(world, gold)
        assert _clauses_of(plan) == ["Two preventive visits a year.", "Response within 48 hours."]

        # The type changes later: a plan already made keeps what it was made with.
        amc_type_services.update_amc_type(
            type_id=gold.id, actor_user_id=ME, clauses=["New wording."]
        )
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
        amc_type_services.update_amc_type(type_id=gold.id, actor_user_id=ME, is_active=False)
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
        amc_type_services.add_amc_type_document(
            type_id=gold.id, actor_user_id=ME, file=SimpleUploadedFile("t.pdf", b"x")
        )
        plan = _plan(world, gold)
        with pytest.raises(ConflictError) as refused:
            amc_type_services.delete_amc_type(type_id=gold.id)
        assert refused.value.code == "amc_type_in_use"
        assert "1 AMC plan is on Gold" in str(refused.value)

        services.delete_amc_plan(plan_id=plan.id)
        amc_type_services.delete_amc_type(type_id=gold.id)
        assert not AmcPlanType.objects.filter(id=gold.id).exists()
        assert not AmcPlanTypeDocument.objects.filter(plan_type_id=gold.id).exists()

    def test_another_types_plan_counts_but_unused_types_delete(self):
        unused = amc_type("Bronze")
        amc_type_services.delete_amc_type(type_id=unused.id)
        assert not AmcPlanType.objects.filter(name="Bronze").exists()


class TestWhereATypeIsUsed:
    """
    R4 (the owner, 2026-12-19), as items: a territory's type is used there only;
    the organisation's there, and everywhere when shared. Nothing flows down
    from a region any more.
    """

    def test_a_plan_takes_its_own_or_a_shared_type_and_no_other(self, world):  # noqa: F811
        shared = _type("Shared plan")
        unshared = _type("Head office plan", shared=False)
        own = _type("Peenya plan", territory_id=world["here"].id)
        siblings = _type("Hosur plan", territory_id=world["elsewhere"].id)

        assert _plan(world, shared).plan_type == shared
        assert _plan(world, own, asset_ids=[world["ravis_ro"].id], customer_id=world["walk_in"].id)
        for refused in (siblings, unshared):
            with pytest.raises(InvalidInputError, match="no longer exists"):
                _plan(world, refused, start_date=datetime.date(2028, 4, 1))

    def test_a_dealers_types_stay_at_the_dealer(self, world):  # noqa: F811
        from conftest import add_dealer
        from core.organizations.services import add_territory


        org = world["here"].organization
        south = add_dealer(organization=org, name="South")
        chennai = add_territory(
            organization=org, kind="branch", name="Chennai Branch", code="CHB", parent_id=south.id
        )
        _type("Everywhere")
        _type("Head office only", shared=False)
        _type("South only", territory_id=south.id)
        _type("Chennai only", territory_id=chennai.id)

        def offered(place):
            return {t.name for t in amc_type_selectors.amc_type_choices(territory_id=place.id)}

        assert offered(chennai) == {"Everywhere", "Chennai only"}
        assert offered(south) == {"Everywhere", "South only"}
        assert offered(dms_root()) == {"Everywhere", "Head office only"}

    def test_switching_sharing_off_stops_new_plans_and_keeps_old_ones(
        self, world  # noqa: F811
    ):
        gold = _type()
        plan = _plan(world, gold)
        amc_type_services.update_amc_type(type_id=gold.id, actor_user_id=ME, shared=False)
        with pytest.raises(InvalidInputError, match="no longer exists"):
            _plan(world, gold, start_date=datetime.date(2028, 4, 1))
        saved = services.update_amc_plan(
            plan_id=plan.id, actor_user_id=ME, plan_type_id=gold.id, notes="Same type"
        )
        assert saved.plan_type_id == gold.id

    def test_only_the_organisations_is_shared(self, world):  # noqa: F811
        with pytest.raises(InvalidInputError, match="Only the organisation"):
            _type(territory_id=world["here"].id, shared=True)

    def test_names_per_territory_never_a_shared_ones(self, world):  # noqa: F811
        _type("Gold", territory_id=world["here"].id)
        _type("Gold", territory_id=world["elsewhere"].id)
        with pytest.raises(ConflictError, match="at this territory"):
            _type("gold", territory_id=world["here"].id)
        # The organisation may have its own, not share it under that name...
        head_office = _type("Gold", shared=False)
        with pytest.raises(ConflictError, match="cannot be shared"):
            amc_type_services.update_amc_type(type_id=head_office.id, actor_user_id=ME, shared=True)
        # ...and a territory never takes a shared one's.
        _type("Silver")
        with pytest.raises(ConflictError, match="use that one"):
            _type("silver", territory_id=world["here"].id)

    def test_a_name_clash_stops_a_territory_being_moved_out(self, world):  # noqa: F811
        from core.organizations.territory_records import transfer_territory_records

        here, there = world["here"], world["elsewhere"]
        moving = _type("Gold", territory_id=here.id)
        clash = _type("GOLD", territory_id=there.id)
        with pytest.raises(ConflictError) as refused:
            transfer_territory_records(from_id=here.id, to_id=there.id)
        assert refused.value.code == "amc_type_name_clash_at_target"
        moving.refresh_from_db()
        assert moving.territory_id == here.id
        amc_type_services.update_amc_type(type_id=clash.id, actor_user_id=ME, name="Platinum")
        transfer_territory_records(from_id=here.id, to_id=there.id)
        moving.refresh_from_db()
        assert moving.territory_id == there.id


def test_the_organisations_types_start_shared(world):  # noqa: F811
    """`0038`: those at the root, as every territory had them; a territory's own not."""
    import importlib

    from django.db import connections

    from conftest import TEST_TENANT_ALIAS as ALIAS

    ours = _type("Ours", shared=False)
    theirs = _type("Theirs", territory_id=world["here"].id)
    migration = importlib.import_module(
        "products.sms.site_services.migrations.0038_amc_type_shared"
    )
    org = world["here"].organization
    org.db_name = connections[ALIAS].settings_dict["NAME"]
    org.save(update_fields=["db_name"])
    with connections[ALIAS].cursor():
        migration.share_the_organisations_types(
            apps_before_the_move, type("Editor", (), {"connection": connections[ALIAS]})()
        )
    ours.refresh_from_db()
    theirs.refresh_from_db()
    assert (ours.shared, theirs.shared) == (True, False)
