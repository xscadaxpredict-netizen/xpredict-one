/**
 * Accounts -> Payables -> Payments Made -> RECORD PAYMENT (the owner,
 * 2026-12-15): Payments Received's form, mirrored. Pick the VENDOR; their Open
 * and Partially paid bills list below; set how much goes to each (Pay in full,
 * or Auto-fill from the amount). The parts must add up to the amount paid --
 * no advances yet. From a bill's "Record payment" (`?bill=<id>`) the vendor is
 * that bill's and its balance is filled in.
 */

import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { Vendor } from "../../dms/purchase/api/types";
import { VendorPicker } from "../../dms/purchase/components/VendorPicker";
import { useVendors } from "../../dms/purchase/hooks/usePurchase";
import type { PaymentMode } from "../../dms/sales/api/types";
import { PAYMENT_MODE_LABEL, longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/QuoteForm.module.css";
import type { Bill, PaidThrough } from "../api/types";
import { PAID_THROUGH_LABEL, today } from "../components/payablesWords";
import { useOpenBills, usePayingBanks, useRecordPaymentMade } from "../hooks/useAccounts";
import { ProofPicker, checkProofs } from "../components/ProofFiles";

export function PaymentMadeFormScreen() {
  const { membership } = useShellContext();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const paymentsPath = `/${membership.org_slug}/accounts/payables/payments`;
  const rawBack = search.get("back");
  const back =
    rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : paymentsPath;
  const prefillBillId = search.get("bill") ?? "";

  const { data: vendors = [] } = useVendors("ACTIVE");
  const record = useRecordPaymentMade();

  const [vendorId, setVendorId] = useState<string | null>(null);
  const [vendorSearch, setVendorSearch] = useState("");
  const [paymentDate, setPaymentDate] = useState(today);
  const [amount, setAmount] = useState("");
  const [mode, setMode] = useState<PaymentMode>("BANK_TRANSFER");
  const [referenceNo, setReferenceNo] = useState("");
  const [proofs, setProofs] = useState<File[]>([]);
  const [paidThrough, setPaidThrough] = useState<PaidThrough>("BANK");
  const [bankAccountId, setBankAccountId] = useState("");
  const [bankCharges, setBankCharges] = useState("0");
  const [notes, setNotes] = useState("");
  const [allocMap, setAllocMap] = useState<Record<string, string>>({});
  const [error, setError] = useState("");

  // From a bill: its vendor's open bills; otherwise the picked vendor's.
  const { data: openBills, isFetching: loadingBills } = useOpenBills(
    prefillBillId ? "" : (vendorId ?? ""),
    prefillBillId,
  );
  const billsList: Bill[] = openBills ?? [];
  const { data: banks } = usePayingBanks(billsList[0]?.territory_id);
  const prefillBill = prefillBillId ? billsList.find((b) => b.id === prefillBillId) : undefined;

  useEffect(() => {
    if (!prefillBill) return;
    setVendorId(prefillBill.vendor_id);
    setVendorSearch(prefillBill.vendor_name);
    const balance = Number(prefillBill.balance_due).toFixed(2);
    setAmount(balance);
    setAllocMap({ [prefillBill.id]: balance });
  }, [prefillBill]);

  // Default to the default active bank account once banks load.
  useEffect(() => {
    if (!banks || banks.some((b) => b.id === bankAccountId)) return;
    const def = banks.find((b) => b.is_default && b.is_active) ?? banks.find((b) => b.is_active);
    setBankAccountId(def?.id ?? "");
  }, [banks, bankAccountId]);

  const totalAllocated = useMemo(
    () => billsList.reduce((sum, b) => sum + (Number(allocMap[b.id] ?? 0) || 0), 0),
    [billsList, allocMap],
  );
  const paidNum = Number(amount || 0);
  const unallocated = paidNum - totalAllocated;

  const autoAllocate = () => {
    let remaining = paidNum;
    const next: Record<string, string> = {};
    for (const bill of billsList) {
      if (remaining <= 0) break;
      const take = Math.min(remaining, Number(bill.balance_due));
      if (take > 0) {
        next[bill.id] = take.toFixed(2);
        remaining -= take;
      }
    }
    setAllocMap(next);
    setError("");
  };

  const payFull = (bill: Bill) => {
    const balance = Number(bill.balance_due).toFixed(2);
    setAllocMap((prev) => ({ ...prev, [bill.id]: balance }));
    if (!amount || Number(amount) === 0) setAmount(balance);
    setError("");
  };

  const pickVendor = (picked: Vendor | null) => {
    setVendorId(picked?.id ?? null);
    setVendorSearch(picked ? picked.company_name || picked.name : "");
    setAllocMap({});
    setError("");
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!vendorId && !prefillBill) {
      setError("Choose the vendor you paid.");
      return;
    }
    if (paidNum <= 0) {
      setError("Enter the amount paid.");
      return;
    }
    if (paidThrough === "BANK" && !bankAccountId) {
      setError("Select the bank account the money was paid from.");
      return;
    }
    const allocations = billsList
      .map((b) => ({
        bill_id: b.id,
        amount: Number(allocMap[b.id] ?? 0),
        balance: Number(b.balance_due),
        bill_no: b.bill_no,
      }))
      .filter((a) => a.amount > 0);
    if (allocations.length === 0) {
      setError("Set the payment against at least one open bill.");
      return;
    }
    const over = allocations.find((a) => a.amount > a.balance + 0.001);
    if (over) {
      setError(`The amount for ${over.bill_no} is more than its balance due.`);
      return;
    }
    if (Math.abs(unallocated) > 0.005) {
      setError(
        `Amount Paid (${rupees(paidNum)}) must equal the amounts set against bills (${rupees(totalAllocated)}). Advances are not supported yet.`,
      );
      return;
    }
    const badProof = checkProofs(proofs);
    if (badProof) {
      setError(badProof);
      return;
    }

    record.mutate(
      {
        vendor_id: vendorId,
        payment_date: paymentDate,
        amount: paidNum.toFixed(2),
        mode,
        reference_no: referenceNo.trim(),
        paid_through: paidThrough,
        bank_account_id: paidThrough === "BANK" ? bankAccountId : null,
        bank_charges: Number(bankCharges || 0).toFixed(2),
        allocations: allocations.map(({ bill_id, amount: part }) => ({
          bill_id,
          amount: part.toFixed(2),
        })),
        notes: notes.trim(),
        attachments: proofs,
      },
      {
        onSuccess: (created) => void navigate(`${paymentsPath}/${created.id}`),
        onError: (err) => setError(apiErrorMessage(err, "The payment was not recorded.")),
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
            <h1 className={page.title}>Record Payment</h1>
            <p className={page.subtitle}>
              {prefillBill
                ? `Against ${prefillBill.bill_no} · ${prefillBill.vendor_name}`
                : "Pick a vendor to see their open bills"}
            </p>
          </div>
        </div>
      </header>

      <form
        id="payment-made-form"
        onSubmit={submit}
        className={`${page.body} ${styles.form}`}
        noValidate
      >
        {error && (
          <div className={styles.errorSummary} role="alert">
            <p>{error}</p>
          </div>
        )}

        <section className={page.card} aria-labelledby="pm-vendor-title">
          <h2 id="pm-vendor-title" className={page.cardTitle}>
            Vendor &amp; Date
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="pm-vendor">
                Vendor
              </label>
              {prefillBillId ? (
                <input
                  id="pm-vendor"
                  className={styles.input}
                  value={vendorSearch}
                  readOnly
                />
              ) : (
                <VendorPicker
                  inputId="pm-vendor"
                  vendors={vendors}
                  value={vendorSearch}
                  selectedId={vendorId}
                  onType={(name) => {
                    // A name typed exactly is that vendor, as on New Bill.
                    const match = vendors.find(
                      (v) => v.name.trim().toLowerCase() === name.trim().toLowerCase(),
                    );
                    if (match) {
                      pickVendor(match);
                      return;
                    }
                    if (vendorId) pickVendor(null);
                    setVendorSearch(name);
                  }}
                  onPick={pickVendor}
                />
              )}
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="pm-date">
                Payment Date
              </label>
              <input
                id="pm-date"
                type="date"
                className={styles.input}
                value={paymentDate}
                onChange={(e) => setPaymentDate(e.target.value || today())}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="pm-amount">
                Amount Paid (₹)
              </label>
              <input
                id="pm-amount"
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
          </div>
        </section>

        <section className={page.card} aria-labelledby="pm-mode-title">
          <h2 id="pm-mode-title" className={page.cardTitle}>
            Payment Mode &amp; Paid From
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="pm-mode">
                Payment Mode
              </label>
              <select
                id="pm-mode"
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
              <label className={styles.label} htmlFor="pm-reference">
                Reference # (UTR / Cheque No.)
              </label>
              <input
                id="pm-reference"
                type="text"
                className={styles.input}
                value={referenceNo}
                onChange={(e) => setReferenceNo(e.target.value)}
                placeholder="UTR / Cheque # / UPI ref"
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="pm-paid-through">
                Paid From
              </label>
              <select
                id="pm-paid-through"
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
                <label className={styles.label} htmlFor="pm-bank">
                  Bank Account
                </label>
                <select
                  id="pm-bank"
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

            <div className={styles.field}>
              <label className={styles.label} htmlFor="pm-charges">
                Bank Charges (₹, optional)
              </label>
              <input
                id="pm-charges"
                type="number"
                step="0.01"
                min="0"
                className={styles.input}
                value={bankCharges}
                onChange={(e) => setBankCharges(e.target.value)}
              />
            </div>

            <ProofPicker
              id="pm-proofs"
              files={proofs}
              onChange={setProofs}
              fieldClassName={styles.field}
              labelClassName={styles.label}
              inputClassName={styles.input}
            />
          </div>
        </section>

        <section className={page.card} aria-labelledby="pm-bills-title">
          <div className={page.cardHeader}>
            <h2 id="pm-bills-title" className={page.cardTitle}>
              Open Bills
            </h2>
            {billsList.length > 0 && (
              <button type="button" className={page.btnSecondary} onClick={autoAllocate}>
                Auto-fill from Amount Paid
              </button>
            )}
          </div>

          {!vendorId && !prefillBillId && (
            <p className={page.subtitle}>Pick a vendor above to load their unpaid bills.</p>
          )}
          {(vendorId || prefillBillId) && loadingBills && (
            <p className={page.subtitle}>Loading open bills...</p>
          )}
          {(vendorId || prefillBillId) && !loadingBills && billsList.length === 0 && (
            <p className={page.subtitle}>This vendor has no open bills.</p>
          )}

          {billsList.length > 0 && (
            <>
              <div className={styles.tableWrapper}>
                <table className={styles.itemsTable}>
                  <thead>
                    <tr>
                      <th>Bill #</th>
                      <th>Vendor #</th>
                      <th>Date</th>
                      <th style={{ textAlign: "right" }}>Total</th>
                      <th style={{ textAlign: "right" }}>Balance Due</th>
                      <th style={{ textAlign: "right", width: "160px" }}>Payment (₹)</th>
                      <th style={{ width: "120px" }}></th>
                    </tr>
                  </thead>
                  <tbody>
                    {billsList.map((bill) => (
                      <tr key={bill.id}>
                        <td>{bill.bill_no}</td>
                        <td>{bill.vendor_bill_no}</td>
                        <td>{longDate(bill.bill_date)}</td>
                        <td style={{ textAlign: "right" }}>{rupees(bill.total)}</td>
                        <td style={{ textAlign: "right", fontWeight: 600 }}>
                          {rupees(bill.balance_due)}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            max={bill.balance_due}
                            aria-label={`Payment for ${bill.bill_no}`}
                            className={styles.input}
                            style={{ textAlign: "right" }}
                            value={allocMap[bill.id] ?? ""}
                            onChange={(e) => {
                              setAllocMap((prev) => ({ ...prev, [bill.id]: e.target.value }));
                              setError("");
                            }}
                          />
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <button
                            type="button"
                            className={page.btnSecondary}
                            onClick={() => payFull(bill)}
                          >
                            Pay in full
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className={styles.totals}>
                <div className={styles.totalRow}>
                  <span>Amount Paid</span>
                  <span>{rupees(paidNum)}</span>
                </div>
                <div className={styles.totalRow}>
                  <span>Set against bills</span>
                  <span>{rupees(totalAllocated)}</span>
                </div>
                <div className={`${styles.totalRow} ${styles.grandTotal}`}>
                  <span>Unallocated</span>
                  <span
                    style={{
                      color: Math.abs(unallocated) > 0.005 ? "var(--color-danger)" : undefined,
                    }}
                  >
                    {rupees(unallocated)}
                  </span>
                </div>
              </div>
            </>
          )}
        </section>

        <section className={page.card} aria-labelledby="pm-notes-title">
          <h2 id="pm-notes-title" className={page.cardTitle}>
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
            form="payment-made-form"
            className={page.btnPrimary}
            disabled={record.isPending}
          >
            {record.isPending ? "Recording..." : "Record Payment"}
          </button>
        </div>
      </footer>
    </div>
  );
}
