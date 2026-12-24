/**
 * NEW BILL -- THE NEW INVOICE FORM, MIRRORED (the owner, 2026-12-15): the vendor
 * sells, we buy. Bill details, From (Vendor) | To (Our Details), Items, Notes.
 *
 *   payables/bills/new?po=<poId>   FROM A SENT PURCHASE ORDER: the vendor and the
 *       lines come from the order and are locked -- wrong ones mean cancel the
 *       order and redo it. One live bill per order.
 *   payables/bills/new             STANDALONE: the vendor is picked THE ENQUIRY
 *       PAGE'S WAY -- a search-and-pick field; a name nobody has is offered as
 *       "+ Add new vendor", which opens New Vendor with the name filled in. The
 *       vendor's details then show READ ONLY. Lines are typed, with item search
 *       and "+ Add new item".
 *
 * Two numbers: the VENDOR'S bill number, typed and required, and ours
 * (BL/<code>/<FY4>/<NNNN>), given on Create. No due date, no draft.
 *
 * NOTHING IS SAVED until "View & Confirm" shows the bill as it will be saved
 * (the server's preview) and you confirm.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { Vendor } from "../../dms/purchase/api/types";
import {
  PurchaseLineItemsCard,
  emptyPurchaseLine,
  type PurchaseLineDraft,
} from "../../dms/purchase/components/PurchaseLineItemsCard";
import { VendorFormDialog } from "../../dms/purchase/components/VendorFormDialog";
import { VendorPicker } from "../../dms/purchase/components/VendorPicker";
import { useVendors } from "../../dms/purchase/hooks/usePurchase";
import { useProductPresets } from "../../dms/sales/hooks/useEnquiries";
import { rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/QuoteForm.module.css";
import paper from "../../dms/sales/components/SalesOrderDocument.module.css";
import type { Bill, BillWritePayload } from "../api/types";
import { BillPaper } from "../components/BillDocument";
import { useBillChoices, useCreateBill, usePreviewBill } from "../hooks/useAccounts";
import { AttachmentPicker, checkAttachments } from "../../../shared/components/Attachments";
import { addDays, daysBetween } from "../components/dueWords";

function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

const LOCKED = { background: "var(--color-surface-alt, #f1f5f9)", cursor: "not-allowed" } as const;

export function BillFormScreen() {
  const { membership } = useShellContext();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const billsPath = `/${membership.org_slug}/accounts/payables/bills`;
  const rawBack = search.get("back");
  // Back only to a page of this organisation -- never somewhere a crafted link chose.
  const back =
    rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : billsPath;
  const poId = search.get("po") ?? "";
  const fromOrder = Boolean(poId);

  // The picked vendor, and what is typed in its search (the enquiry's way).
  const [vendor, setVendor] = useState<Vendor | null>(null);
  const [typed, setTyped] = useState("");
  // "+ Add new vendor": New Vendor opens with the name typed.
  const [addingVendor, setAddingVendor] = useState<string | null>(null);
  const [vendorBillNo, setVendorBillNo] = useState("");
  const [billDate, setBillDate] = useState(today());
  // WHEN IT IS DUE (2026-12-19): the order's / vendor's credit days until the
  // person changes them (or the due date, which sets the days).
  const [creditTyped, setCreditTyped] = useState<number | null>(null);
  const [notes, setNotes] = useState("");
  // The vendor's bill itself, scanned or a PDF (the owner, 2026-12-18).
  const [files, setFiles] = useState<File[]>([]);
  const [lines, setLines] = useState<PurchaseLineDraft[]>(() => [emptyPurchaseLine()]);
  const [reviewing, setReviewing] = useState<Bill | null>(null);
  const [error, setError] = useState("");

  const { data: vendors } = useVendors("ACTIVE");
  const { data: products } = useProductPresets();
  // Us always; the order's vendor and lines, or the picked vendor's details.
  const choices = useBillChoices(poId, fromOrder ? "" : (vendor?.id ?? ""));
  const shown = choices.data;
  const preview = usePreviewBill();
  const create = useCreateBill();

  // THE CREDIT ALREADY AGREED (the owner, 2026-12-19): the order's, else the
  // vendor's, is filled in and locked like the vendor's other details; only when
  // neither has one does the form ask.
  const knownCredit = choices.data?.credit_days ?? null;
  const creditSource = choices.data?.credit_source ?? "";
  const creditDays = knownCredit ?? creditTyped ?? 0;
  const dueDate = addDays(billDate, creditDays);

  const payload = useMemo<BillWritePayload>(
    () => ({
      ...(fromOrder
        ? { purchase_order_id: poId }
        : {
            vendor_id: vendor?.id ?? null,
            items: lines
              .filter((l) => l.item_name.trim() || l.description.trim())
              .map((l) => ({
                product_id: l.product_id || null,
                item_name: (l.item_name || l.description).trim(),
                description: l.description.trim(),
                hsn_code: l.hsn_code.trim(),
                unit: l.unit.trim() || "nos",
                quantity: Math.max(1, Math.floor(l.quantity || 1)),
                rate: String(l.rate || 0),
                gst_rate: String(l.gst_rate ?? 18),
              })),
          }),
      vendor_bill_no: vendorBillNo.trim(),
      bill_date: billDate,
      // Sent only when the form asked for it; a known credit is the server's to apply.
      credit_days: knownCredit === null ? creditDays : null,
      notes: notes.trim(),
    }),
    [fromOrder, poId, vendor, lines, vendorBillNo, billDate, knownCredit, creditDays, notes],
  );

  /** Pick a vendor -- from the search, or just made in New Vendor. */
  const pick = (picked: Vendor) => {
    setVendor(picked);
    setTyped(picked.name);
  };
  /** Typing searches; an exact name picks that vendor, anything else un-picks. */
  const handleType = (value: string) => {
    setTyped(value);
    const match = vendors?.find((v) => v.name.trim().toLowerCase() === value.trim().toLowerCase());
    setVendor(match ?? null);
  };

  const viewAndConfirm = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!vendorBillNo.trim()) {
      setError("Enter the vendor's bill number.");
      return;
    }
    const badFile = checkAttachments(files);
    if (badFile) {
      setError(badFile);
      return;
    }
    if (!fromOrder) {
      if (!vendor) {
        setError("Choose the vendor this bill is from, or add a new one.");
        return;
      }
      if (payload.items?.length === 0) {
        setError("Add at least one item to the bill.");
        return;
      }
    }
    preview.mutate(payload, {
      onSuccess: (worked) => setReviewing(worked),
      onError: (err) => setError(apiErrorMessage(err, "The bill could not be worked out.")),
    });
  };

  const confirm = () =>
    create.mutate({ ...payload, files }, {
      onSuccess: (bill) => void navigate(`${billsPath}/${bill.id}`),
      onError: (err) => {
        setReviewing(null);
        setError(apiErrorMessage(err, "The bill was not created."));
      },
    });

  // The vendor's details, once there is a vendor (or an order) to show.
  const known = fromOrder || vendor ? shown : undefined;
  const orderLines = fromOrder ? (shown?.items ?? []) : [];
  const orderTotals = orderLines.reduce(
    (sum, l) => {
      const taxable = l.quantity * Number(l.rate) * (1 - Number(l.discount_pct || 0) / 100);
      return { taxable: sum.taxable + taxable, tax: sum.tax + (taxable * Number(l.gst_rate)) / 100 };
    },
    { taxable: 0, tax: 0 },
  );

  const lockedText = (value: string | undefined, id: string) => (
    <input id={id} className={styles.input} value={value ?? ""} readOnly style={LOCKED} />
  );

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={() => void navigate(back)} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>New Bill</h1>
            <p className={page.subtitle}>
              {fromOrder
                ? `From purchase order ${shown?.po_no ?? "…"} · ${shown?.vendor_name ?? ""}`
                : vendor?.name || "Choose the vendor the bill is from"}
            </p>
          </div>
        </div>
      </header>

      <form id="bill-form" onSubmit={viewAndConfirm} className={`${page.body} ${styles.form}`} noValidate>
        {(error || choices.isError) && (
          <div className={styles.errorSummary} role="alert">
            {error && <p>{error}</p>}
            {choices.isError && <p>{apiErrorMessage(choices.error, "The bill could not be started.")}</p>}
          </div>
        )}
        {fromOrder && (
          <p className={page.notice}>
            Filled in from the purchase order. If the vendor or the items are wrong, cancel the
            purchase order and redo it — only the bill&apos;s own details below can change.
          </p>
        )}
        {/* What this bill does to stock (Inventory, 2026-12-23). */}
        {shown?.receive_status === "NOT_RECEIVED" && (
          <p className={page.notice}>
            These goods have not been received yet. Creating the bill adds them to stock. If they
            have not arrived, or some were rejected, use Receive goods on the purchase order first.
          </p>
        )}
        {shown?.receive_status === "PARTIALLY_RECEIVED" && (
          <p className={page.notice}>
            Only part of this order has been received. The bill is for the whole order; the rest is
            added to stock when it is received.
          </p>
        )}

        <section className={page.card} aria-labelledby="bill-details-title">
          <h2 id="bill-details-title" className={page.cardTitle}>
            Bill details
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="bill-number">
                Bill Number
              </label>
              <input id="bill-number" className={styles.input} value="Given when created" readOnly disabled />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="bill-po">
                Purchase Order
              </label>
              <input
                id="bill-po"
                className={styles.input}
                value={fromOrder ? (shown?.po_no ?? "") : "Standalone"}
                readOnly
                disabled
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="bill-vendor-no">
                Vendor&apos;s Bill Number <span style={{ color: "red" }}>*</span>
              </label>
              <input
                id="bill-vendor-no"
                className={styles.input}
                maxLength={50}
                value={vendorBillNo}
                placeholder="As printed on the vendor's bill"
                onChange={(e) => setVendorBillNo(e.target.value)}
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="bill-date">
                Bill Date
              </label>
              <input
                id="bill-date"
                type="date"
                className={styles.input}
                value={billDate}
                onChange={(e) => setBillDate(e.target.value || today())}
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="bill-credit-days">
                Credit period (days)
              </label>
              <input
                id="bill-credit-days"
                type="number"
                min={0}
                max={365}
                className={styles.input}
                value={creditDays}
                readOnly={knownCredit !== null}
                disabled={knownCredit !== null}
                onChange={(e) =>
                  setCreditTyped(Math.max(0, Math.min(365, Math.floor(Number(e.target.value) || 0))))
                }
              />
              <span style={{ fontSize: "var(--text-xs)", color: "var(--color-text-3)" }}>
                {creditSource === "order"
                  ? "From the purchase order"
                  : creditSource === "vendor"
                    ? "From the vendor"
                    : fromOrder || vendor
                      ? "Not set on the purchase order or vendor — enter it here"
                      : "Filled in from the vendor once picked"}
              </span>
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="bill-due-date">
                Due Date
              </label>
              <input
                id="bill-due-date"
                type="date"
                className={styles.input}
                min={billDate}
                value={dueDate}
                readOnly={knownCredit !== null}
                disabled={knownCredit !== null}
                onChange={(e) => {
                  if (!e.target.value) return;
                  setCreditTyped(Math.max(0, daysBetween(billDate, e.target.value)));
                }}
              />
            </div>
          </div>
        </section>

        <div className={page.cards}>
          <div className={page.card}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 className={page.cardTitle}>From (Vendor)</h3>
              <span style={{ fontSize: "0.72rem", color: "var(--color-text-3, #64748b)" }}>
                {fromOrder ? "From the purchase order" : "Search a vendor, or add a new one"}
              </span>
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="from-vendor">
                Vendor
              </label>
              {fromOrder ? (
                lockedText(shown?.vendor_name, "from-vendor")
              ) : (
                <VendorPicker
                  inputId="from-vendor"
                  vendors={vendors}
                  value={typed}
                  selectedId={vendor?.id ?? null}
                  onType={handleType}
                  onPick={pick}
                  onAddNew={(name) => setAddingVendor(name)}
                />
              )}
            </div>

            {/* THE VENDOR'S DETAILS, IN FIELDS, READ ONLY -- from the vendor (or
                the order), never typed here; as the invoice's customer. */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-person">Contact Person</label>
                {lockedText(known?.contact_person, "from-person")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-phone">Phone Number</label>
                {lockedText(known?.phone, "from-phone")}
              </div>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-email">Email Address</label>
                {lockedText(known?.email, "from-email")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-state">Source of Supply (State)</label>
                {lockedText(known?.source_of_supply, "from-state")}
              </div>
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="from-address">Address</label>
              <textarea
                id="from-address"
                className={styles.textarea}
                value={known?.vendor_address ?? ""}
                readOnly
                style={{ ...LOCKED, minHeight: "50px" }}
              />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-gstin">
                  Vendor GSTIN
                </label>
                {lockedText(known?.vendor_gstin, "from-gstin")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="from-pan">Vendor PAN</label>
                {lockedText(known?.vendor_pan, "from-pan")}
              </div>
            </div>
          </div>

          <div className={page.card}>
            <h3 className={page.cardTitle}>To (Our Details)</h3>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="to-name">Company Name</label>
              {lockedText(shown?.buyer_name, "to-name")}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-phone">Phone Number</label>
                {lockedText(shown?.buyer_phone, "to-phone")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-email">Email Address</label>
                {lockedText(shown?.buyer_email, "to-email")}
              </div>
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="to-state">State</label>
              {lockedText(shown?.buyer_state, "to-state")}
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="to-address">Address</label>
              <textarea
                id="to-address"
                className={styles.textarea}
                value={shown?.buyer_address ?? ""}
                readOnly
                style={{ ...LOCKED, minHeight: "50px" }}
              />
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3)" }}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-gstin">Our GSTIN</label>
                {lockedText(shown?.buyer_gstin, "to-gstin")}
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="to-pan">Our PAN</label>
                {lockedText(shown?.buyer_pan, "to-pan")}
              </div>
            </div>
          </div>
        </div>

        {fromOrder ? (
          <div className={page.card}>
            <div className={page.cardHeader}>
              <h3 className={page.cardTitle}>Items</h3>
            </div>
            <div className={styles.tableWrapper}>
              <table className={styles.itemsTable}>
                <thead>
                  <tr>
                    <th>Item / Description</th>
                    <th style={{ width: "80px" }}>Qty</th>
                    <th style={{ width: "90px" }}>Unit</th>
                    <th style={{ width: "120px" }}>Rate (₹)</th>
                    <th style={{ width: "80px" }}>Tax %</th>
                  </tr>
                </thead>
                <tbody>
                  {orderLines.map((item, index) => (
                    <tr key={`${item.item_name}-${String(index)}`}>
                      <td>
                        {item.item_name || item.description}
                        {item.hsn_code && (
                          <div style={{ fontSize: "0.75rem", color: "#64748b" }}>HSN {item.hsn_code}</div>
                        )}
                      </td>
                      <td>{item.quantity}</td>
                      <td>{item.unit}</td>
                      <td>{rupees(item.rate)}</td>
                      <td>{Number(item.gst_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className={styles.totals}>
              <div className={styles.totalRow}>
                <span>Subtotal (taxable)</span>
                <span>{rupees(orderTotals.taxable)}</span>
              </div>
              <div className={styles.totalRow}>
                <span>GST</span>
                <span>{rupees(orderTotals.tax)}</span>
              </div>
              <div className={`${styles.totalRow} ${styles.grandTotal}`}>
                <span>Grand total</span>
                <span>{rupees(Math.round(orderTotals.taxable + orderTotals.tax))}</span>
              </div>
            </div>
          </div>
        ) : (
          <PurchaseLineItemsCard lines={lines} onChange={setLines} products={products} title="Items" />
        )}

        <div className={page.card}>
          <h3 className={page.cardTitle}>Notes</h3>
          <textarea
            aria-label="Notes"
            className={styles.textarea}
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </div>

        <div className={page.card}>
          <h3 className={page.cardTitle}>Attachments</h3>
          <AttachmentPicker
            id="bill-files"
            label="Upload the bill the vendor gave you"
            files={files}
            onChange={setFiles}
            labelClassName={page.label}
          />
        </div>
      </form>

      <footer className={page.footer}>
        <div className={styles.footerActions}>
          <button type="button" className={page.btnSecondary} onClick={() => void navigate(back)}>
            Cancel
          </button>
          <button
            type="submit"
            form="bill-form"
            className={page.btnPrimary}
            disabled={preview.isPending || choices.isError}
          >
            {preview.isPending ? "Working out…" : "View & Confirm"}
          </button>
        </div>
      </footer>

      <VendorFormDialog
        initialName={addingVendor}
        onClose={() => setAddingVendor(null)}
        onSaved={(saved) => {
          setAddingVendor(null);
          // The new vendor is the bill's.
          pick(saved);
        }}
      />
      {reviewing && (
        <ConfirmBill
          bill={reviewing}
          pending={create.isPending}
          onConfirm={confirm}
          onBack={() => setReviewing(null)}
        />
      )}
    </div>
  );
}

/**
 * VIEW & CONFIRM: the bill exactly as it will be saved. Confirm saves it
 * numbered; Back to edit returns to the form. Nothing is saved before.
 */
function ConfirmBill({
  bill,
  pending,
  onConfirm,
  onBack,
}: {
  bill: Bill;
  pending: boolean;
  onConfirm: () => void;
  onBack: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog ref={ref} className={paper.dialog} onClose={onBack} aria-label="Confirm bill">
      <div className={paper.toolbar}>
        <button type="button" className={paper.primary} onClick={onConfirm} disabled={pending}>
          {pending ? "Creating…" : "Confirm & Create bill"}
        </button>
        <button type="button" className={paper.button} onClick={onBack} disabled={pending}>
          Back to edit
        </button>
      </div>
      <BillPaper bill={bill} />
    </dialog>
  );
}
