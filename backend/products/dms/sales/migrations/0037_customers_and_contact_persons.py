"""
THE CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01) -- part 3 of 3: the data.

1. Every company becomes a BUSINESS customer; its company name is its name.
2. Every contact attached to a company becomes that customer's contact person;
   the OLDEST of each customer's becomes its PRIMARY (today's "first contact").
3. Every contact with NO company becomes an INDIVIDUAL customer -- its name,
   email and mobile, at the contact's territory, made by whoever made the
   contact (so the same people see it) -- and its own primary contact person.
   If that name is already a customer's at the same territory, nothing is
   changed: the migration stops and names them, so a person decides.
4. Every enquiry for a contact alone now names that contact's customer.

Then the rules are tightened: a contact person always has a customer, an
enquiry always has a customer, and one primary per customer (`is_primary` True
or NULL with a unique pair -- MySQL has no partial index).

Assets and requests follow in `dms_site_services/0020`. ONE-WAY: going back
leaves the converted data where it is.
"""

from django.db import migrations, models
from django.db.models import Q
import django.db.models.deletion


def convert(apps, schema_editor):
    db = schema_editor.connection.alias
    Customer = apps.get_model("dms_sales", "Customer")
    Contact = apps.get_model("dms_sales", "Contact")
    Enquiry = apps.get_model("dms_sales", "Enquiry")

    # 1. Companies are businesses.
    for customer in Customer.objects.using(db).filter(company_name=""):
        customer.company_name = customer.name
        customer.customer_type = "BUSINESS"
        customer.save(update_fields=["company_name", "customer_type"])

    # 3, first: a contact alone becomes an individual -- unless its name is taken.
    lone = list(Contact.objects.using(db).filter(customer__isnull=True).order_by("created_at"))
    clashes = []
    for contact in lone:
        name = " ".join(p for p in (contact.first_name, contact.last_name) if p).strip()
        taken = Customer.objects.using(db).filter(
            territory_id=contact.territory_id, name__iexact=name
        )
        if taken.exists():
            clashes.append(name)
    if clashes:
        raise RuntimeError(
            "These contacts have no company and their names are already customers at the "
            "same territory: " + ", ".join(sorted(set(clashes))) + ". Rename the contact or "
            "the customer, then run the migration again."
        )
    for contact in lone:
        name = " ".join(p for p in (contact.first_name, contact.last_name) if p).strip()
        individual = Customer.objects.using(db).create(
            territory_id=contact.territory_id,
            created_by_user_id=contact.created_by_user_id,
            customer_type="INDIVIDUAL",
            name=name,
            email=contact.email,
            mobile=contact.mobile,
        )
        contact.customer = individual
        contact.is_primary = True
        contact.save(update_fields=["customer", "is_primary"])

    # 2. The oldest contact person of each customer is its primary.
    for customer_id in (
        Contact.objects.using(db).values_list("customer_id", flat=True).distinct()
    ):
        people = Contact.objects.using(db).filter(customer_id=customer_id).order_by("created_at")
        if not people.filter(is_primary=True).exists():
            first = people.first()
            first.is_primary = True
            first.save(update_fields=["is_primary"])

    # 4. An enquiry for a contact alone is now for that contact's customer.
    for enquiry in Enquiry.objects.using(db).filter(customer__isnull=True, contact__isnull=False):
        enquiry.customer_id = enquiry.contact.customer_id
        enquiry.save(update_fields=["customer"])
    left = Enquiry.objects.using(db).filter(customer__isnull=True).count()
    if left:
        raise RuntimeError(f"{left} enquiries name neither a company nor a contact.")


class Migration(migrations.Migration):
    dependencies = [("dms_sales", "0036_customer_fields")]

    operations = [
        migrations.RunPython(convert, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="contact",
            name="customer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="contacts",
                to="dms_sales.customer",
            ),
        ),
        migrations.AlterField(
            model_name="enquiry",
            name="customer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="enquiries",
                to="dms_sales.customer",
            ),
        ),
        migrations.AddConstraint(
            model_name="contact",
            constraint=models.UniqueConstraint(
                fields=("customer", "is_primary"), name="uq_contact_one_primary"
            ),
        ),
        migrations.AddConstraint(
            model_name="contact",
            constraint=models.CheckConstraint(
                condition=Q(is_primary=True) | Q(is_primary__isnull=True),
                name="contact_is_primary_true_or_null",
            ),
        ),
    ]
