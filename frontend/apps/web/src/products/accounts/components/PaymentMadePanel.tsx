/**
 * A payment to a vendor, opened beside the Payments Made list (2026-12-15) --
 * Payments Received's panel, mirrored.
 *
 *   Details  number, status, date, vendor, amount, how and from where it was paid
 *   Bills    the bills it settled and how much went to each
 *   History  when it was recorded, and when and why it was voided
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { PAYMENT_MODE_LABEL, longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { PaymentMade } from "../api/types";
import { useAddPaymentMadeProof } from "../hooks/useAccounts";
import { PAID_THROUGH_LABEL, PAYMENT_MADE_STATUS_LABEL } from "./payablesWords";
import { ProofList } from "./ProofFiles";
import { Passbook, type PassbookEntry } from "../../../shared/components/Passbook";

type Tab = "details" | "bills" | "history";

export function PaymentMadeStatusBadge({ payment }: { payment: Pick<PaymentMade, "status"> }) {
  return (
    <span className={styles.status} data-status={payment.status === "VOID" ? "VOID" : "PAID"}>
      {PAYMENT_MADE_STATUS_LABEL[payment.status]}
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

export function PaymentMadePanel({
  payment,
  menu,
  onClose,
}: {
  payment: PaymentMade;
  menu: ReactNode;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>("details");
  const { membership } = useShellContext();
  const billsPath = `/${membership.org_slug}/accounts/payables/bills`;

  return (
    <DetailPanel
      label={payment.payment_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{payment.payment_no}</h2>
            <p className={panel.description}>{payment.vendor_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${payment.payment_no} details`}>
        {(["details", "bills", "history"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`payment-made-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`payment-made-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details"
              ? "Details"
              : id === "bills"
                ? `Bills (${String(payment.allocations.length)})`
                : "History"}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`payment-made-panel-${tab}`}
        aria-labelledby={`payment-made-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && (
            <dl className={styles.details}>
              <Fact label="Status">
                <PaymentMadeStatusBadge payment={payment} />
              </Fact>
              <Fact label="Amount paid">
                <span className={styles.amount}>{rupees(payment.amount)}</span>
              </Fact>
              <Fact label="Payment date">{longDate(payment.payment_date)}</Fact>
              <Fact label="Vendor">{payment.vendor_name}</Fact>
              <Fact label="Payment mode">{PAYMENT_MODE_LABEL[payment.mode]}</Fact>
              <Fact label="Reference # (UTR / cheque)">{payment.reference_no}</Fact>
              <Fact label="Paid from">
                {payment.paid_through === "BANK"
                  ? payment.bank_account_label
                  : PAID_THROUGH_LABEL[payment.paid_through]}
              </Fact>
              {Number(payment.bank_charges) > 0 && (
                <Fact label="Bank charges">{rupees(payment.bank_charges)}</Fact>
              )}
              {payment.status === "VOID" && (
                <Fact label="Voided" wide>
                  {`${longDate(payment.voided_at)}${payment.void_reason ? ` · ${payment.void_reason}` : ""}`}
                </Fact>
              )}
              {payment.notes && (
                <Fact label="Notes" wide>
                  {payment.notes}
                </Fact>
              )}
              <Fact label="Proof of payment" wide>
                <PaymentProof payment={payment} />
              </Fact>
            </dl>
          )}

          {tab === "bills" && (
            <table className={styles.miniTable}>
              <thead>
                <tr>
                  <th scope="col">Bill</th>
                  <th scope="col" className={styles.numeric}>
                    Bill total
                  </th>
                  <th scope="col" className={styles.numeric}>
                    Paid
                  </th>
                </tr>
              </thead>
              <tbody>
                {payment.allocations.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <Link to={`${billsPath}/${a.bill_id}`}>{a.bill_no}</Link>
                      <div className={styles.itemMeta}>
                        Vendor # {a.vendor_bill_no} · {longDate(a.bill_date)}
                      </div>
                    </td>
                    <td className={styles.numeric}>{rupees(a.bill_total)}</td>
                    <td className={styles.numeric}>{rupees(a.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {tab === "history" && <PaymentMadeHistory payment={payment} />}
        </div>
      </div>
    </DetailPanel>
  );
}

const paise = (value: string | number) => Math.round(Number(value) * 100);
const fromPaise = (p: number) => rupees((p / 100).toFixed(2));

/**
 * HISTORY AS A PASSBOOK (the owner, 2026-12-16 -- as credit notes show it): the
 * money paid out, each bill it settled with what was left after, and a Void
 * line if it was voided.
 */
function PaymentMadeHistory({ payment }: { payment: PaymentMade }) {
  const applied = payment.allocations.reduce((t, a) => t + paise(a.amount), 0);
  let balance = paise(payment.amount);
  const how = [
    PAYMENT_MODE_LABEL[payment.mode],
    payment.bank_account_label || PAID_THROUGH_LABEL[payment.paid_through],
    payment.reference_no && `Ref ${payment.reference_no}`,
  ]
    .filter(Boolean)
    .join(" · ");
  const entries: PassbookEntry[] = [
    {
      key: "paid",
      title: `Paid to ${payment.vendor_name || "the vendor"}`,
      sub: `${longDate(payment.payment_date)} · ${how}`,
      amount: rupees(payment.amount),
      balance: fromPaise(balance),
    },
    ...payment.allocations.map((a): PassbookEntry => {
      balance -= paise(a.amount);
      return {
        key: a.id,
        title: `Settled ${a.bill_no}${a.vendor_bill_no ? ` (their ${a.vendor_bill_no})` : ""}`,
        sub: `Bill of ${longDate(a.bill_date)} · ${rupees(a.bill_total)}`,
        amount: rupees(a.amount),
        direction: "out",
        balance: fromPaise(balance),
      };
    }),
  ];
  if (payment.status === "VOID") {
    entries.push({
      key: "void",
      title: "Voided — its bills were put back",
      sub: `${payment.voided_at ? longDate(payment.voided_at) : "—"}${
        payment.void_reason ? ` · ${payment.void_reason}` : ""
      }`,
    });
  }
  return (
    <Passbook
      label={payment.payment_no}
      summary={[
        { label: "Paid", value: rupees(payment.amount) },
        { label: "Against bills", value: fromPaise(applied) },
        ...(Number(payment.bank_charges) > 0
          ? [{ label: "Bank charges", value: rupees(payment.bank_charges) }]
          : []),
        { label: "Not against a bill", value: fromPaise(paise(payment.amount) - applied), highlight: true },
      ]}
      entries={entries}
    />
  );
}

function PaymentProof({ payment }: { payment: PaymentMade }) {
  const add = useAddPaymentMadeProof();
  return (
    <ProofList
      files={payment.attachments}
      canAdd={payment.status !== "VOID"}
      pending={add.isPending}
      onAdd={(files, done) => add.mutate({ paymentId: payment.id, files }, done)}
    />
  );
}
