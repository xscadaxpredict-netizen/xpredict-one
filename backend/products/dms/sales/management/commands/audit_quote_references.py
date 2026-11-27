"""
List quotes whose reference breaks the rule in services._quote_site.

    python manage.py audit_quote_references            # every organisation
    python manage.py audit_quote_references acme-motors

Read-only. It reports; it never changes data, because each finding needs a
person's decision (delete the draft, or confirm the customer's order first).

What it reports, per organisation (a quote's only link is its enquiry; its
order is that enquiry's -- 2026-11-27):
- AMC quotes still marked as for the enquiry although it has an active order.
  (An AMC on an OPEN enquiry is allowed: one offered for a site we have not
  sold.)
- Confirmed AMC quotes not marked as for an order.
- Standard quotes marked as for an order -- a standard quote is for an enquiry.
- Quotes marked as for an order whose enquiry has no order.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from config.routers import current_tenant_db
from core.organizations.models import Organization
from core.organizations.tenancy import register_tenant_connection


class Command(BaseCommand):
    help = "Report quotes whose enquiry / site reference is inconsistent (read-only)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("slugs", nargs="*", help="Organisation slugs (default: all).")

    def handle(self, *args: Any, **options: Any) -> None:
        from products.dms.sales.models import Quotation

        qs = Organization.objects.all()
        if options["slugs"]:
            qs = qs.filter(slug__in=options["slugs"])
            missing = set(options["slugs"]) - set(qs.values_list("slug", flat=True))
            if missing:
                raise CommandError(f"No organisation with slug: {', '.join(sorted(missing))}")

        total = 0
        for org in qs.order_by("slug"):
            if not org.is_ready:
                self.stdout.write(f"{org.slug}: skipped (not provisioned)")
                continue
            token = current_tenant_db.set(register_tenant_connection(org))
            try:
                # A quote's only link is its enquiry (2026-11-27, `0025`); its
                # order is that enquiry's. These are the ways the two can disagree.
                quotes = Quotation._base_manager.select_related("enquiry__customer")
                amc = quotes.filter(quote_type="AMC")
                on_order = quotes.filter(reference_type="ORDER_CONFIRMATION")
                findings = [
                    (
                        "AMC quote still on the enquiry although the enquiry has an active order",
                        amc.filter(
                            reference_type="ENQUIRY",
                            enquiry__confirmed_site__is_active=True,
                        ),
                    ),
                    (
                        "Confirmed AMC quote not on an order",
                        amc.filter(status="CONFIRMED").exclude(reference_type="ORDER_CONFIRMATION"),
                    ),
                    (
                        "Standard quote marked as for an order",
                        on_order.exclude(quote_type="AMC"),
                    ),
                    (
                        "Quote for an order whose enquiry has no order",
                        on_order.filter(enquiry__confirmed_site__isnull=True),
                    ),
                ]
                lines = [
                    f"  - {label}: {q.quote_no} ({q.id}) on enquiry {q.enquiry.customer.name}"
                    for label, rows in findings
                    for q in rows
                ]
            finally:
                current_tenant_db.reset(token)
            total += len(lines)
            self.stdout.write(f"{org.slug}: {len(lines)} finding(s)")
            for line in lines:
                self.stdout.write(line)

        ok = "" if total else " Every quote references the right record."
        self.stdout.write(f"\n{total} finding(s) in total.{ok}")
