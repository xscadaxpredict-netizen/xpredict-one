import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { safeBack } from "../../dms/sales/quoteFormPath";
import type { DepositKind, Invoice, PaymentMode } from "../../dms/sales/api/types";
import { useBanks, useCustomers } from "../../dms/sales/hooks/useEnquiries";
import { useContactPicker } from "../../dms/sales/hooks/useContacts";
import { useInvoice } from "../hooks/useInvoices";
import { useOpenInvoices, useRecordPayment } from "../hooks/usePayments";
import { CustomerPicker } from "../../dms/sales/components/CustomerPicker";
import { SearchPicker } from "../../../shared/components/SearchPicker";
import {
  DEPOSIT_KIND_LABEL,
  PAYMENT_MODE_LABEL,
  longDate,
  rupees,
} from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/QuoteForm.module.css";

function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export function PaymentFormScreen({
  paymentsPath: customPaymentsPath,
}: {
  paymentsPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const paymentsPath = customPaymentsPath ?? `/${membership.org_slug}/accounts/sales/payments`;
  const rawBack = search.get("back");
  const back = customPaymentsPath
    ? rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : paymentsPath
    : rawBack
      ? safeBack(rawBack, membership.org_slug)
      : paymentsPath;
  const prefillInvoiceId = search.get("invoice") ?? undefined;

  const { data: prefillInvoice } = useInvoice(prefillInvoiceId);
  const [companyId, setCompanyId] = useState<string | null>(null);
  const [contactId, setContactId] = useState<string | null>(null);
  const [companySearch, setCompanySearch] = useState("");
  const [contactSearch, setContactSearch] = useState("");

  const [paymentDate, setPaymentDate] = useState(today);
  const [amount, setAmount] = useState("");
  const [mode, setMode] = useState<PaymentMode>("BANK_TRANSFER");
  const [referenceNo, setReferenceNo] = useState("");
  const [depositKind, setDepositKind] = useState<DepositKind>("BANK");
  const [bankAccountId, setBankAccountId] = useState<string>("");
  const [bankCharges, setBankCharges] = useState("0");
  const [notes, setNotes] = useState("");
  const [attachments, setAttachments] = useState<File[]>([]);
  const [allocMap, setAllocMap] = useState<Record<string, string>>({});
  const [error, setError] = useState("");

  const { data: customers = [] } = useCustomers();
  const { data: contacts = [] } = useContactPicker();
  const record = useRecordPayment();

  const selectedCustomer = customers.find((c) => c.id === companyId) ?? null;
  const contactChoices = selectedCustomer
    ? contacts.filter((c) => c.customer?.id === selectedCustomer.id)
    : contacts;

  const canQueryOpen = Boolean(prefillInvoiceId || companyId || contactId);
  const { data: openInvoices, isFetching: loadingInvoices } = useOpenInvoices(
    prefillInvoiceId
      ? { invoiceId: prefillInvoiceId }
      : {
          companyId: companyId ?? undefined,
          contactId: contactId ?? undefined,
        },
    canQueryOpen,
  );

  // R4: the money lands in an account of the invoice's territory.
  const { data: banks } = useBanks(prefillInvoice?.territory_id ?? openInvoices?.[0]?.territory_id);

  // Pre-fill when opened from an invoice's "Record Payment" action.
  useEffect(() => {
    if (!prefillInvoice) return;
    if (prefillInvoice.company_id) {
      setCompanyId(prefillInvoice.company_id);
      const match = customers.find((c) => c.id === prefillInvoice.company_id);
      if (match) setCompanySearch(match.name);
      else if (prefillInvoice.buyer_name) setCompanySearch(prefillInvoice.buyer_name);
    }
    if (prefillInvoice.contact_id) {
      setContactId(prefillInvoice.contact_id);
      const cMatch = contacts.find((c) => c.id === prefillInvoice.contact_id);
      if (cMatch) setContactSearch(cMatch.name);
    }
    const bal = Number(prefillInvoice.balance_due || prefillInvoice.total);
    if (bal > 0) {
      setAmount(bal.toFixed(2));
      setAllocMap({ [prefillInvoice.id]: bal.toFixed(2) });
    }
  }, [prefillInvoice, customers, contacts]);

  // Default active bank account once banks load.
  useEffect(() => {
    if (banks && !banks.some((b) => b.id === bankAccountId)) {
      const def = banks.find((b) => b.is_default && b.is_active) ?? banks.find((b) => b.is_active);
      setBankAccountId(def?.id ?? "");
    }
  }, [banks, bankAccountId]);

  const invoicesList: Invoice[] = openInvoices ?? [];

  const totalAllocated = useMemo(() => {
    return invoicesList.reduce((sum, inv) => sum + (Number(allocMap[inv.id] ?? 0) || 0), 0);
  }, [invoicesList, allocMap]);

  const receivedNum = Number(amount || 0);
  const excess = receivedNum - totalAllocated;

  const autoAllocate = () => {
    let remaining = Number(amount || 0);
    const next: Record<string, string> = {};
    for (const inv of invoicesList) {
      if (remaining <= 0) break;
      const bal = Number(inv.balance_due);
      const take = Math.min(remaining, bal);
      if (take > 0) {
        next[inv.id] = take.toFixed(2);
        remaining -= take;
      }
    }
    setAllocMap(next);
    setError("");
  };

  const payFull = (inv: Invoice) => {
    const bal = Number(inv.balance_due).toFixed(2);
    setAllocMap((prev) => ({ ...prev, [inv.id]: bal }));
    if (!amount || Number(amount) === 0) {
      setAmount(bal);
    }
    setError("");
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");

    if (receivedNum <= 0) {
      setError("Enter a positive Amount Received.");
      return;
    }
    if (depositKind === "BANK" && !bankAccountId) {
      setError("Select the bank account where money landed.");
      return;
    }

    const allocations = invoicesList
      .map((inv) => ({
        invoice_id: inv.id,
        amount: Number(allocMap[inv.id] ?? 0),
        balance: Number(inv.balance_due),
        invoice_no: inv.invoice_no,
      }))
      .filter((a) => a.amount > 0);

    if (allocations.length === 0) {
      setError("Allocate the payment to at least one open invoice.");
      return;
    }
    const over = allocations.find((a) => a.amount > a.balance + 0.001);
    if (over) {
      setError(`Applied amount cannot exceed balance due for ${over.invoice_no}.`);
      return;
    }
    if (Math.abs(excess) > 0.005) {
      setError(
        `Amount Received (${rupees(receivedNum)}) must equal Allocated Total (${rupees(totalAllocated)}). Advances/overpayments are not supported in v1.`,
      );
      return;
    }

    record.mutate(
      {
        amount: receivedNum.toFixed(2),
        payment_date: paymentDate,
        mode,
        reference_no: referenceNo.trim(),
        deposit_kind: depositKind,
        bank_account_id: depositKind === "BANK" ? bankAccountId : null,
        bank_charges: Number(bankCharges || 0).toFixed(2),
        company_id: companyId,
        contact_id: contactId,
        allocations: allocations.map(({ invoice_id, amount: amt }) => ({
          invoice_id,
          amount: amt.toFixed(2),
        })),
        notes: notes.trim(),
        attachments,
      },
      {
        onSuccess: (created) => void navigate(`${paymentsPath}/${created.id}`),
        onError: (err) => setError(apiErrorMessage(err, "Could not record payment.")),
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
              {prefillInvoice
                ? `Against ${prefillInvoice.invoice_no} · ${prefillInvoice.buyer_name}`
                : "Select a customer to view their open invoices"}
            </p>
          </div>
        </div>
      </header>

      <form id="payment-form" onSubmit={submit} className={`${page.body} ${styles.form}`} noValidate>
        {error && (
          <div className={styles.errorSummary} role="alert">
            <p>{error}</p>
          </div>
        )}

        <section className={page.card} aria-labelledby="payment-customer-title">
          <h2 id="payment-customer-title" className={page.cardTitle}>
            Customer &amp; Date
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-company">
                Company
              </label>
              <CustomerPicker
                inputId="payment-company"
                customers={customers}
                value={companySearch}
                selectedId={companyId}
                disabled={Boolean(prefillInvoiceId)}
                onType={(name) => {
                  setCompanySearch(name);
                  if (!name.trim()) {
                    setCompanyId(null);
                    setAllocMap({});
                  }
                }}
                onPick={(picked) => {
                  setCompanyId(picked?.id ?? null);
                  setCompanySearch(picked?.name ?? "");
                  setContactId(null);
                  setContactSearch("");
                  setAllocMap({});
                  setError("");
                }}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-contact">
                Contact
              </label>
              <SearchPicker
                items={contactChoices}
                value={contactSearch}
                selectedId={contactId}
                disabled={Boolean(prefillInvoiceId)}
                onType={(name) => {
                  setContactSearch(name);
                  if (!name.trim()) {
                    setContactId(null);
                    setAllocMap({});
                  }
                }}
                onPick={(picked) => {
                  setContactId(picked?.id ?? null);
                  setContactSearch(picked?.name ?? "");
                  setAllocMap({});
                  setError("");
                }}
                meta={(c) =>
                  [c.phone, c.email, selectedCustomer ? "" : c.customer?.name]
                    .filter(Boolean)
                    .join(" · ")
                }
                searchText={(c) => [c.phone, c.email, c.customer?.name].filter(Boolean).join(" ")}
                noun={{ one: "contact", many: "contacts" }}
                inputId="payment-contact"
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-date">
                Payment Date
              </label>
              <input
                id="payment-date"
                type="date"
                className={styles.input}
                value={paymentDate}
                onChange={(e) => setPaymentDate(e.target.value || today())}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-amount">
                Amount Received (₹)
              </label>
              <input
                id="payment-amount"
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

        <section className={page.card} aria-labelledby="payment-deposit-title">
          <h2 id="payment-deposit-title" className={page.cardTitle}>
            Payment Mode &amp; Deposit To
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-mode">
                Payment Mode
              </label>
              <select
                id="payment-mode"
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
              <label className={styles.label} htmlFor="payment-reference">
                Reference # (UTR / Cheque No.)
              </label>
              <input
                id="payment-reference"
                type="text"
                className={styles.input}
                value={referenceNo}
                onChange={(e) => setReferenceNo(e.target.value)}
                placeholder="UTR / Cheque # / UPI ref"
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-deposit-kind">
                Deposit To
              </label>
              <select
                id="payment-deposit-kind"
                className={styles.select}
                value={depositKind}
                onChange={(e) => setDepositKind(e.target.value as DepositKind)}
              >
                {(Object.keys(DEPOSIT_KIND_LABEL) as DepositKind[]).map((k) => (
                  <option key={k} value={k}>
                    {DEPOSIT_KIND_LABEL[k]}
                  </option>
                ))}
              </select>
            </div>

            {depositKind === "BANK" && (
              <div className={styles.field}>
                <label className={styles.label} htmlFor="payment-bank">
                  Bank Account
                </label>
                <select
                  id="payment-bank"
                  className={styles.select}
                  value={bankAccountId}
                  onChange={(e) => setBankAccountId(e.target.value)}
                >
                  <option value="">Select bank account...</option>
                  {(banks ?? [])
                    .filter((b) => b.is_active)
                    .map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.bank_name} — {b.account_no}
                      </option>
                    ))}
                </select>
              </div>
            )}

            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-charges">
                Bank Charges (₹, optional)
              </label>
              <input
                id="payment-charges"
                type="number"
                step="0.01"
                min="0"
                className={styles.input}
                value={bankCharges}
                onChange={(e) => setBankCharges(e.target.value)}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="payment-attachments">
                Proof Attachment(s)
              </label>
              <input
                id="payment-attachments"
                type="file"
                multiple
                className={styles.input}
                onChange={(e) => setAttachments(Array.from(e.target.files ?? []))}
              />
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="payment-allocations-title">
          <div className={page.cardHeader}>
            <h2 id="payment-allocations-title" className={page.cardTitle}>
              Open Invoices
            </h2>
            {invoicesList.length > 0 && (
              <button type="button" className={page.btnSecondary} onClick={autoAllocate}>
                Auto-fill from Amount Received
              </button>
            )}
          </div>

          {!canQueryOpen && (
            <p className={page.subtitle}>Pick a company or contact above to load unpaid invoices.</p>
          )}

          {canQueryOpen && loadingInvoices && <p className={page.subtitle}>Loading open invoices...</p>}

          {canQueryOpen && !loadingInvoices && invoicesList.length === 0 && (
            <p className={page.subtitle}>No open invoices found for this customer.</p>
          )}

          {invoicesList.length > 0 && (
            <>
              <div className={styles.tableWrapper}>
                <table className={styles.itemsTable}>
                  <thead>
                    <tr>
                      <th>Invoice #</th>
                      <th>Date</th>
                      <th style={{ textAlign: "right" }}>Total</th>
                      <th style={{ textAlign: "right" }}>Balance Due</th>
                      <th style={{ textAlign: "right", width: "160px" }}>Payment (₹)</th>
                      <th style={{ width: "120px" }}></th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoicesList.map((inv) => (
                      <tr key={inv.id}>
                        <td>{inv.invoice_no}</td>
                        <td>{longDate(inv.invoice_date)}</td>
                        <td style={{ textAlign: "right" }}>{rupees(inv.total)}</td>
                        <td style={{ textAlign: "right", fontWeight: 600 }}>
                          {rupees(inv.balance_due)}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            max={inv.balance_due}
                            aria-label={`Payment for ${inv.invoice_no}`}
                            className={styles.input}
                            style={{ textAlign: "right" }}
                            value={allocMap[inv.id] ?? ""}
                            onChange={(e) => {
                              setAllocMap((prev) => ({ ...prev, [inv.id]: e.target.value }));
                              setError("");
                            }}
                          />
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <button
                            type="button"
                            className={page.btnSecondary}
                            onClick={() => payFull(inv)}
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
                  <span>Amount Received</span>
                  <span>{rupees(receivedNum)}</span>
                </div>
                <div className={styles.totalRow}>
                  <span>Allocated</span>
                  <span>{rupees(totalAllocated)}</span>
                </div>
                <div className={`${styles.totalRow} ${styles.grandTotal}`}>
                  <span>Unallocated</span>
                  <span style={{ color: Math.abs(excess) > 0.005 ? "var(--color-danger)" : undefined }}>
                    {rupees(excess)}
                  </span>
                </div>
              </div>
            </>
          )}
        </section>

        <section className={page.card} aria-labelledby="payment-notes-title">
          <h2 id="payment-notes-title" className={page.cardTitle}>
            Notes
          </h2>
          <textarea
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
            form="payment-form"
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
