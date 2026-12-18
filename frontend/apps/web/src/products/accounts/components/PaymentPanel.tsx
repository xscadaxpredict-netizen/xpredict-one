import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import type { PaymentReceived } from "../../dms/sales/api/types";
import { Passbook, type PassbookEntry } from "../../../shared/components/Passbook";
import {
  DEPOSIT_KIND_LABEL,
  INVOICE_STATUS_LABEL,
  PAYMENT_MODE_LABEL,
  longDate,
  rupees,
} from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";

type Tab = "details" | "invoices" | "history";

interface PaymentPanelProps {
  payment: PaymentReceived;
  menu: ReactNode;
  onClose: () => void;
}

export type PaymentDisplayStatus = "PAID" | "PARTIALLY_PAID" | "VOID";

export function paymentDisplayStatus(payment: PaymentReceived): PaymentDisplayStatus {
  if (payment.status === "VOID") return "VOID";
  if (
    payment.allocations.length > 0 &&
    payment.allocations.every((a) => a.invoice_status === "PAID")
  ) {
    return "PAID";
  }
  return "PARTIALLY_PAID";
}

const DISPLAY_STATUS_LABEL: Record<PaymentDisplayStatus, string> = {
  PAID: "Paid",
  PARTIALLY_PAID: "Partially paid",
  VOID: "Void",
};

export function PaymentStatusBadge({ payment }: { payment: PaymentReceived }) {
  const display = paymentDisplayStatus(payment);
  return (
    <span className={styles.status} data-status={display}>
      {DISPLAY_STATUS_LABEL[display]}
    </span>
  );
}

export function PaymentPanel({ payment, menu, onClose }: PaymentPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const label = payment.payment_no;

  return (
    <DetailPanel
      label={label}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{label}</h2>
            <p className={panel.description}>{payment.customer_name || "Customer"}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${label} details`}>
        {(["details", "invoices", "history"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`payment-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`payment-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details"
              ? "Details"
              : id === "invoices"
                ? `Invoices (${String(payment.allocations.length)})`
                : "History"}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`payment-panel-${tab}`}
        aria-labelledby={`payment-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab payment={payment} />}
          {tab === "invoices" && <InvoicesTab payment={payment} />}
          {tab === "history" && <HistoryTab payment={payment} />}
        </div>
      </div>
    </DetailPanel>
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

function DetailsTab({ payment }: { payment: PaymentReceived }) {
  const depositLabel =
    payment.deposit_kind === "BANK" && payment.bank
      ? `${payment.bank.bank_name} — ${payment.bank.account_no}`
      : DEPOSIT_KIND_LABEL[payment.deposit_kind];

  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <PaymentStatusBadge payment={payment} />
      </Fact>
      <Fact label="Amount received">
        <span className={styles.amount}>{rupees(payment.amount)}</span>
      </Fact>
      <Fact label="Payment date">{longDate(payment.payment_date)}</Fact>
      <Fact label="Payment mode">{PAYMENT_MODE_LABEL[payment.mode]}</Fact>
      <Fact label="Reference #">{payment.reference_no}</Fact>
      <Fact label="Deposit to">{depositLabel}</Fact>
      {Number(payment.bank_charges) > 0 && (
        <Fact label="Bank charges">{rupees(payment.bank_charges)}</Fact>
      )}
      {payment.notes && (
        <Fact label="Notes" wide>
          {payment.notes}
        </Fact>
      )}
      {payment.attachments.length > 0 && (
        <Fact label="Attachments" wide>
          <ul style={{ margin: 0, paddingLeft: 16 }}>
            {payment.attachments.map((att) => (
              <li key={att.id}>
                <a href={att.url} target="_blank" rel="noreferrer">
                  {att.file_name || "Attachment"}
                </a>
              </li>
            ))}
          </ul>
        </Fact>
      )}
    </dl>
  );
}

function InvoicesTab({ payment }: { payment: PaymentReceived }) {
  const { membership } = useShellContext();
  const basePath = `/${membership.org_slug}/accounts/sales/invoices`;
  return (
    <div style={{ display: "grid", gap: 8 }}>
      {payment.allocations.map((alloc) => (
        <div
          key={alloc.id}
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            padding: "10px 12px",
            border: "1px solid var(--color-border)",
            borderRadius: 8,
          }}
        >
          <div>
            <Link to={`${basePath}/${alloc.invoice_id}`} style={{ fontWeight: 600 }}>
              {alloc.invoice_no}
            </Link>
            <div style={{ fontSize: 12, color: "var(--color-text-2)" }}>
              {longDate(alloc.invoice_date)} · Total {rupees(alloc.invoice_total)}
            </div>
          </div>
          <span className={styles.amount}>{rupees(alloc.amount)}</span>
        </div>
      ))}
    </div>
  );
}

const paise = (value: string | number) => Math.round(Number(value) * 100);
const fromPaise = (p: number) => rupees((p / 100).toFixed(2));

/**
 * HISTORY AS A PASSBOOK (the owner, 2026-12-16 -- as credit notes show it): the
 * money that came in, each invoice it was applied to with what was left after,
 * and a Void line if it was voided.
 */
function HistoryTab({ payment }: { payment: PaymentReceived }) {
  const applied = payment.allocations.reduce((t, a) => t + paise(a.amount), 0);
  let balance = paise(payment.amount);
  const how = [
    PAYMENT_MODE_LABEL[payment.mode],
    payment.bank?.bank_name ?? DEPOSIT_KIND_LABEL[payment.deposit_kind],
    payment.reference_no && `Ref ${payment.reference_no}`,
  ]
    .filter(Boolean)
    .join(" · ");
  const entries: PassbookEntry[] = [
    {
      key: "received",
      title: `Payment received from ${payment.customer_name || "the customer"}`,
      sub: `${longDate(payment.payment_date)} · ${how}`,
      amount: rupees(payment.amount),
      direction: "in",
      balance: fromPaise(balance),
    },
    ...payment.allocations.map((alloc): PassbookEntry => {
      balance -= paise(alloc.amount);
      return {
        key: alloc.id,
        title: `Applied to ${alloc.invoice_no}`,
        sub: `Invoice of ${longDate(alloc.invoice_date)} · ${rupees(alloc.invoice_total)} · now ${
          INVOICE_STATUS_LABEL[alloc.invoice_status]
        }`,
        amount: rupees(alloc.amount),
        direction: "out",
        balance: fromPaise(balance),
      };
    }),
  ];
  if (payment.status === "VOID") {
    entries.push({
      key: "void",
      title: "Voided — the invoices it paid are due again",
      sub: `${payment.voided_at ? longDate(payment.voided_at) : "—"}${
        payment.void_reason ? ` · ${payment.void_reason}` : ""
      }`,
    });
  }
  return (
    <Passbook
      label={payment.payment_no}
      summary={[
        { label: "Received", value: rupees(payment.amount) },
        { label: "Applied to invoices", value: fromPaise(applied) },
        ...(Number(payment.bank_charges) > 0
          ? [{ label: "Bank charges", value: rupees(payment.bank_charges) }]
          : []),
        {
          label: "Unapplied",
          value: fromPaise(paise(payment.amount) - applied),
          highlight: true,
        },
      ]}
      entries={entries}
    />
  );
}
