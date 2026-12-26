"""
RENAMING TABLES IN PLACE, for the migrations that moved every tenant table to the app that owns it
(the owner, 2026-12-24; `context/22-TENANT-TABLES-BLUEPRINT.md`). Rows, columns, links and their
data stay where they are: only names change.

FROZEN: migrations that have run on real databases call these. Add to it; do not change it.

SAFE TO RUN AGAIN. MySQL commits a rename at once, so a migration stopped half way starts over with
some names already new: those are skipped. Both names present is refused, for a person to look at.
"""

from __future__ import annotations


def _tables(connection) -> set[str]:
    with connection.cursor() as cursor:
        return set(connection.introspection.table_names(cursor))


def rename_tables(connection, moves: dict[str, str]) -> None:
    """All of them in ONE statement, which MySQL carries out whole or not at all."""
    there = _tables(connection)
    clash = [new for old, new in moves.items() if old in there and new in there]
    if clash:
        raise RuntimeError(
            f"Both the old and the new table exist for {', '.join(clash)}. "
            "Decide which one is real before migrating this database."
        )
    gone = [old for old, new in moves.items() if old not in there and new not in there]
    if gone:
        raise RuntimeError(f"Missing: {', '.join(gone)}. This database is not as expected.")
    todo = [(old, new) for old, new in moves.items() if old in there]
    if not todo:
        return
    quote = connection.ops.quote_name
    pairs = ", ".join(f"{quote(old)} TO {quote(new)}" for old, new in todo)
    with connection.cursor() as cursor:
        cursor.execute(f"RENAME TABLE {pairs}")


def rename_indexes(connection, moves: dict[str, dict[str, str]]) -> None:
    """`{table: {old index: new index}}`: Django names an index after its table."""
    quote = connection.ops.quote_name
    with connection.cursor() as cursor:
        for table, indexes in moves.items():
            there = set(connection.introspection.get_constraints(cursor, table))
            for old, new in indexes.items():
                if old in there:
                    cursor.execute(
                        f"ALTER TABLE {quote(table)} RENAME INDEX {quote(old)} TO {quote(new)}"
                    )


def renames(tables: dict[str, str], indexes: dict[str, dict[str, str]]):
    """`(forwards, backwards)` for a `RunPython`; `indexes` is keyed by the NEW table name."""

    def forwards(apps, schema_editor):
        rename_tables(schema_editor.connection, tables)
        rename_indexes(schema_editor.connection, indexes)

    def backwards(apps, schema_editor):
        back = {table: {new: old for old, new in names.items()} for table, names in indexes.items()}
        rename_indexes(schema_editor.connection, back)
        rename_tables(schema_editor.connection, {new: old for old, new in tables.items()})

    return forwards, backwards


def refuse_unless_moved(table: str, into: str, link: str):
    """
    A `RunPython` for just before `table` is dropped: every row of it must be in `into`, under
    `link`. Anything missing stops the migration with both tables still there.
    """

    def check(apps, schema_editor):
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(
                f"SELECT COUNT(*) FROM {table} o LEFT JOIN {into} n ON n.id = o.id "  # noqa: S608 -- our own names
                f"AND n.{link} IS NOT NULL WHERE n.id IS NULL"
            )
            missing = cursor.fetchone()[0]
        if missing:
            raise RuntimeError(f"{missing} rows of {table} are not in {into}: not dropping it.")

    return check
