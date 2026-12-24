"""
A renamed app label moves its tables and migration history in place (2026-12-16).

`dms_site_services` became `sms_services` when Services moved to SMS. Django
keys tables and `django_migrations` by label, so without this step `migrate`
refuses the history (control database) or builds new empty tables beside the
old ones (tenant databases). Exercised here on throwaway labels, so the test
does not depend on any real app's state.
"""

from __future__ import annotations

import pytest
from django.db import connections
from django.db.migrations.recorder import MigrationRecorder

from conftest import TEST_TENANT_ALIAS
from core.organizations import tenancy

# `serialized_rollback`: a transactional test empties the database after itself, and
# without it the seeded apps and roles never come back for the tests that follow.
pytestmark = pytest.mark.django_db(
    databases=["default", TEST_TENANT_ALIAS], transaction=True, serialized_rollback=True
)

OLD, NEW = "zzoldapp", "zznewapp"


@pytest.fixture
def db_with_old_label(monkeypatch):
    monkeypatch.setattr(tenancy, "LABEL_RENAMES", ((OLD, NEW),))
    connection = connections[TEST_TENANT_ALIAS]
    MigrationRecorder(connection).ensure_schema()
    with connection.cursor() as cursor:
        cursor.execute("CREATE TABLE zzoldapp_thing (id INT PRIMARY KEY, note VARCHAR(20))")
        cursor.execute("INSERT INTO zzoldapp_thing VALUES (1, 'kept')")
        cursor.execute(
            "INSERT INTO django_migrations (app, name, applied) VALUES (%s, '0001_initial', NOW())",
            [OLD],
        )
    yield connection
    with connection.cursor() as cursor:
        for table in (f"{OLD}_thing", f"{NEW}_thing", f"{NEW}_other", f"{OLD}_other"):
            cursor.execute(f"DROP TABLE IF EXISTS {table}")
        cursor.execute("DELETE FROM django_migrations WHERE app IN (%s, %s)", [OLD, NEW])


def _tables(connection) -> set[str]:
    with connection.cursor() as cursor:
        return set(connection.introspection.table_names(cursor))


def _apps(connection) -> set[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT DISTINCT app FROM django_migrations WHERE app IN (%s, %s)", [OLD, NEW]
        )
        return {row[0] for row in cursor.fetchall()}


def test_tables_and_history_move_with_their_rows(db_with_old_label):
    connection = db_with_old_label
    assert tenancy.pending_label_renames(TEST_TENANT_ALIAS) == [(OLD, NEW)]

    assert tenancy.apply_label_renames(TEST_TENANT_ALIAS) == [(OLD, NEW)]

    tables = _tables(connection)
    assert f"{NEW}_thing" in tables and f"{OLD}_thing" not in tables
    with connection.cursor() as cursor:
        cursor.execute("SELECT note FROM zznewapp_thing WHERE id = 1")
        assert cursor.fetchone()[0] == "kept"
    assert _apps(connection) == {NEW}


def test_a_second_run_does_nothing(db_with_old_label):
    tenancy.apply_label_renames(TEST_TENANT_ALIAS)

    assert tenancy.pending_label_renames(TEST_TENANT_ALIAS) == []
    assert tenancy.apply_label_renames(TEST_TENANT_ALIAS) == []
    assert f"{NEW}_thing" in _tables(db_with_old_label)


def test_refuses_when_the_new_name_already_has_a_table(db_with_old_label):
    connection = db_with_old_label
    with connection.cursor() as cursor:
        cursor.execute(f"CREATE TABLE {NEW}_thing (id INT PRIMARY KEY)")

    with pytest.raises(RuntimeError, match="already"):
        tenancy.apply_label_renames(TEST_TENANT_ALIAS)

    # Nothing moved: both copies stay for a person to decide.
    assert {f"{OLD}_thing", f"{NEW}_thing"} <= _tables(connection)
    assert _apps(connection) == {OLD}


def test_the_real_rename_is_declared():
    assert ("dms_site_services", "sms_services") in tenancy.LABEL_RENAMES
