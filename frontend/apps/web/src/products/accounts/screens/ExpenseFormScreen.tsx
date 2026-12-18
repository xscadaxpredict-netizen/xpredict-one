/**
 * Accounts -> Payables -> Expenses -> NEW EXPENSE (the owner, 2026-12-15):
 * money already spent. What it was for (the head), how much before GST and the
 * GST % on it, who was paid -- a vendor picked (their GSTIN and state decide
 * CGST + SGST or IGST) or a name typed -- and how and from where it was paid.
 * Saved numbered and final; a wrong one is voided.
 */

import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { Vendor } from "../../dms/purchase/api/types";
import { VendorPicker } from "../../dms/purchase/components/VendorPicker";
import { useVendors } from "../../dms/purchase/hooks/usePurchase";
import type { PaymentMode } from "../../dms/sales/api/types";
import { PAYMENT_MODE_LABEL, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/QuoteForm.module.css";
import type { ExpenseCategory, PaidThrough } from "../api/types";
import {
  EXPENSE_CATEGORY_LABEL,
  GST_RATES,
  PAID_THROUGH_LABEL,
  today,
} from "../components/payablesWords";
import { useAccountsBankAccounts, useRecordExpense } from "../hooks/useAccounts";
import { ProofPicker, checkProofs } from "../components/ProofFiles";

export function ExpenseFormScreen() {
  const { membership } = useShellContext();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const expensesPath = `/${membership.org_slug}/accounts/payables/expenses`;
  const rawBack = search.get("back");
  const back =
    rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : expensesPath;

  const { data: vendors = [] } = useVendors("ACTIVE");
  const { data: banks } = useAccountsBankAccounts();
  const record = useRecordExpense();

  const [expenseDate, setExpenseDate] = useState(today);
  const [category, setCategory] = useState<ExpenseCategory | "">("");
  const [amount, setAmount] = useState("");
  const [gstRate, setGstRate] = useState("0");
  const [vendorId, setVendorId] = useState<string | null>(null);
  const [paidTo, setPaidTo] = useState("");
  const [referenceNo, setReferenceNo] = useState("");
  const [transactionRef, setTransactionRef] = useState("");
  const [proofs, setProofs] = useState<File[]>([]);
  const [mode, setMode] = useState<PaymentMode>("CASH");
  const [paidThrough, setPaidThrough] = useState<PaidThrough>("CASH");
  const [bankAccountId, setBankAccountId] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!bankAccountId && banks && banks.length > 0) {
      const def = banks.find((b) => b.is_default && b.is_active) ?? banks.find((b) => b.is_active);
      if (def) setBankAccountId(def.id);
    }
  }, [banks, bankAccountId]);

  const amountNum = Number(amount || 0);
  const gst = Math.round(amountNum * Number(gstRate)) / 100;
  const total = amountNum + gst;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!category) {
      setError("Choose what the money was spent on.");
      return;
    }
    if (amountNum <= 0) {
      setError("Enter the amount spent.");
      return;
    }
    if (paidThrough === "BANK" && !bankAccountId) {
      setError("Select the bank account the money was paid from.");
      return;
    }
    const badProof = checkProofs(proofs);
    if (badProof) {
      setError(badProof);
      return;
    }
    record.mutate(
      {
        category,
        amount: amountNum.toFixed(2),
        gst_rate: gstRate,
        expense_date: expenseDate,
        vendor_id: vendorId,
        paid_to: vendorId ? "" : paidTo.trim(),
        reference_no: referenceNo.trim(),
        transaction_ref: mode === "CASH" ? "" : transactionRef.trim(),
        mode,
        paid_through: paidThrough,
        bank_account_id: paidThrough === "BANK" ? bankAccountId : null,
        notes: notes.trim(),
        attachments: proofs,
      },
      {
        onSuccess: (created) => void navigate(`${expensesPath}/${created.id}`),
        onError: (err) => setError(apiErrorMessage(err, "The expense was not recorded.")),
      },
    );
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button
            type="button"
            className={page.back}
            onClick={() => void navigate(back)}
            aria-label="Back"
          >
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>New Expense</h1>
            <p className={page.subtitle}>Money already spent, with no bill to pay later</p>
          </div>
        </div>
      </header>

      <form id="expense-form" onSubmit={submit} className={`${page.body} ${styles.form}`} noValidate>
        {error && (
          <div className={styles.errorSummary} role="alert">
            <p>{error}</p>
          </div>
        )}

        <section className={page.card} aria-labelledby="ex-details-title">
          <h2 id="ex-details-title" className={page.cardTitle}>
            Expense Details
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-date">
                Expense Date
              </label>
              <input
                id="ex-date"
                type="date"
                className={styles.input}
                value={expenseDate}
                onChange={(e) => setExpenseDate(e.target.value || today())}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-category">
                Expense Head
              </label>
              <select
                id="ex-category"
                className={styles.select}
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value as ExpenseCategory);
                  setError("");
                }}
              >
                <option value="">Select what it was for...</option>
                {(Object.keys(EXPENSE_CATEGORY_LABEL) as ExpenseCategory[]).map((c) => (
                  <option key={c} value={c}>
                    {EXPENSE_CATEGORY_LABEL[c]}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-amount">
                Amount before GST (₹)
              </label>
              <input
                id="ex-amount"
                type="number"
                step="0.01"
                min="0"
                className={styles.input}
                value={amount}
                onChange={(e) => {
                  setAmount(e.target.value);
                  setError("");
                }}
                placeholder="0.00"
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-gst">
                GST %
              </label>
              <select
                id="ex-gst"
                className={styles.select}
                value={gstRate}
                onChange={(e) => setGstRate(e.target.value)}
              >
                {GST_RATES.map((r) => (
                  <option key={r} value={r}>
                    {r === "0" ? "No GST" : `${r}%`}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className={styles.totals}>
            <div className={styles.totalRow}>
              <span>Amount</span>
              <span>{rupees(amountNum)}</span>
            </div>
            <div className={styles.totalRow}>
              <span>GST</span>
              <span>{rupees(gst)}</span>
            </div>
            <div className={`${styles.totalRow} ${styles.grandTotal}`}>
              <span>Total spent</span>
              <span>{rupees(total)}</span>
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="ex-paid-title">
          <h2 id="ex-paid-title" className={page.cardTitle}>
            Paid To &amp; Paid From
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-paid-to">
                Paid To (a vendor, or type a name)
              </label>
              <VendorPicker
                inputId="ex-paid-to"
                vendors={vendors}
                value={paidTo}
                selectedId={vendorId}
                onType={(name) => {
                  // A vendor's name typed exactly is that vendor, as on New Bill.
                  const match = vendors.find(
                    (v) => v.name.trim().toLowerCase() === name.trim().toLowerCase(),
                  );
                  setPaidTo(name);
                  setVendorId(match?.id ?? null);
                }}
                onPick={(picked: Vendor) => {
                  setVendorId(picked.id);
                  setPaidTo(picked.company_name || picked.name);
                }}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-reference">
                Receipt / Invoice #
              </label>
              <input
                id="ex-reference"
                type="text"
                className={styles.input}
                value={referenceNo}
                onChange={(e) => setReferenceNo(e.target.value)}
                placeholder="Optional"
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-mode">
                Payment Mode
              </label>
              <select
                id="ex-mode"
                className={styles.select}
                value={mode}
                onChange={(e) => setMode(e.target.value as PaymentMode)}
              >
                {(Object.keys(PAYMENT_MODE_LABEL) as PaymentMode[]).map((m) => (
                  <option key={m} value={m}>
                    {PAYMENT_MODE_LABEL[m]}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="ex-paid-through">
                Paid From
              </label>
              <select
                id="ex-paid-through"
                className={styles.select}
                value={paidThrough}
                onChange={(e) => setPaidThrough(e.target.value as PaidThrough)}
              >
                {(Object.keys(PAID_THROUGH_LABEL) as PaidThrough[]).map((k) => (
                  <option key={k} value={k}>
                    {PAID_THROUGH_LABEL[k]}
                  </option>
                ))}
              </select>
            </div>

            {paidThrough === "BANK" && (
              <div className={styles.field}>
                <label className={styles.label} htmlFor="ex-bank">
                  Bank Account
                </label>
                <select
                  id="ex-bank"
                  className={styles.select}
                  value={bankAccountId}
                  onChange={(e) => setBankAccountId(e.target.value)}
                >
                  <option value="">Select bank account...</option>
                  {(banks ?? [])
                    .filter((b) => b.is_active !== false)
                    .map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.bank_name} — {b.account_no}
                      </option>
                    ))}
                </select>
              </div>
            )}

            {/* The payment's own reference (2026-12-15): not asked for cash. */}
            {mode !== "CASH" && (
              <div className={styles.field}>
                <label className={styles.label} htmlFor="ex-utr">
                  UTR / Transaction Ref
                </label>
                <input
                  id="ex-utr"
                  type="text"
                  className={styles.input}
                  value={transactionRef}
                  onChange={(e) => setTransactionRef(e.target.value)}
                  placeholder="UTR / Cheque # / UPI ref"
                />
              </div>
            )}

            <ProofPicker
              id="ex-proofs"
              files={proofs}
              onChange={setProofs}
              fieldClassName={styles.field}
              labelClassName={styles.label}
              inputClassName={styles.input}
            />
          </div>
        </section>

        <section className={page.card} aria-labelledby="ex-notes-title">
          <h2 id="ex-notes-title" className={page.cardTitle}>
            Notes
          </h2>
          <textarea
            aria-label="Notes"
            className={styles.textarea}
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Optional internal notes..."
          />
        </section>
      </form>

      <footer className={page.footer}>
        <div className={styles.footerActions}>
          <button type="button" className={page.btnSecondary} onClick={() => void navigate(back)}>
            Cancel
          </button>
          <button
            type="submit"
            form="expense-form"
            className={page.btnPrimary}
            disabled={record.isPending}
          >
            {record.isPending ? "Recording..." : "Record Expense"}
          </button>
        </div>
      </footer>
    </div>
  );
}
