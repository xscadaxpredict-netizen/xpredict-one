"""
THE CUSTOMER HOLDS THE CONTACT DETAILS (the owner, 2026-11-27). An enquiry is
linked to its customer, so its own contact person, phone, address and pincode
were a second copy: they go, and address and pincode come back to the customer
(`0020` dropped them a day earlier).

In order:
1. `Customer.address` and `Customer.pincode` are added back.
2. Every enquiry gets a customer: one with none is linked to the customer of
   its name at its territory (any case), made from the enquiry if there is
   none -- the rule `create_enquiry()` follows.
3. Each customer is given what its enquiries knew, filling only what is empty
   (the most recent enquiry first): contact person, phone, address, pincode.
4. `Enquiry.customer` becomes required, and the enquiry's four fields go.

A TENANT migration: production needs `migrate_all_tenants` (C69). Data in the
four enquiry columns that differs from its customer's is not kept.
"""

from django.db import migrations, models
import django.db.models.deletion


FIELDS = ("contact_person", "phone", "address", "pincode")


def link_and_copy(apps, schema_editor):
    db = schema_editor.connection.alias
    Customer = apps.get_model("dms_sales", "Customer")
    Enquiry = apps.get_model("dms_sales", "Enquiry")

    # 2. Every enquiry gets a customer.
    for enquiry in Enquiry.objects.using(db).filter(customer__isnull=True):
        name = (enquiry.customer_name or "").strip() or "Unnamed customer"
        customer = (
            Customer.objects.using(db)
            .filter(territory_id=enquiry.territory_id, name__iexact=name)
            .first()
        )
        if customer is None:
            customer = Customer.objects.using(db).create(
                territory_id=enquiry.territory_id,
                name=name,
                created_by_user_id=enquiry.created_by_user_id,
                **{field: getattr(enquiry, field) or "" for field in FIELDS},
            )
        enquiry.customer_id = customer.id
        enquiry.save(update_fields=["customer"])

    # 3. Fill each customer's empty details from its enquiries, newest first.
    for customer in Customer.objects.using(db).all():
        missing = [field for field in FIELDS if not getattr(customer, field)]
        if not missing:
            continue
        for enquiry in Enquiry.objects.using(db).filter(customer_id=customer.id).order_by(
            "-created_at"
        ):
            for field in list(missing):
                value = getattr(enquiry, field)
                if value:
                    setattr(customer, field, value)
                    missing.remove(field)
            if not missing:
                break
        customer.save(update_fields=list(FIELDS))


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0020_customer_name_and_contact_only"),
    ]

    operations = [
        migrations.AddField(
            model_name="customer",
            name="address",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="customer",
            name="pincode",
            field=models.CharField(blank=True, default="", max_length=10),
        ),
        migrations.RunPython(link_and_copy, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="enquiry",
            name="customer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="enquiries",
                to="dms_sales.customer",
            ),
        ),
        migrations.RemoveField(model_name="enquiry", name="contact_person"),
        migrations.RemoveField(model_name="enquiry", name="phone"),
        migrations.RemoveField(model_name="enquiry", name="address"),
        migrations.RemoveField(model_name="enquiry", name="pincode"),
    ]
