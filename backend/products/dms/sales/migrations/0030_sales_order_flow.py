"""
ENQUIRY -> QUOTATION -> SALES ORDER (the owner, 2026-11-28).

Schema: sales orders and their lines, the status history; quotes lose
`reference_type` and `oc_number` (the OC number is the order's now); new
status words.

Data, before the two quote columns go:

- Quotes: QUOTE_SENT -> SENT; EXPIRED (never set by anything) -> SENT. Every
  quote's reference is its enquiry's number.
- Every CONFIRMED quote becomes a CONFIRMED sales order carrying the quote's OC
  number (else its site's, else a fresh one), its lines and customer, at its
  enquiry's site (an AMC: its enquiry's site, which is where the old model put
  every AMC). An AMC confirmed before contract dates existed is given one year
  from the day it was last saved. An enquiry that had BOTH a confirmed machine
  quote and a confirmed AMC gets both orders: the old model allowed it, and
  voiding one is the owner's call, not a migration's.
- Enquiries: worked out again from their documents -- Closed with a confirmed
  order, Lost when every quote is rejected (or already LOST with no live
  quote), Quoted with a draft or sent quote, Open otherwise.

No real customer data exists yet (2026-11-28). A TENANT migration: production
needs `migrate_all_tenants` (C69).
"""

import datetime
import uuid

import django.db.models.deletion
import django.db.models.expressions
import django.utils.timezone
from django.db import migrations, models


def _labels_fy(day):
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


def convert(apps, schema_editor):
    db = schema_editor.connection.alias
    Enquiry = apps.get_model("dms_sales", "Enquiry")
    Quotation = apps.get_model("dms_sales", "Quotation")
    ConfirmedSite = apps.get_model("dms_sales", "ConfirmedSite")
    SalesOrder = apps.get_model("dms_sales", "SalesOrder")
    SalesOrderItem = apps.get_model("dms_sales", "SalesOrderItem")

    Quotation.objects.using(db).filter(status__in=["QUOTE_SENT", "EXPIRED"]).update(status="SENT")
    for quote in Quotation.objects.using(db).select_related("enquiry"):
        if quote.reference_no != quote.enquiry.enquiry_no:
            quote.reference_no = quote.enquiry.enquiry_no or None
            quote.save(update_fields=["reference_no"])

    taken = set(SalesOrder.objects.using(db).values_list("order_no", flat=True))
    for quote in (
        Quotation.objects.using(db)
        .filter(status="CONFIRMED")
        .select_related("enquiry", "enquiry__customer")
        .order_by("created_at")
    ):
        enquiry = quote.enquiry
        site = ConfirmedSite.objects.using(db).filter(enquiry_id=enquiry.id).first()
        if site is None:
            # A confirmed quote with no site cannot be an order (a confirmed
            # order always has its site): it goes back to sent.
            quote.status = "SENT"
            quote.save(update_fields=["status"])
            continue
        number = quote.oc_number or (site.oc_number if quote.quote_type != "AMC" else "")
        if not number or number in taken:
            number = f"OC/MIGRATED/{_labels_fy(quote.updated_at.date())}/{quote.id.hex[:8].upper()}"
        taken.add(number)
        customer = enquiry.customer
        amc = quote.quote_type == "AMC"
        start = quote.updated_at.date() if amc else None
        order = SalesOrder.objects.using(db).create(
            territory_id=enquiry.territory_id,
            enquiry_id=enquiry.id,
            quotation_id=quote.id,
            site_id=site.id,
            order_no=number,
            order_type=quote.quote_type,
            status="CONFIRMED",
            order_date=quote.updated_at.date(),
            customer_name=customer.name,
            contact_person=quote.to_contact_person or customer.contact_person,
            phone=quote.to_phone or customer.phone,
            email=quote.to_email or customer.email,
            gst=quote.to_gst,
            billing_address=quote.to_address or customer.address,
            shipping_address=site.address or customer.address,
            shipping_pincode=site.pincode or customer.pincode,
            amc_type=quote.amc_type if amc else "",
            service_interval=quote.service_interval if amc else "",
            amc_start=start,
            amc_end=(start + datetime.timedelta(days=364)) if amc else None,
            terms=quote.terms,
            confirmed_at=quote.updated_at,
            created_by_user_id=quote.created_by_user_id,
        )
        for line in quote.items.all():
            SalesOrderItem.objects.using(db).create(
                territory_id=enquiry.territory_id,
                sales_order_id=order.id,
                product_id=line.product_id,
                description=line.description,
                hsn_code=line.hsn_code,
                unit=line.unit,
                locked_base_price=line.locked_base_price,
                locked_margin=line.locked_margin,
                locked_gst_rate=line.locked_gst_rate,
                quantity=line.quantity,
                created_by_user_id=line.created_by_user_id,
            )

    for enquiry in Enquiry.objects.using(db).all():
        if SalesOrder.objects.using(db).filter(enquiry_id=enquiry.id, status="CONFIRMED").exists():
            status = "CLOSED"
        else:
            statuses = set(
                Quotation.objects.using(db)
                .filter(enquiry_id=enquiry.id)
                .values_list("status", flat=True)
            )
            if statuses == {"REJECTED"} or (enquiry.status == "LOST" and not statuses):
                status = "LOST"
            elif statuses:
                status = "QUOTED"
            else:
                status = "OPEN"
        if status != enquiry.status:
            enquiry.status = status
            enquiry.save(update_fields=["status"])


def unconvert(apps, schema_editor):
    """Back to the old words. Orders go; their numbers return to the quotes."""
    db = schema_editor.connection.alias
    Enquiry = apps.get_model("dms_sales", "Enquiry")
    Quotation = apps.get_model("dms_sales", "Quotation")
    SalesOrder = apps.get_model("dms_sales", "SalesOrder")

    for order in SalesOrder.objects.using(db).filter(status="CONFIRMED"):
        Quotation.objects.using(db).filter(id=order.quotation_id).update(
            oc_number=order.order_no,
            reference_type="ORDER_CONFIRMATION" if order.order_type == "AMC" else "ENQUIRY",
        )
    SalesOrder.objects.using(db).all().delete()
    Quotation.objects.using(db).filter(status="SENT").update(status="QUOTE_SENT")
    Enquiry.objects.using(db).filter(status="CLOSED").update(status="CONFIRMED")
    Enquiry.objects.using(db).filter(status__in=["OPEN", "QUOTED"]).update(status="PENDING")


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0029_item_inventory'),
    ]

    operations = [
        migrations.AlterField(
            model_name='enquiry',
            name='status',
            field=models.CharField(choices=[('OPEN', 'Open'), ('QUOTED', 'Quoted'), ('CLOSED', 'Closed'), ('LOST', 'Lost')], default='OPEN', max_length=20),
        ),
        migrations.AlterField(
            model_name='quotation',
            name='status',
            field=models.CharField(choices=[('DRAFT', 'Draft'), ('SENT', 'Sent'), ('CONFIRMED', 'Confirmed'), ('REJECTED', 'Rejected')], default='DRAFT', max_length=20),
        ),
        migrations.CreateModel(
            name='SalesOrder',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('order_no', models.CharField(max_length=50)),
                ('order_type', models.CharField(choices=[('STANDARD', 'Standard'), ('AMC', 'AMC')], max_length=10)),
                ('status', models.CharField(choices=[('DRAFT', 'Draft'), ('CONFIRMED', 'Confirmed'), ('VOID', 'Void')], default='DRAFT', max_length=20)),
                ('order_date', models.DateField(default=django.utils.timezone.localdate)),
                ('expected_date', models.DateField(blank=True, null=True)),
                ('customer_name', models.CharField(blank=True, default='', max_length=255)),
                ('contact_person', models.CharField(blank=True, default='', max_length=255)),
                ('phone', models.CharField(blank=True, default='', max_length=20)),
                ('email', models.EmailField(blank=True, default='', max_length=254)),
                ('gst', models.CharField(blank=True, default='', max_length=20)),
                ('billing_address', models.TextField(blank=True, default='')),
                ('shipping_address', models.TextField(blank=True, default='')),
                ('shipping_pincode', models.CharField(blank=True, default='', max_length=10)),
                ('amc_type', models.CharField(blank=True, choices=[('COMPREHENSIVE', 'Comprehensive'), ('NON_COMPREHENSIVE', 'Non-Comprehensive')], default='', max_length=20)),
                ('service_interval', models.CharField(blank=True, default='', max_length=50)),
                ('amc_start', models.DateField(blank=True, null=True)),
                ('amc_end', models.DateField(blank=True, null=True)),
                ('terms', models.TextField(blank=True, default='')),
                ('notes', models.TextField(blank=True, default='')),
                ('confirmed_at', models.DateTimeField(blank=True, null=True)),
                ('voided_at', models.DateTimeField(blank=True, null=True)),
                ('void_reason', models.TextField(blank=True, default='')),
                ('enquiry', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='sales_orders', to='dms_sales.enquiry')),
                ('quotation', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='sales_orders', to='dms_sales.quotation')),
                ('site', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='sales_orders', to='dms_sales.confirmedsite')),
            ],
        ),
        migrations.CreateModel(
            name='SalesOrderItem',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('description', models.CharField(max_length=500)),
                ('hsn_code', models.CharField(blank=True, default='', max_length=20)),
                ('unit', models.CharField(blank=True, default='', max_length=20)),
                ('locked_base_price', models.DecimalField(decimal_places=2, max_digits=12)),
                ('locked_margin', models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                ('locked_gst_rate', models.DecimalField(decimal_places=2, default=18, max_digits=5)),
                ('quantity', models.PositiveIntegerField(default=1)),
                ('taxable_amount', models.GeneratedField(db_persist=True, expression=django.db.models.expressions.CombinedExpression(django.db.models.expressions.CombinedExpression(models.F('quantity'), '*', models.F('locked_base_price')), '*', django.db.models.expressions.CombinedExpression(models.Value(1), '+', django.db.models.expressions.CombinedExpression(models.F('locked_margin'), '/', models.Value(100)))), output_field=models.DecimalField(decimal_places=2, max_digits=14))),
                ('gst_amount', models.GeneratedField(db_persist=True, expression=django.db.models.expressions.CombinedExpression(django.db.models.expressions.CombinedExpression(django.db.models.expressions.CombinedExpression(django.db.models.expressions.CombinedExpression(models.F('quantity'), '*', models.F('locked_base_price')), '*', django.db.models.expressions.CombinedExpression(models.Value(1), '+', django.db.models.expressions.CombinedExpression(models.F('locked_margin'), '/', models.Value(100)))), '*', models.F('locked_gst_rate')), '/', models.Value(100)), output_field=models.DecimalField(decimal_places=2, max_digits=14))),
                ('total_amount', models.GeneratedField(db_persist=True, expression=django.db.models.expressions.CombinedExpression(django.db.models.expressions.CombinedExpression(django.db.models.expressions.CombinedExpression(models.F('quantity'), '*', models.F('locked_base_price')), '*', django.db.models.expressions.CombinedExpression(models.Value(1), '+', django.db.models.expressions.CombinedExpression(models.F('locked_margin'), '/', models.Value(100)))), '*', django.db.models.expressions.CombinedExpression(models.Value(1), '+', django.db.models.expressions.CombinedExpression(models.F('locked_gst_rate'), '/', models.Value(100)))), output_field=models.DecimalField(decimal_places=2, max_digits=14))),
                ('product', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='sales_order_items', to='dms_sales.productcatalog')),
                ('sales_order', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='dms_sales.salesorder')),
            ],
            options={
                'ordering': ['created_at'],
            },
        ),
        migrations.CreateModel(
            name='SalesStatusChange',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('document', models.CharField(choices=[('ENQUIRY', 'Enquiry'), ('QUOTATION', 'Quotation'), ('SALES_ORDER', 'Sales order')], max_length=20)),
                ('document_id', models.UUIDField()),
                ('from_status', models.CharField(blank=True, default='', max_length=20)),
                ('to_status', models.CharField(max_length=20)),
                ('reason', models.TextField(blank=True, default='')),
                ('enquiry', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='status_changes', to='dms_sales.enquiry')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='salesorder',
            index=models.Index(fields=['territory_id', 'status'], name='dms_sales_s_territo_77aada_idx'),
        ),
        migrations.AddIndex(
            model_name='salesorder',
            index=models.Index(fields=['territory_id', '-created_at'], name='dms_sales_s_territo_24ca52_idx'),
        ),
        migrations.AddConstraint(
            model_name='salesorder',
            constraint=models.UniqueConstraint(fields=('order_no',), name='uq_sales_order_no'),
        ),
        migrations.AddConstraint(
            model_name='salesorder',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('status', 'CONFIRMED'), _negated=True), ('site__isnull', False), _connector='OR'), name='sales_order_confirmed_has_site'),
        ),
        migrations.AddConstraint(
            model_name='salesorder',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('amc_end__isnull', True), ('amc_start__isnull', True), ('order_type', 'STANDARD')), models.Q(('order_type', 'AMC'), ('status', 'DRAFT')), models.Q(('amc_end__gte', models.F('amc_start')), ('amc_end__isnull', False), ('amc_start__isnull', False), ('order_type', 'AMC')), _connector='OR'), name='sales_order_amc_period'),
        ),
        migrations.AddIndex(
            model_name='salesorderitem',
            index=models.Index(fields=['territory_id', 'sales_order_id'], name='dms_sales_s_territo_2ec8b5_idx'),
        ),
        migrations.AddIndex(
            model_name='salesstatuschange',
            index=models.Index(fields=['territory_id', 'document_id'], name='dms_sales_s_territo_038623_idx'),
        ),
        migrations.RunPython(convert, unconvert),
        migrations.RemoveField(
            model_name='quotation',
            name='oc_number',
        ),
        migrations.RemoveField(
            model_name='quotation',
            name='reference_type',
        ),
    ]
