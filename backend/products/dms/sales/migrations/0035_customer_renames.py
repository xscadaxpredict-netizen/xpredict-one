"""
THE CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01) -- part 1 of 3: renames.

`Company` becomes `Customer` (its table back to `dms_sales_customer`); a
contact's `company` becomes `customer`, its `name` becomes `first_name` and its
`phone` becomes `mobile`. Renames only, so nothing is copied and every id stays:
everything that points at a company or contact still points at the same row.
`0036` adds the new fields, `0037` converts the data and tightens the rules.
"""

from django.db import migrations


class Migration(migrations.Migration):
    # AFTER every migration that made a link to `Company` (assets and requests):
    # renaming first would leave them pointing at a model that no longer exists.
    dependencies = [
        ("dms_sales", "0034_quotation_validity"),
        ("dms_site_services", "0017_service_requests"),
    ]

    operations = [
        migrations.RenameModel("Company", "Customer"),
        migrations.RenameField("contact", "company", "customer"),
        migrations.RenameField("contact", "name", "first_name"),
        migrations.RenameField("contact", "phone", "mobile"),
    ]
