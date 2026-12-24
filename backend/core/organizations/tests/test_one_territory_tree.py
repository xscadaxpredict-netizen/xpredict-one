"""
ONE TERRITORY TREE PER ORGANISATION (T2, the owner 2026-12-12, after the
manager's review) -- reversing a fortnight of one tree per app. Every app uses
the organisation's tree. (Positions kept one chart per app until 2026-12-17,
when they became one chart per organisation too -- `test_one_position_chart.py`.)

Pinned: one root per organisation (asked twice, or forced twice); codes and
names unique per organisation; grants of any app placed at the same root;
and `organizations/0034` itself -- run for real, migrating the test database
back a step and forward again -- moving other apps' people to the one root,
deleting those roots, leaving DMS's tree alone, and STOPPING when another app's
root has territories under it.
"""

from __future__ import annotations

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from core.organizations.models import (
    Membership,
    MembershipAppTerritory,
    Organization,
    OrganizationStatus,
    Territory,
    TerritoryKind,
)
from core.organizations.services import add_position, grant_app_access
from core.permissions.models import AppCode, Role

BEFORE = ("organizations", "0033_retire_territory_sharing")
AFTER = ("organizations", "0034_one_territory_tree")


def an_org(slug="acme") -> Organization:
    return Organization.objects.create(
        name=f"{slug.title()} Water",
        slug=slug,
        # The test tenant for the first; the second needs a name of its own
        # (unique) and is never opened.
        db_name=TEST_TENANT_ALIAS if slug == "acme" else f"xpredict_{slug}",
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )


def somebody(org, email="ravi@acme.test") -> Membership:
    user = User.objects.create_user(email=email, password="x")
    return Membership.objects.create(user=user, organization=org)


@pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])
class TestOneTree:
    def test_one_root_however_often_it_is_asked_for(self):
        org = an_org()
        first = Territory.objects.root_for(org)
        assert Territory.objects.root_for(org).pk == first.pk
        assert first.kind == TerritoryKind.ORGANISATION
        assert first.code == "HOF"
        assert Territory.objects.filter(organization=org, is_root=True).count() == 1

    def test_the_database_refuses_a_second_root(self):
        org = an_org()
        Territory.objects.root_for(org)
        with pytest.raises(IntegrityError), transaction.atomic():
            Territory.objects.add_root(
                {
                    "organization": org,
                    "kind": TerritoryKind.ORGANISATION,
                    "name": "",
                    "is_root": True,
                }
            )

    def test_codes_and_names_are_unique_in_the_organisation(self):
        org = an_org()
        Territory.objects.create(
            organization=org, kind=TerritoryKind.WAREHOUSE, name="South", code="STH"
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            Territory.objects.create(
                organization=org, kind=TerritoryKind.WAREHOUSE, name="Other", code="STH"
            )
        with pytest.raises(IntegrityError), transaction.atomic():
            Territory.objects.create(organization=org, kind=TerritoryKind.WAREHOUSE, name="South")

    def test_two_organisations_may_share_a_code(self):
        for slug in ("acme", "bharat"):
            org = an_org(slug)
            Territory.objects.create(
                organization=org, kind=TerritoryKind.WAREHOUSE, name="South", code="STH"
            )
        assert Territory.objects.filter(code="STH").count() == 2

    def test_grants_of_any_app_sit_at_the_same_root(self):
        org = an_org()
        root = Territory.objects.root_for(org)
        person = somebody(org)
        grant_app_access(
            membership=person,
            app=AppCode.ADMIN,
            role=Role.objects.get(code="admin.org_admin"),
            territories=[root],
        )
        grant_app_access(
            membership=person,
            app=AppCode.DMS,
            role=Role.objects.get(code="dms.fleet_viewer"),
            territories=[root],
        )
        places = dict(
            MembershipAppTerritory.objects.filter(app_access__membership=person).values_list(
                "app_access__app_id", "territory_id"
            )
        )
        assert places == {AppCode.ADMIN: root.pk, AppCode.DMS: root.pk}


def _migrate(target):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([target])
    return executor.loader.project_state(target).apps


def _migrate_to_latest():
    """
    Every app forward to its newest migration. Going back to `0033` also
    unapplies everything after `0034` (`0035`, `0036`, and other apps' that
    depend on them); stopping at `0034` left their tables missing for every
    test that ran after this file (found 2026-12-15, once placing somebody
    began touching the "can see" table).
    """
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())


def _old_root(territory_then, org_id, app):
    """Another app's root, made the way `0025` made them (its own helper)."""
    import importlib

    module = importlib.import_module("core.organizations.migrations.0025_territory_app_trees")
    return module._root_for(territory_then, org_id, app)


@pytest.mark.django_db(
    transaction=True, serialized_rollback=True, databases=["default", TEST_TENANT_ALIAS]
)
class TestTheMerge:
    """`organizations/0034`, run for real: back a step, the old shape made, forward again."""

    def test_other_apps_people_move_to_the_one_root_and_their_roots_go(self):
        org = an_org()
        root = Territory.objects.root_for(org)
        dealer = Territory.objects.create(
            organization=org, kind=TerritoryKind.DEALER, name="Chennai"
        )
        admin = somebody(org, "admin@acme.test")
        grant_app_access(
            membership=admin,
            app=AppCode.ADMIN,
            role=Role.objects.get(code="admin.org_admin"),
            territories=[root],
        )
        rep = somebody(org, "rep@acme.test")
        grant_app_access(
            membership=rep,
            app=AppCode.DMS,
            # DMS Admin: going forward again replays `0042`, which stops for
            # anybody holding one of the old roles (2026-12-17).
            role=Role.objects.get(code="dms.admin"),
            territories=[dealer],
            # Going forward again passes `0041` (2026-12-17), which stops for
            # anybody holding an app with no position.
            position=add_position(organization=org, name="Sales Rep"),
        )
        try:
            then = _migrate(BEFORE)
            # The per-app shape: the Admin panel's people on its own root.
            old_territory = then.get_model("organizations", "Territory")
            old_placement = then.get_model("organizations", "MembershipAppTerritory")
            admin_root = _old_root(old_territory, org.pk, AppCode.ADMIN)
            old_placement.objects.filter(
                app_access__membership_id=admin.pk, app_access__app_id=AppCode.ADMIN
            ).update(territory_id=admin_root.pk)

            _migrate(AFTER)
        finally:
            _migrate_to_latest()

        assert list(Territory.objects.filter(organization=org, is_root=True)) == [root]
        assert not Territory.objects.filter(pk=admin_root.pk).exists()
        assert (
            MembershipAppTerritory.objects.get(app_access__membership=admin).territory_id == root.pk
        )
        assert (
            MembershipAppTerritory.objects.get(app_access__membership=rep).territory_id == dealer.pk
        )
        dealer.refresh_from_db()
        assert dealer.path.startswith(root.path) and dealer.depth == 2

    def test_it_stops_when_another_app_s_root_has_territories(self):
        org = an_org()
        Territory.objects.root_for(org)
        refused = None
        try:
            then = _migrate(BEFORE)
            old_territory = then.get_model("organizations", "Territory")
            crm_root = _old_root(old_territory, org.pk, AppCode.CRM)
            old_territory.objects.filter(pk=crm_root.pk).update(numchild=1)
            child = old_territory.objects.create(
                organization_id=org.pk,
                app_id=AppCode.CRM,
                kind="region",
                name="CRM North",
                path=crm_root.path + "00001",
                depth=2,
                numchild=0,
            )
            try:
                _migrate(AFTER)
            except Exception as error:  # the migration's own error class
                refused = error
            old_territory.objects.filter(pk__in=[child.pk, crm_root.pk]).delete()
        finally:
            _migrate_to_latest()

        assert refused is not None
        assert type(refused).__name__ == "AppTerritoriesInTheWay"
        assert "CRM North" in str(refused)
