# ruff: noqa: F811 -- the fixtures are imported from test_bills
"""
ACCOUNTS -> PAYMENTS MADE and EXPENSES (the owner, 2026-12-15).

PAYMENTS MADE are Payments Received mirrored: one payment to ONE vendor, set
against one or more of their Open / Partially paid bills; the parts add up to
the amount paid. Each bill moves Open -> Partially paid -> Paid, and voiding
the payment puts them back. PM/<code>/<FY4>/<NNNN>.

EXPENSES are money spent with no bill to pay later: a head, an amount, GST on
it (CGST + SGST, or IGST from another state's vendor). EX/<code>/<FY4>/<NNNN>.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from conftest import TEST_TENANT_ALIAS
from products.accounts import services
from products.accounts.exceptions import (
    AlreadyVoidError,
    BillNotPayableError,
    BillNotVoidableError,
    InvalidPaymentMadeError,
)
from products.accounts.models import BillStatus, ExpenseStatus, PaymentMadeStatus
from products.dms.sales.models import BankAccount, TaxMode
from shared.base_models import people_scope, territory_scope
from shared.exceptions import InvalidInputError, NotFoundError

from .test_bills import (  # noqa: F401 -- fixtures
    ACTOR,
    FY4,
    a_vendor,
    everywhere,
    make_bill,
    nashik,
    org,
    person,
    pune,
    url,
)

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

LINE = {"item_name": "Pump", "quantity": 1, "rate": "1000.00", "gst_rate": "18"}  # 1180


def a_bill(place, vendor, no="V-1"):
    return make_bill(place, vendor_id=vendor.pk, vendor_bill_no=no, items=[LINE])


@pytest.fixture
def bank():
    return BankAccount.objects.create(bank_name="HDFC", account_no="0001", ifsc_code="HDFC0001")


def pay(vendor, allocations, *, amount=None, bank=None, **extra):
    total = amount if amount is not None else sum(Decimal(a["amount"]) for a in allocations)
    with territory_scope(None), people_scope(None):
        return services.record_payment_made(
            actor_user_id=ACTOR,
            vendor_id=vendor.pk,
            amount=total,
            allocations=allocations,
            paid_through="BANK" if bank else "CASH",
            bank_account_id=bank.pk if bank else None,
            mode="BANK_TRANSFER" if bank else "CASH",
            **extra,
        )


@pytest.mark.usefixtures("everywhere")
class TestPaymentsMade:
    def test_part_then_full_payment_moves_the_bill(self, pune, bank):
        vendor = a_vendor(pune)
        bill = a_bill(pune, vendor)
        assert bill.total == Decimal("1180.00")

        first = pay(vendor, [{"bill_id": bill.pk, "amount": "500.00"}], bank=bank)
        bill.refresh_from_db()
        assert first.payment_no == f"PM/PUN/{FY4}/0001"
        assert first.status == PaymentMadeStatus.RECORDED
        assert first.territory_id == pune.pk
        assert (bill.status, bill.amount_paid, bill.balance_due) == (
            BillStatus.PARTIALLY_PAID,
            Decimal("500.00"),
            Decimal("680.00"),
        )

        pay(vendor, [{"bill_id": bill.pk, "amount": "680.00"}])
        bill.refresh_from_db()
        assert (bill.status, bill.balance_due) == (BillStatus.PAID, Decimal("0.00"))
        assert services.open_bills(vendor_id=vendor.pk) == []

    def test_one_payment_settles_several_bills(self, pune):
        vendor = a_vendor(pune)
        b1, b2 = a_bill(pune, vendor, "A"), a_bill(pune, vendor, "B")
        payment = pay(
            vendor,
            [{"bill_id": b1.pk, "amount": "1180.00"}, {"bill_id": b2.pk, "amount": "100.00"}],
        )
        b1.refresh_from_db()
        b2.refresh_from_db()
        assert payment.amount == Decimal("1280.00")
        assert b1.status == BillStatus.PAID
        assert b2.status == BillStatus.PARTIALLY_PAID
        assert payment.allocations.count() == 2

    def test_parts_must_add_up_and_not_exceed_the_balance(self, pune):
        vendor = a_vendor(pune)
        bill = a_bill(pune, vendor)
        with pytest.raises(InvalidPaymentMadeError, match="must equal"):
            pay(vendor, [{"bill_id": bill.pk, "amount": "100.00"}], amount="200.00")
        with pytest.raises(InvalidPaymentMadeError, match="balance due"):
            pay(vendor, [{"bill_id": bill.pk, "amount": "2000.00"}])
        with pytest.raises(InvalidPaymentMadeError):
            pay(vendor, [], amount="10.00")

    def test_only_this_vendors_bills(self, pune):
        mine, theirs = a_vendor(pune), a_vendor(pune)
        bill = a_bill(pune, theirs)
        with pytest.raises(InvalidPaymentMadeError, match="another vendor"):
            pay(mine, [{"bill_id": bill.pk, "amount": "10.00"}])

    def test_a_void_or_paid_bill_takes_no_payment(self, pune):
        vendor = a_vendor(pune)
        bill = a_bill(pune, vendor)
        with territory_scope(None), people_scope(None):
            services.void_bill(bill_id=bill.pk, actor_user_id=ACTOR, reason="x")
        with pytest.raises(BillNotPayableError):
            pay(vendor, [{"bill_id": bill.pk, "amount": "10.00"}])

    def test_bank_needs_an_account(self, pune):
        vendor = a_vendor(pune)
        bill = a_bill(pune, vendor)
        with territory_scope(None), people_scope(None), pytest.raises(InvalidInputError):
            services.record_payment_made(
                actor_user_id=ACTOR,
                vendor_id=vendor.pk,
                amount="10.00",
                allocations=[{"bill_id": bill.pk, "amount": "10.00"}],
                paid_through="BANK",
            )

    def test_void_puts_the_bills_back_and_a_paid_bill_cannot_be_voided(self, pune):
        vendor = a_vendor(pune)
        bill = a_bill(pune, vendor)
        payment = pay(vendor, [{"bill_id": bill.pk, "amount": "1180.00"}])
        with territory_scope(None), people_scope(None), pytest.raises(BillNotVoidableError):
            services.void_bill(bill_id=bill.pk, actor_user_id=ACTOR, reason="x")

        with territory_scope(None), people_scope(None):
            with pytest.raises(InvalidInputError):
                services.void_payment_made(payment_id=payment.pk, actor_user_id=ACTOR)
            services.void_payment_made(payment_id=payment.pk, actor_user_id=ACTOR, reason="bounced")
            with pytest.raises(AlreadyVoidError):
                services.void_payment_made(payment_id=payment.pk, actor_user_id=ACTOR, reason="x")
        bill.refresh_from_db()
        payment.refresh_from_db()
        assert payment.status == PaymentMadeStatus.VOID
        assert payment.payment_no == f"PM/PUN/{FY4}/0001"  # keeps its number
        assert (bill.status, bill.amount_paid, bill.balance_due) == (
            BillStatus.OPEN,
            Decimal("0.00"),
            Decimal("1180.00"),
        )

    def test_open_bills_for_a_bill_means_its_vendors(self, pune):
        vendor = a_vendor(pune)
        b1, b2 = a_bill(pune, vendor, "A"), a_bill(pune, vendor, "B")
        a_bill(pune, a_vendor(pune), "C")
        assert {b.pk for b in services.open_bills(bill_id=b2.pk)} == {b1.pk, b2.pk}


def expense(place, **kwargs):
    data = {"category": "FUEL", "amount": "1000.00", **kwargs}
    with territory_scope(None), people_scope(None):
        return services.record_expense(territory_id=place.pk, actor_user_id=ACTOR, **data)


@pytest.mark.usefixtures("everywhere")
class TestExpenses:
    def test_records_and_numbers_it(self, pune):
        ex = expense(pune, paid_to="Indian Oil", reference_no="R-9")
        assert ex.expense_no == f"EX/PUN/{FY4}/0001"
        assert ex.status == ExpenseStatus.RECORDED
        assert (ex.amount, ex.total, ex.cgst, ex.igst) == (
            Decimal("1000.00"),
            Decimal("1000.00"),
            Decimal("0.00"),
            Decimal("0.00"),
        )
        assert ex.paid_to == "Indian Oil"

    def test_gst_splits_by_the_vendors_state(self, pune):
        local = expense(pune, gst_rate="18", vendor_id=a_vendor(pune).pk)
        assert (local.tax_mode, local.cgst, local.sgst, local.total) == (
            TaxMode.INTRA,
            Decimal("90.00"),
            Decimal("90.00"),
            Decimal("1180.00"),
        )
        far = expense(pune, gst_rate="18", vendor_id=a_vendor(pune, state="Karnataka").pk)
        assert (far.tax_mode, far.igst, far.total) == (
            TaxMode.INTER,
            Decimal("180.00"),
            Decimal("1180.00"),
        )
        assert far.paid_to.startswith("V ")  # the vendor's name

    def test_refuses_nonsense(self, pune, bank):
        with pytest.raises(InvalidInputError):
            expense(pune, category="NOPE")
        with pytest.raises(InvalidInputError):
            expense(pune, amount="0")
        with pytest.raises(InvalidInputError):
            expense(pune, paid_through="BANK")
        ok = expense(pune, paid_through="BANK", bank_account_id=bank.pk, mode="UPI")
        assert ok.bank_account_id == bank.pk

    def test_void_needs_a_reason_and_happens_once(self, pune):
        ex = expense(pune)
        with territory_scope(None), people_scope(None):
            with pytest.raises(InvalidInputError):
                services.void_expense(expense_id=ex.pk, actor_user_id=ACTOR)
            services.void_expense(expense_id=ex.pk, actor_user_id=ACTOR, reason="duplicate")
            with pytest.raises(AlreadyVoidError):
                services.void_expense(expense_id=ex.pk, actor_user_id=ACTOR, reason="x")
            with pytest.raises(NotFoundError):
                services.void_expense(expense_id=uuid.uuid4(), actor_user_id=ACTOR, reason="x")


class TestApi:
    def test_the_whole_buying_flow(self, org, pune):
        """Vendor -> bill -> part payment -> rest -> Paid; then void puts it back."""
        client = person(org, pune)
        vendor = a_vendor(pune)
        bill = client.post(
            url(org, "bills/"),
            {"vendor_id": str(vendor.pk), "vendor_bill_no": "INV-1", "items": [LINE]},
            format="json",
        ).json()
        assert bill["status"] == "OPEN"

        offered = client.get(url(org, f"payments-made/open-bills/?bill={bill['id']}"))
        assert [b["id"] for b in offered.json()] == [bill["id"]]

        made = client.post(
            url(org, "payments-made/"),
            {
                "vendor_id": str(vendor.pk),
                "amount": "1180.00",
                "mode": "CASH",
                "paid_through": "CASH",
                "allocations": [{"bill_id": bill["id"], "amount": "1180.00"}],
            },
            format="json",
        )
        assert made.status_code == 201, made.json()
        payment = made.json()
        assert payment["payment_no"] == f"PM/PUN/{FY4}/0001"
        assert payment["allocations"][0]["bill_no"] == bill["bill_no"]

        paid = client.get(url(org, f"bills/{bill['id']}/")).json()
        assert paid["status"] == "PAID"
        assert paid["payments"][0]["payment_no"] == payment["payment_no"]
        assert client.get(url(org, f"payments-made/open-bills/?vendor={vendor.pk}")).json() == []

        no_reason = client.post(url(org, f"payments-made/{payment['id']}/void/"), {}, format="json")
        assert no_reason.status_code == 422
        voided = client.post(
            url(org, f"payments-made/{payment['id']}/void/"), {"reason": "bounced"}, format="json"
        )
        assert voided.json()["status"] == "VOID"
        assert client.get(url(org, f"bills/{bill['id']}/")).json()["status"] == "OPEN"

    def test_expense_is_filed_where_the_person_works(self, org, pune):
        client = person(org, pune)
        made = client.post(
            url(org, "expenses/"),
            {"category": "TRAVEL", "amount": "250.00", "paid_to": "Ola"},
            format="json",
        )
        assert made.status_code == 201, made.json()
        body = made.json()
        assert body["expense_no"] == f"EX/PUN/{FY4}/0001"
        assert body["territory_id"] == str(pune.pk)
        assert [e["id"] for e in client.get(url(org, "expenses/")).json()] == [body["id"]]
        void = client.post(
            url(org, f"expenses/{body['id']}/void/"), {"reason": "typo"}, format="json"
        )
        assert void.json()["status"] == "VOID"

    def test_another_dealers_payments_and_expenses_are_404(self, org, pune, nashik):
        client = person(org, pune)
        vendor = a_vendor(nashik)
        with territory_scope(None), people_scope(None):
            bill = services.create_bill(
                territory_id=nashik.pk,
                actor_user_id=ACTOR,
                vendor_id=vendor.pk,
                vendor_bill_no="N1",
                items=[LINE],
            )
        payment = pay(vendor, [{"bill_id": bill.pk, "amount": "100.00"}])
        theirs = expense(nashik)

        assert client.get(url(org, f"payments-made/{payment.pk}/")).status_code == 404
        assert (
            client.post(
                url(org, f"payments-made/{payment.pk}/void/"), {"reason": "x"}, format="json"
            ).status_code
            == 404
        )
        assert client.get(url(org, f"expenses/{theirs.pk}/")).status_code == 404
        assert client.get(url(org, "payments-made/")).json() == []
        assert client.get(url(org, "expenses/")).json() == []
        # Paying somebody else's bill from here: it does not exist for you.
        sneaky = client.post(
            url(org, "payments-made/"),
            {
                "amount": "10.00",
                "paid_through": "CASH",
                "mode": "CASH",
                "allocations": [{"bill_id": str(bill.pk), "amount": "10.00"}],
            },
            format="json",
        )
        assert sneaky.status_code == 404


# ---- Proof of payment (the owner, 2026-12-15) ---------------------------------


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


def a_file(name="utr.pdf", content=b"%PDF-1.4 proof", kind="application/pdf"):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, content, content_type=kind)


@pytest.mark.usefixtures("everywhere", "media")
class TestProof:
    def test_an_expense_keeps_its_utr_and_files(self, pune):
        made = expense(
            pune,
            mode="UPI",
            transaction_ref="UPI-778899",
            proof_files=[a_file(), a_file("bill.jpg", b"jpg", "image/jpeg")],
        )
        assert made.transaction_ref == "UPI-778899"
        assert sorted(a.file_name for a in made.attachments.all()) == ["bill.jpg", "utr.pdf"]

    def test_only_pdfs_and_images_up_to_ten_mb(self, pune):
        with pytest.raises(InvalidInputError, match="PDF or an image"):
            expense(pune, proof_files=[a_file("run.exe", b"MZ", "application/x-msdownload")])
        big = a_file("big.pdf")
        big.size = services.PROOF_MAX_BYTES + 1
        with pytest.raises(InvalidInputError, match="larger than 10 MB"):
            expense(pune, proof_files=[big])

    def test_a_payment_keeps_files_and_takes_more_later_but_not_once_void(self, pune):
        vendor = a_vendor(pune)
        bill = a_bill(pune, vendor)
        payment = pay(vendor, [{"bill_id": bill.pk, "amount": "500.00"}], proof_files=[a_file()])
        assert payment.attachments.count() == 1
        with territory_scope(None), people_scope(None):
            services.add_payment_made_proof(
                payment_id=payment.pk, files=[a_file("cheque.png", b"png", "image/png")],
                actor_user_id=ACTOR,
            )
            assert payment.attachments.count() == 2
            services.void_payment_made(payment_id=payment.pk, actor_user_id=ACTOR, reason="x")
            with pytest.raises(AlreadyVoidError):
                services.add_payment_made_proof(
                    payment_id=payment.pk, files=[a_file()], actor_user_id=ACTOR
                )

    def test_sent_as_a_form_with_files_over_the_api(self, org, pune):
        client = person(org, pune)
        made = client.post(
            url(org, "expenses/"),
            {"category": "FUEL", "amount": "100.00", "mode": "UPI", "transaction_ref": "UTR1",
             "attachments": [a_file()]},
            format="multipart",
        )
        assert made.status_code == 201, made.json()
        body = made.json()
        assert body["transaction_ref"] == "UTR1"
        assert [a["file_name"] for a in body["attachments"]] == ["utr.pdf"]
        later = client.post(
            url(org, f"expenses/{body['id']}/proofs/"),
            {"attachments": [a_file("bill.png", b"png", "image/png")]},
            format="multipart",
        )
        assert later.status_code == 200, later.json()
        assert len(later.json()["attachments"]) == 2

    def test_a_payment_sent_as_a_form_with_files(self, org, pune):
        import json

        client = person(org, pune)
        vendor = a_vendor(pune)
        bill = a_bill(pune, vendor)
        made = client.post(
            url(org, "payments-made/"),
            {
                "vendor_id": str(vendor.pk),
                "amount": "1180.00",
                "mode": "CASH",
                "paid_through": "CASH",
                "reference_no": "UTR-9",
                "allocations": json.dumps([{"bill_id": str(bill.pk), "amount": "1180.00"}]),
                "attachments": [a_file()],
            },
            format="multipart",
        )
        assert made.status_code == 201, made.json()
        body = made.json()
        assert body["reference_no"] == "UTR-9"
        assert [a["file_name"] for a in body["attachments"]] == ["utr.pdf"]
        bill.refresh_from_db()
        assert bill.status == BillStatus.PAID
