from __future__ import annotations

from rest_framework import serializers

from products.dms.purchase.api.serializers import (
    CancelPurchaseOrderSerializer,
    PurchaseOrderItemWriteSerializer,
    PurchaseOrderReadSerializer,
    PurchaseOrderWriteSerializer,
    VendorReadSerializer,
    VendorStatusSerializer,
    VendorWriteSerializer,
)
from products.dms.sales.api.serializers import (
    BankAccountReadSerializer,
    CustomerRecordSerializer,
    CustomerSerializer,
    CustomerWriteSerializer,
    InvoiceReadSerializer,
    ItemReadSerializer,
    ItemStatusSerializer,
    ItemWriteSerializer,
    PaymentReceivedReadSerializer,
    SalesOrderReadSerializer,
)
from products.dms.sales.models import PaymentMode, TaxMode

from ..models import (
    Bill,
    BillItem,
    CreditNote,
    CreditNoteApplication,
    CreditNoteItem,
    Expense,
    PaymentMade,
    PaymentMadeAllocation,
    SalesReturn,
    SalesReturnItem,
)

__all__ = [
    "AccountsPurchaseOrderSerializer",
    "ApplyCreditInvoiceSerializer",
    "BankAccountReadSerializer",
    "BillReadSerializer",
    "BillWriteSerializer",
    "CancelPurchaseOrderSerializer",
    "CreditNoteApplicationReadSerializer",
    "CreditNoteItemWriteSerializer",
    "CreditNoteReadSerializer",
    "CreditNoteWriteSerializer",
    "CustomerRecordSerializer",
    "CustomerSerializer",
    "CustomerWriteSerializer",
    "ExpenseReadSerializer",
    "ExpenseWriteSerializer",
    "InvoiceReadSerializer",
    "ItemReadSerializer",
    "ItemStatusSerializer",
    "ItemWriteSerializer",
    "PaymentMadeReadSerializer",
    "PaymentMadeWriteSerializer",
    "PaymentReceivedReadSerializer",
    "PurchaseOrderWriteSerializer",
    "RefundCreditNoteSerializer",
    "SalesOrderReadSerializer",
    "SalesReturnItemWriteSerializer",
    "SalesReturnReadSerializer",
    "SalesReturnWriteSerializer",
    "VendorReadSerializer",
    "VendorStatusSerializer",
    "VendorWriteSerializer",
    "VoidBillSerializer",
    "VoidCreditNoteSerializer",
    "VoidReasonSerializer",
]


class SalesReturnItemReadSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True)
    invoice_item_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = SalesReturnItem
        fields = [
            "id",
            "product_id",
            "invoice_item_id",
            "description",
            "hsn_code",
            "unit",
            "quantity",
            "rate",
            "gst_rate",
        ]


class SalesReturnReadSerializer(serializers.ModelSerializer):
    customer_id = serializers.UUIDField(read_only=True)
    contact_id = serializers.UUIDField(read_only=True)
    sales_order_id = serializers.UUIDField(read_only=True)
    invoice_id = serializers.UUIDField(read_only=True)
    invoice_no = serializers.CharField(source="invoice.invoice_no", read_only=True, default="")
    order_no = serializers.CharField(source="sales_order.order_no", read_only=True, default="")
    credit_note_count = serializers.SerializerMethodField()
    credit_note = serializers.SerializerMethodField()
    items = SalesReturnItemReadSerializer(many=True, read_only=True)

    class Meta:
        model = SalesReturn
        fields = [
            "id",
            "return_no",
            "status",
            "return_date",
            "customer_id",
            "contact_id",
            "sales_order_id",
            "order_no",
            "invoice_id",
            "invoice_no",
            "customer_name",
            "reason",
            "notes",
            "received_at",
            "cancelled_at",
            "credit_note_count",
            "credit_note",
            "items",
            "created_at",
            "updated_at",
        ]

    def get_credit_note_count(self, obj: SalesReturn) -> int:
        return obj.credit_notes.count()

    def get_credit_note(self, obj: SalesReturn) -> dict | None:
        """Its credit note that still counts (raised when received), or null."""
        cn = next((c for c in obj.credit_notes.all() if c.status != "VOID"), None)
        if cn is None:
            return None
        return {
            "id": str(cn.pk),
            "credit_note_no": cn.credit_note_no,
            "status": cn.status,
            "total": str(cn.total),
            "balance_remaining": str(cn.balance_remaining),
        }


class SalesReturnItemWriteSerializer(serializers.Serializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    invoice_item_id = serializers.UUIDField(required=False, allow_null=True)
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    hsn_code = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    quantity = serializers.IntegerField(min_value=1)
    rate = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=0)
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=18)


class SalesReturnWriteSerializer(serializers.Serializer):
    return_date = serializers.DateField(required=False, allow_null=True)
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    sales_order_id = serializers.UUIDField(required=False, allow_null=True)
    invoice_id = serializers.UUIDField(required=False, allow_null=True)
    customer_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = SalesReturnItemWriteSerializer(many=True)


class CreditNoteItemReadSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = CreditNoteItem
        fields = [
            "id",
            "product_id",
            "description",
            "hsn_code",
            "unit",
            "quantity",
            "rate",
            "gst_rate",
            "taxable_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "total_amount",
        ]


class CreditNoteApplicationReadSerializer(serializers.ModelSerializer):
    invoice_id = serializers.UUIDField(read_only=True)
    invoice_no = serializers.CharField(source="invoice.invoice_no", read_only=True, default="")
    bank_account_id = serializers.UUIDField(read_only=True)
    bank_account_name = serializers.CharField(
        source="bank_account.bank_name", read_only=True, default=""
    )

    class Meta:
        model = CreditNoteApplication
        fields = [
            "id",
            "kind",
            "invoice_id",
            "invoice_no",
            "bank_account_id",
            "bank_account_name",
            "payment_mode",
            "reference_no",
            "applied_date",
            "amount",
            "notes",
            "created_at",
        ]


class CreditNoteReadSerializer(serializers.ModelSerializer):
    customer_id = serializers.UUIDField(read_only=True)
    contact_id = serializers.UUIDField(read_only=True)
    invoice_id = serializers.UUIDField(read_only=True)
    invoice_no = serializers.CharField(source="invoice.invoice_no", read_only=True, default="")
    sales_return_id = serializers.UUIDField(read_only=True)
    return_no = serializers.CharField(source="sales_return.return_no", read_only=True, default="")
    items = CreditNoteItemReadSerializer(many=True, read_only=True)
    applications = CreditNoteApplicationReadSerializer(many=True, read_only=True)

    class Meta:
        model = CreditNote
        fields = [
            "id",
            "credit_note_no",
            "status",
            "credit_date",
            "customer_id",
            "contact_id",
            "invoice_id",
            "invoice_no",
            "sales_return_id",
            "return_no",
            "reason",
            "seller_name",
            "seller_gstin",
            "seller_state",
            "seller_state_code",
            "buyer_name",
            "buyer_gstin",
            "place_of_supply",
            "place_of_supply_code",
            "tax_mode",
            "subtotal",
            "cgst",
            "sgst",
            "igst",
            "round_off",
            "total",
            "credits_used",
            "balance_remaining",
            "notes",
            "voided_at",
            "void_reason",
            "items",
            "applications",
            "created_at",
            "updated_at",
        ]


class CreditNoteItemWriteSerializer(serializers.Serializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    hsn_code = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    quantity = serializers.IntegerField(min_value=1)
    rate = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=0)
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=18)


class CreditNoteWriteSerializer(serializers.Serializer):
    credit_date = serializers.DateField(required=False, allow_null=True)
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    invoice_id = serializers.UUIDField(required=False, allow_null=True)
    sales_return_id = serializers.UUIDField(required=False, allow_null=True)
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    buyer_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    buyer_gstin = serializers.CharField(max_length=15, required=False, allow_blank=True, default="")
    place_of_supply = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    tax_mode = serializers.ChoiceField(choices=TaxMode.choices, required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = CreditNoteItemWriteSerializer(many=True)


class ApplyCreditInvoiceSerializer(serializers.Serializer):
    invoice_id = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    applied_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class RefundCreditNoteSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    bank_account_id = serializers.UUIDField(required=False, allow_null=True)
    payment_mode = serializers.ChoiceField(
        choices=PaymentMode.choices, required=False, allow_blank=True, default=""
    )
    reference_no = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    applied_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class VoidCreditNoteSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


# ---- Purchase Orders (shared PurchaseOrder table) + Bills ---------------------


class AccountsPurchaseOrderSerializer(PurchaseOrderReadSerializer):
    """
    A purchase order as Accounts shows it: DMS's fields plus its live BILL
    (`{id, bill_no, status}` or null), which decides "Create bill" on the panel.
    The list passes `live_bills` (order id -> bill) to save a query a row.
    """

    def to_representation(self, instance):
        from .. import services

        data = super().to_representation(instance)
        live = self.context.get("live_bills")
        bill = live.get(instance.pk) if live is not None else services.live_bill_for(instance.pk)
        data["bill"] = (
            {"id": str(bill.pk), "bill_no": bill.bill_no, "status": bill.status} if bill else None
        )
        return data


class BillItemReadSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = BillItem
        fields = [
            "id",
            "product_id",
            "item_name",
            "description",
            "hsn_code",
            "unit",
            "quantity",
            "rate",
            "discount_pct",
            "gst_rate",
            "taxable_amount",
            "gst_amount",
            "total_amount",
            "sort_order",
        ]


class BillReadSerializer(serializers.ModelSerializer):
    vendor_id = serializers.UUIDField(read_only=True, allow_null=True)
    purchase_order_id = serializers.UUIDField(read_only=True, allow_null=True)
    po_no = serializers.CharField(source="purchase_order.po_no", read_only=True, default="")
    territory_id = serializers.UUIDField(read_only=True)
    items = BillItemReadSerializer(many=True, read_only=True)
    payments = serializers.SerializerMethodField()

    class Meta:
        model = Bill
        fields = [
            "id",
            "bill_no",
            "vendor_bill_no",
            "status",
            "bill_date",
            "vendor_id",
            "purchase_order_id",
            "po_no",
            "vendor_name",
            "vendor_gstin",
            "vendor_pan",
            "contact_person",
            "phone",
            "email",
            "vendor_address",
            "source_of_supply",
            "buyer_name",
            "buyer_gstin",
            "buyer_pan",
            "buyer_address",
            "buyer_state",
            "buyer_phone",
            "buyer_email",
            "tax_mode",
            "subtotal",
            "cgst",
            "sgst",
            "igst",
            "round_off",
            "total",
            "amount_paid",
            "balance_due",
            "notes",
            "voided_at",
            "void_reason",
            "items",
            "payments",
            "territory_id",
            "created_at",
            "updated_at",
        ]

    def get_payments(self, bill: Bill) -> list[dict]:
        """The payments made against this bill, void ones included."""
        return [
            {
                "payment_id": str(a.payment_id),
                "payment_no": a.payment.payment_no,
                "payment_date": a.payment.payment_date.isoformat(),
                "amount": str(a.amount),
                "status": a.payment.status,
            }
            for a in bill.payment_allocations.all()
        ]


class BillWriteSerializer(serializers.Serializer):
    """New Bill: from an order (`purchase_order_id`) or standalone (`vendor_id` + `items`)."""

    purchase_order_id = serializers.UUIDField(required=False, allow_null=True)
    vendor_id = serializers.UUIDField(required=False, allow_null=True)
    vendor_bill_no = serializers.CharField(max_length=50)
    bill_date = serializers.DateField(required=False, allow_null=True)
    items = PurchaseOrderItemWriteSerializer(many=True, required=False, default=list)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class VoidBillSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


# ---- Payments Made ------------------------------------------------------------


class PaymentMadeAllocationReadSerializer(serializers.ModelSerializer):
    bill_id = serializers.UUIDField(read_only=True)
    bill_no = serializers.CharField(source="bill.bill_no", read_only=True)
    vendor_bill_no = serializers.CharField(source="bill.vendor_bill_no", read_only=True)
    bill_date = serializers.DateField(source="bill.bill_date", read_only=True)
    bill_total = serializers.DecimalField(
        source="bill.total", max_digits=14, decimal_places=2, read_only=True
    )

    class Meta:
        model = PaymentMadeAllocation
        fields = ["id", "bill_id", "bill_no", "vendor_bill_no", "bill_date", "bill_total", "amount"]


class ProofReadSerializer(serializers.Serializer):
    """A proof file on a payment or expense (the owner, 2026-12-15)."""

    id = serializers.UUIDField(read_only=True)
    file_name = serializers.CharField(read_only=True)
    file_size = serializers.IntegerField(read_only=True)
    mime_type = serializers.CharField(read_only=True)
    url = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)

    def get_url(self, obj) -> str:
        return obj.file.url if obj.file else ""


class PaymentMadeReadSerializer(serializers.ModelSerializer):
    vendor_id = serializers.UUIDField(read_only=True, allow_null=True)
    bank_account_id = serializers.UUIDField(read_only=True, allow_null=True)
    bank_account_label = serializers.SerializerMethodField()
    territory_id = serializers.UUIDField(read_only=True)
    allocations = PaymentMadeAllocationReadSerializer(many=True, read_only=True)
    attachments = ProofReadSerializer(many=True, read_only=True)

    class Meta:
        model = PaymentMade
        fields = [
            "id",
            "payment_no",
            "status",
            "payment_date",
            "vendor_id",
            "vendor_name",
            "amount",
            "bank_charges",
            "mode",
            "reference_no",
            "paid_through",
            "bank_account_id",
            "bank_account_label",
            "notes",
            "voided_at",
            "void_reason",
            "allocations",
            "attachments",
            "territory_id",
            "created_at",
            "updated_at",
        ]

    def get_bank_account_label(self, obj) -> str:
        bank = obj.bank_account
        return f"{bank.bank_name} — {bank.account_no}" if bank else ""


class PaymentMadeAllocationWriteSerializer(serializers.Serializer):
    bill_id = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)


class PaymentMadeWriteSerializer(serializers.Serializer):
    vendor_id = serializers.UUIDField(required=False, allow_null=True)
    payment_date = serializers.DateField(required=False, allow_null=True)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    mode = serializers.CharField(required=False, default="BANK_TRANSFER")
    reference_no = serializers.CharField(required=False, allow_blank=True, default="")
    paid_through = serializers.CharField(required=False, default="BANK")
    bank_account_id = serializers.UUIDField(required=False, allow_null=True)
    bank_charges = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, default=0
    )
    allocations = PaymentMadeAllocationWriteSerializer(many=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class VoidReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(allow_blank=False)


# ---- Expenses -----------------------------------------------------------------


class ExpenseReadSerializer(serializers.ModelSerializer):
    vendor_id = serializers.UUIDField(read_only=True, allow_null=True)
    bank_account_id = serializers.UUIDField(read_only=True, allow_null=True)
    bank_account_label = serializers.SerializerMethodField()
    territory_id = serializers.UUIDField(read_only=True)
    attachments = ProofReadSerializer(many=True, read_only=True)

    class Meta:
        model = Expense
        fields = [
            "id",
            "expense_no",
            "status",
            "expense_date",
            "category",
            "vendor_id",
            "paid_to",
            "vendor_gstin",
            "reference_no",
            "transaction_ref",
            "amount",
            "gst_rate",
            "tax_mode",
            "cgst",
            "sgst",
            "igst",
            "total",
            "mode",
            "paid_through",
            "bank_account_id",
            "bank_account_label",
            "notes",
            "voided_at",
            "void_reason",
            "attachments",
            "territory_id",
            "created_at",
            "updated_at",
        ]

    def get_bank_account_label(self, obj) -> str:
        bank = obj.bank_account
        return f"{bank.bank_name} — {bank.account_no}" if bank else ""


class ExpenseWriteSerializer(serializers.Serializer):
    category = serializers.CharField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=0)
    expense_date = serializers.DateField(required=False, allow_null=True)
    vendor_id = serializers.UUIDField(required=False, allow_null=True)
    paid_to = serializers.CharField(required=False, allow_blank=True, default="")
    reference_no = serializers.CharField(required=False, allow_blank=True, default="")
    transaction_ref = serializers.CharField(required=False, allow_blank=True, default="")
    mode = serializers.CharField(required=False, default="CASH")
    paid_through = serializers.CharField(required=False, default="CASH")
    bank_account_id = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
