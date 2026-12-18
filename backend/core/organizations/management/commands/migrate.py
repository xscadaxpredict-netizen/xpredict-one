"""
Django's `migrate`, with renamed app labels moved first.

WHY THIS OVERRIDES A BUILT-IN COMMAND (2026-12-16). Services moved from DMS to
SMS and its app label changed (`dms_site_services` -> `sms_services`). Django
keys both the tables and `django_migrations` by label, so before anything else
`migrate` checks the recorded history -- and a database still holding the old
label fails that check (`InconsistentMigrationHistory`), or, worse, gets new
empty tables beside the old ones. The rename has to happen BEFORE Django's own
check, which is only possible here.

So every `migrate` -- the control database at deploy, each tenant through
`migrate_all_tenants` and `provision_tenant`, and test databases -- first runs
`apply_label_renames()` on the database it was given. Idempotent: a database
already moved, or never migrated, is untouched. Nothing else changes.
"""

from __future__ import annotations

from typing import Any

from django.core.management.commands.migrate import Command as DjangoMigrateCommand

from core.organizations.tenancy import apply_label_renames


class Command(DjangoMigrateCommand):
    def handle(self, *args: Any, **options: Any) -> None:
        for old, new in apply_label_renames(options["database"]):
            if options.get("verbosity", 1):
                self.stdout.write(f"Renamed app {old} -> {new} in {options['database']}.")
        super().handle(*args, **options)
