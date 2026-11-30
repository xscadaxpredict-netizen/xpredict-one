"""
A CUSTOMER IS A COMPANY WITH CONTACTS (the owner, 2026-11-30).

`Customer` is RENAMED `Company` (its table too: every row, number and link
kept), gains a billing and a shipping address (Street 1, Street 2, City,
State, Zip Code, Country), and loses its contact person, phone, address and
pincode, which become:

- address -> billing and shipping Street 1; pincode -> both Zip Codes. City,
  State and Country stay blank: the old address was one free-text box, and
  splitting it would be a guess.
- contact person / phone -> the company's first CONTACT (named after the
  contact person, else the company), with the company's email; every enquiry
  of that company names it as its contact.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

import uuid

import django.db.models.deletion
from django.db import migrations, models

ADDRESS = [
    ("street1", 255),
    ("street2", 255),
    ("city", 100),
    ("state", 100),
    ("zip_code", 20),
    ("country", 100),
]


def address_fields():
    return [
        migrations.AddField(
            model_name="company",
            name=f"{kind}_{part}",
            field=models.CharField(blank=True, default="", max_length=length),
        )
        for kind in ("billing", "shipping")
        for part, length in ADDRESS
    ]


def convert(apps, schema_editor):
    db = schema_editor.connection.alias
    Company = apps.get_model("dms_sales", "Company")
    Contact = apps.get_model("dms_sales", "Contact")
    Enquiry = apps.get_model("dms_sales", "Enquiry")

    for company in Company.objects.using(db).all():
        address, pincode = company.address.strip(), company.pincode.strip()
        company.billing_street1 = company.shipping_street1 = address[:255]
        company.billing_zip_code = company.shipping_zip_code = pincode[:20]
        company.save(
            update_fields=[
                "billing_street1",
                "shipping_street1",
                "billing_zip_code",
                "shipping_zip_code",
            ]
        )
        if not (company.contact_person.strip() or company.phone.strip()):
            continue
        contact = Contact.objects.using(db).create(
            territory_id=company.territory_id,
            company_id=company.id,
            name=(company.contact_person.strip() or company.name)[:255],
            email=company.email,
            phone=company.phone,
            created_by_user_id=company.created_by_user_id,
        )
        Enquiry.objects.using(db).filter(customer_id=company.id).update(contact_id=contact.id)


def unconvert(apps, schema_editor):
    db = schema_editor.connection.alias
    Company = apps.get_model("dms_sales", "Company")
    Contact = apps.get_model("dms_sales", "Contact")
    for company in Company.objects.using(db).all():
        first = Contact.objects.using(db).filter(company_id=company.id).order_by("created_at").first()
        company.address = company.billing_street1
        company.pincode = company.billing_zip_code[:10]
        company.contact_person = first.name if first else ""
        company.phone = first.phone if first else ""
        company.save(update_fields=["address", "pincode", "contact_person", "phone"])


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0030_sales_order_flow"),
    ]

    operations = [
        migrations.RenameModel(old_name="Customer", new_name="Company"),
        *address_fields(),
        migrations.CreateModel(
            name="Contact",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by_user_id", models.UUIDField(blank=True, editable=False, null=True)),
                ("updated_by_user_id", models.UUIDField(blank=True, editable=False, null=True)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("territory_id", models.UUIDField(db_index=True)),
                ("name", models.CharField(max_length=255)),
                ("email", models.EmailField(blank=True, default="", max_length=254)),
                ("phone", models.CharField(blank=True, default="", max_length=20)),
                (
                    "company",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="contacts",
                        to="dms_sales.company",
                    ),
                ),
            ],
            options={
                "ordering": ["created_at"],
                "indexes": [
                    models.Index(
                        fields=["territory_id", "company_id"], name="dms_sales_c_territo_f01c39_idx"
                    )
                ],
            },
        ),
        migrations.AddField(
            model_name="enquiry",
            name="contact",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="enquiries",
                to="dms_sales.contact",
            ),
        ),
        migrations.RunPython(convert, unconvert),
        migrations.RemoveField(model_name="company", name="contact_person"),
        migrations.RemoveField(model_name="company", name="phone"),
        migrations.RemoveField(model_name="company", name="address"),
        migrations.RemoveField(model_name="company", name="pincode"),
        # The indexes are named after the model, so they take its new name.
        migrations.RenameIndex(
            model_name="company",
            new_name="dms_sales_c_territo_59c9e7_idx",
            old_name="dms_sales_c_territo_611c50_idx",
        ),
        migrations.RenameIndex(
            model_name="company",
            new_name="dms_sales_c_territo_0672cc_idx",
            old_name="dms_sales_c_territo_0dd442_idx",
        ),
    ]
