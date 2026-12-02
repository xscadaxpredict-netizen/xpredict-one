import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import type { PaymentReceived } from "../api/types";
import {
  DEPOSIT_KIND_LABEL,
  PAYMENT_MODE_LABEL,
  longDate,
  rupees,
} from "./salesWords";
import styles from "../screens/Sales.module.css";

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
  const basePath = `/${membership.org_slug}/dms/sales/invoices`;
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

function HistoryTab({ payment }: { payment: PaymentReceived }) {
  return (
    <dl className={styles.details}>
      <Fact label="Recorded">{longDate(payment.recorded_at ?? payment.created_at)}</Fact>
      {payment.voided_at && <Fact label="Voided">{longDate(payment.voided_at)}</Fact>}
      {payment.void_reason && (
        <Fact label="Void reason" wide>
          {payment.void_reason}
        </Fact>
      )}
    </dl>
  );
}
