import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { PAYMENT_MODE_LABEL, longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import {
  Passbook,
  PassbookAction,
  type PassbookEntry,
} from "../../../shared/components/Passbook";
import type { PaymentMode } from "../../dms/sales/api/types";
import type { CreditNote, CreditNoteStatus } from "../api/types";

type Tab = "details" | "items" | "applications";

export const CREDIT_NOTE_STATUS_LABEL: Record<CreditNoteStatus, string> = {
  OPEN: "Open",
  CLOSED: "Closed",
  VOID: "Void",
};

export function CreditNoteStatusBadge({ creditNote }: { creditNote: CreditNote }) {
  return (
    <span className={styles.status} data-status={creditNote.status}>
      {CREDIT_NOTE_STATUS_LABEL[creditNote.status]}
    </span>
  );
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}

export function CreditNotePanel({
  creditNote,
  menu,
  onClose,
  onAdjust,
  onRefund,
}: {
  creditNote: CreditNote;
  menu: ReactNode;
  onClose: () => void;
  onAdjust?: () => void;
  onRefund?: () => void;
}) {
  const [tab, setTab] = useState<Tab>("details");
  const intra = creditNote.tax_mode === "INTRA";

  return (
    <DetailPanel
      label={creditNote.credit_note_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{creditNote.credit_note_no}</h2>
            <p className={panel.description}>{creditNote.buyer_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${creditNote.credit_note_no} details`}>
        {(["details", "items", "applications"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`cn-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`cn-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details"
              ? "Details"
              : id === "items"
                ? `Items (${String(creditNote.items.length)})`
                : `History (${String(creditNote.applications.length + 1)})`}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`cn-panel-${tab}`} aria-labelledby={`cn-tab-${tab}`} className={panel.panel}>
        <div className={panel.scroll}>
          {tab === "details" && (
            <dl className={styles.details}>
              <Fact label="Status">
                <CreditNoteStatusBadge creditNote={creditNote} />
              </Fact>
              <Fact label="Total">
                <span className={styles.amount}>{rupees(creditNote.total)}</span>
              </Fact>
              <Fact label="Credits used">{rupees(creditNote.credits_used)}</Fact>
              <Fact label="Balance remaining">{rupees(creditNote.balance_remaining)}</Fact>
              <Fact label="Credit date">{longDate(creditNote.credit_date)}</Fact>
              <Fact label="Invoice">{creditNote.invoice_no || null}</Fact>
              <Fact label="Sales return">{creditNote.return_no || null}</Fact>
              <Fact label="Place of supply">{creditNote.place_of_supply || null}</Fact>
              <Fact label="Subtotal">{rupees(creditNote.subtotal)}</Fact>
              {intra ? (
                <>
                  <Fact label="CGST">{rupees(creditNote.cgst)}</Fact>
                  <Fact label="SGST">{rupees(creditNote.sgst)}</Fact>
                </>
              ) : (
                <Fact label="IGST">{rupees(creditNote.igst)}</Fact>
              )}
              <Fact label="Buyer GSTIN">{creditNote.buyer_gstin || null}</Fact>
              <Fact label="Reason" wide>
                {creditNote.reason}
              </Fact>
              <Fact label="Notes" wide>
                {creditNote.notes}
              </Fact>
            </dl>
          )}

          {tab === "items" && (
            <table className={styles.linesTable}>
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Qty</th>
                  <th>Rate</th>
                  <th>Tax</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {creditNote.items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <div>{item.description}</div>
                      {item.hsn_code && <small>HSN {item.hsn_code}</small>}
                    </td>
                    <td>
                      {item.quantity} {item.unit}
                    </td>
                    <td>{rupees(item.rate)}</td>
                    <td>{item.gst_rate}%</td>
                    <td>{rupees(item.total_amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === "applications" && (
            <CreditPassbook creditNote={creditNote} onAdjust={onAdjust} onRefund={onRefund} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

const paise = (value: string | number) => Math.round(Number(value) * 100);
const fromPaise = (p: number) => rupees((p / 100).toFixed(2));

/**
 * THE CREDIT NOTE'S PASSBOOK (the owner, 2026-12-16): what it was raised for,
 * how much was ADJUSTED against invoices, how much REFUNDED, what is left --
 * and, while something is left, the two ways to use it. Then every entry,
 * oldest first, with the balance after it.
 */
export function CreditPassbook({
  creditNote,
  onAdjust,
  onRefund,
}: {
  creditNote: CreditNote;
  onAdjust?: () => void;
  onRefund?: () => void;
}) {
  const uses = [...creditNote.applications].sort(
    (a, b) =>
      a.applied_date.localeCompare(b.applied_date) || a.created_at.localeCompare(b.created_at),
  );
  const adjusted = uses
    .filter((u) => u.kind === "INVOICE_CREDIT")
    .reduce((t, u) => t + paise(u.amount), 0);
  const refunded = uses.filter((u) => u.kind === "REFUND").reduce((t, u) => t + paise(u.amount), 0);
  const canUse = creditNote.status === "OPEN" && Number(creditNote.balance_remaining) > 0;
  const source = creditNote.return_no || creditNote.invoice_no;
  let balance = paise(creditNote.total);

  const entries: PassbookEntry[] = [
    {
      key: "raised",
      title: "Credit note raised",
      sub: `${longDate(creditNote.credit_date)}${source ? ` · for ${source}` : ""}`,
      amount: rupees(creditNote.total),
      direction: "in",
      balance: fromPaise(balance),
    },
    ...uses.map((use): PassbookEntry => {
      balance -= paise(use.amount);
      const refund = use.kind === "REFUND";
      const how = refund
        ? [
            use.bank_account_name || "Cash",
            PAYMENT_MODE_LABEL[use.payment_mode as PaymentMode] ?? use.payment_mode,
            use.reference_no && `Ref ${use.reference_no}`,
          ]
            .filter(Boolean)
            .join(" · ")
        : "";
      return {
        key: use.id,
        title: refund ? "Refunded to customer" : `Adjusted against ${use.invoice_no}`,
        sub: `${longDate(use.applied_date)}${how ? ` · ${how}` : ""}`,
        note: use.notes || undefined,
        amount: rupees(use.amount),
        direction: "out",
        balance: fromPaise(balance),
      };
    }),
  ];
  if (creditNote.status === "VOID") {
    entries.push({
      key: "void",
      title: "Voided",
      sub: `${creditNote.voided_at ? longDate(creditNote.voided_at.slice(0, 10)) : "—"}${
        creditNote.void_reason ? ` · ${creditNote.void_reason}` : ""
      }`,
      amount: fromPaise(balance),
      direction: "out",
      balance: rupees(0),
    });
  }

  return (
    <Passbook
      label={creditNote.credit_note_no}
      summary={[
        { label: "Raised", value: rupees(creditNote.total) },
        { label: "Adjusted", value: fromPaise(adjusted) },
        { label: "Refunded", value: fromPaise(refunded) },
        {
          label: "Left to use",
          value: creditNote.status === "VOID" ? rupees(0) : rupees(creditNote.balance_remaining),
          highlight: true,
        },
      ]}
      actions={
        canUse && (onAdjust || onRefund) ? (
          <>
            {onAdjust && (
              <PassbookAction primary onClick={onAdjust}>
                Adjust against an invoice
              </PassbookAction>
            )}
            {onRefund && <PassbookAction onClick={onRefund}>Refund to customer</PassbookAction>}
          </>
        ) : undefined
      }
      entries={entries}
      empty={
        uses.length === 0 && creditNote.status === "OPEN"
          ? "Nothing adjusted or refunded yet. Adjust it against another of this customer's unpaid invoices, or refund it."
          : undefined
      }
    />
  );
}
