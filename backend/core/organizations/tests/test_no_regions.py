"""
NO REGION KIND (the owner, 2026-12-22): the territory tree is the business --
dealers, branches, warehouses; the map is the geography tree's (Q152). Every
other placement rule holds as it was. The rules themselves are pinned in
`test_territory_services.py` (the placement table) and `test_admin_territories.py`
(New Territory refuses "region"); this file runs `organizations/0044` for real.
"""

from __future__ import annotations

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, OrganizationStatus, Territory

BEFORE = ("organizations", "0043_custom_dms_roles_at_the_root")
AFTER = ("organizations", "0044_no_regions")


def _migrate(target):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([target])
    return executor.loader.project_state(target).apps


def _migrate_to_latest():
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())


@pytest.mark.django_db(
    transaction=True, serialized_rollback=True, databases=["default", TEST_TENANT_ALIAS]
)
class TestTheSwitchOver:
    def test_it_stops_naming_every_region_left_and_goes_on_once_they_are_gone(self):
        org = Organization.objects.create(
            name="Acme Water",
            slug="acme",
            db_name=TEST_TENANT_ALIAS,
            db_host="127.0.0.1",
            db_port=3306,
            status=OrganizationStatus.ACTIVE,
        )
        root = Territory.objects.root_for(org)
        refused = None
        try:
            then = _migrate(BEFORE)
            old_territory = then.get_model("organizations", "Territory")
            old_territory.objects.filter(pk=root.pk).update(numchild=1)
            region = old_territory.objects.create(
                organization_id=org.pk,
                kind="region",
                name="North Region",
                path=root.path + "00001",
                depth=2,
                numchild=0,
            )
            try:
                _migrate(AFTER)
            except Exception as error:  # the migration's own error class
                refused = error
            still_there = old_territory.objects.filter(pk=region.pk).exists()
            old_territory.objects.filter(pk=region.pk).delete()
            old_territory.objects.filter(pk=root.pk).update(numchild=0)
            _migrate(AFTER)
        finally:
            _migrate_to_latest()

        assert refused is not None
        assert type(refused).__name__ == "RegionsStillExist"
        assert "acme: North Region" in str(refused)
        assert still_there  # nothing changed while refused
