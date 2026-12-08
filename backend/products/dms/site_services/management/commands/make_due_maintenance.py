"""
THE DAILY SCHEDULED MAINTENANCE RUN (the owner, 2026-12-08, answering Q121):
started by a Linux (systemd) timer at 00:30 India time --
`deploy/xpredict-maintenance.timer` -- and runnable by hand.

For every provisioned organisation, every visit of every live schedule dated
from today to two days ahead with no work order yet gets its work order and an
unassigned appointment (`services.make_due_maintenance()`). A visit that cannot
be made is skipped and printed with why; the others still run. Safe to run
twice: a made date is never made again.

    manage.py make_due_maintenance                # every organisation
    manage.py make_due_maintenance acme-motors    # one, by slug
    manage.py make_due_maintenance --plan         # what would be made; makes nothing
    manage.py make_due_maintenance --date 2026-12-20 --plan   # rehearse a day

In production every `manage.py` call needs `--settings=config.settings.prod`
(the systemd unit sets `DJANGO_SETTINGS_MODULE` instead).
"""

from __future__ import annotations

import datetime
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from core.organizations.models import Organization
from core.organizations.tenancy import register_tenant_connection
from products.dms.site_services import services


class Command(BaseCommand):
    help = "Make the work orders and appointments for scheduled maintenance visits due soon."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "slugs", nargs="*", help="Organisations, by slug. Default: every provisioned one."
        )
        parser.add_argument(
            "--plan", action="store_true", help="List what would be made. Makes nothing."
        )
        parser.add_argument(
            "--date",
            help="Run as if today were this date (YYYY-MM-DD, India's calendar). For checks.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        today = self._date(options["date"])
        organizations = self._select(options["slugs"])
        dry_run = options["plan"]

        from config.routers import current_tenant_db

        failures: list[str] = []
        made = skipped = 0
        for organization in organizations:
            alias = register_tenant_connection(organization)
            token = current_tenant_db.set(alias)
            try:
                report = services.make_due_maintenance(
                    organization=organization, today=today, dry_run=dry_run
                )
            # Broad on purpose: whatever stops one organisation (its database
            # unreachable, say) must not stop the others. Reported, and the
            # command fails at the end so the timer's log shows it.
            except Exception as exc:
                failures.append(organization.slug)
                self.stderr.write(self.style.ERROR(f"{organization.slug}: FAILED -- {exc}"))
                continue
            finally:
                current_tenant_db.reset(token)

            for sm_no, visit, wo_no in report.made:
                verb = "would make" if dry_run else f"made {wo_no} for"
                self.stdout.write(f"{organization.slug}: {sm_no} {verb} {visit:%d %b %Y}")
            for sm_no, visit, reason in report.skipped:
                self.stdout.write(
                    self.style.WARNING(
                        f"{organization.slug}: {sm_no} SKIPPED {visit:%d %b %Y} -- {reason}"
                    )
                )
            made += len(report.made)
            skipped += len(report.skipped)

        word = "would be made" if dry_run else "made"
        self.stdout.write(f"Visits {word}: {made}. Skipped: {skipped}.")
        if failures:
            raise CommandError(f"{len(failures)} organisation(s) failed: {', '.join(failures)}")

    def _date(self, raw: str | None) -> datetime.date | None:
        if not raw:
            return None
        try:
            return datetime.date.fromisoformat(raw)
        except ValueError as exc:
            raise CommandError(f"--date wants YYYY-MM-DD, not {raw!r}.") from exc

    def _select(self, slugs: list[str]) -> list[Organization]:
        """Every provisioned organisation, or the ones named -- a mistyped slug is an error."""
        if not slugs:
            return [o for o in Organization.objects.order_by("slug") if o.is_ready]
        found = {o.slug: o for o in Organization.objects.filter(slug__in=slugs)}
        missing = [slug for slug in slugs if slug not in found]
        if missing:
            raise CommandError(f"No organisation with slug(s): {', '.join(missing)}")
        not_ready = [slug for slug, o in found.items() if not o.is_ready]
        if not_ready:
            raise CommandError(f"Not provisioned yet: {', '.join(not_ready)}")
        return [found[slug] for slug in slugs]
