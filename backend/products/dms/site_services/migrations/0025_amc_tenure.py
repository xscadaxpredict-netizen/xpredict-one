"""
AMC TENURE (the owner, 2026-12-04): an AMC plan runs for a fixed TENURE -- 3, 6
or 9 months, or 1 to 5 years -- from its start date, and its END DATE is worked
out from them (the day before the same date that many months later), never
typed.

Plans made before this (step 1-3, the same day) had a typed end date. Each one
gets the tenure its dates already are; one whose dates are no tenure at all
gets the shortest tenure that still covers its whole period, and its end date
moves out to match -- cover is never shortened. (Production has none; locally
it is one test plan of exactly one year.)

TENANT MIGRATION: production needs `migrate_all_tenants` (C69).
"""

import calendar
import datetime

from django.db import migrations, models

TENURES = [3, 6, 9, 12, 24, 36, 48, 60]


def end_date(start: datetime.date, months: int) -> datetime.date:
    """`services.amc_end_date()`, frozen here as it was written."""
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    last = calendar.monthrange(year, month)[1]
    if start.day > last:
        return datetime.date(year, month, last)
    return datetime.date(year, month, start.day) - datetime.timedelta(days=1)


def give_tenures(apps, schema_editor):
    AmcPlan = apps.get_model("dms_site_services", "AmcPlan")
    for plan in AmcPlan.objects.all():
        exact = [m for m in TENURES if end_date(plan.start_date, m) == plan.end_date]
        covering = [m for m in TENURES if end_date(plan.start_date, m) >= plan.end_date]
        plan.tenure_months = exact[0] if exact else (covering[0] if covering else TENURES[-1])
        plan.end_date = end_date(plan.start_date, plan.tenure_months)
        plan.save(update_fields=["tenure_months", "end_date"])


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0043_order_from_and_to'),
        ('dms_site_services', '0024_amc_plans'),
    ]

    operations = [
        migrations.AddField(
            model_name='amcplan',
            name='tenure_months',
            field=models.PositiveSmallIntegerField(choices=[(3, '3 months'), (6, '6 months'), (9, '9 months'), (12, '1 year'), (24, '2 years'), (36, '3 years'), (48, '4 years'), (60, '5 years')], default=12),
        ),
        migrations.RunPython(give_tenures, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='amcplan',
            constraint=models.CheckConstraint(condition=models.Q(('tenure_months__in', [3, 6, 9, 12, 24, 36, 48, 60])), name='amc_plan_tenure_is_a_choice'),
        ),
    ]
