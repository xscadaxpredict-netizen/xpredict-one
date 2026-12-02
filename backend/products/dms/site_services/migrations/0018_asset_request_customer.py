"""
THE CUSTOMER (the owner, 2026-12-01): an asset's and a request's `company`
becomes `customer`. Their "company or contact" checks go first (MySQL will not
rename a column a check names) and come back as needed in later migrations.
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0035_customer_renames"),
        ("dms_site_services", "0017_service_requests"),
    ]

    operations = [
        migrations.RemoveConstraint("asset", "asset_has_company_or_contact"),
        migrations.RemoveConstraint("servicerequest", "request_has_company_or_contact"),
        migrations.RenameField("asset", "company", "customer"),
        migrations.RenameField("servicerequest", "company", "customer"),
    ]
