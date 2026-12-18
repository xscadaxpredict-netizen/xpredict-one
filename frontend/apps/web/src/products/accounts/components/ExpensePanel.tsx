/**
 * An expense, opened beside the Expenses list (2026-12-15).
 *
 *   Details  number, status, date, head, who was paid, amount + GST, how paid
 *   History  when it was recorded, and when and why it was voided
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { PAYMENT_MODE_LABEL, longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { Expense } from "../api/types";
import { useAddExpenseProof } from "../hooks/useAccounts";
import { EXPENSE_CATEGORY_LABEL, EXPENSE_STATUS_LABEL, PAID_THROUGH_LABEL } from "./payablesWords";
import { ProofList } from "./ProofFiles";

type Tab = "details" | "history";

export function ExpenseStatusBadge({ expense }: { expense: Pick<Expense, "status"> }) {
  return (
    <span className={styles.status} data-status={expense.status === "VOID" ? "VOID" : "PAID"}>
      {EXPENSE_STATUS_LABEL[expense.status]}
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

export function ExpensePanel({
  expense,
  menu,
  onClose,
}: {
  expense: Expense;
  menu: ReactNode;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>("details");
  const when = (value: string | null) => (value ? new Date(value).toLocaleString("en-IN") : "");
  const gst = Number(expense.cgst) + Number(expense.sgst) + Number(expense.igst);

  return (
    <DetailPanel
      label={expense.expense_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{expense.expense_no}</h2>
            <p className={panel.description}>{EXPENSE_CATEGORY_LABEL[expense.category]}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${expense.expense_no} details`}>
        {(["details", "history"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`expense-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`expense-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details" ? "Details" : "History"}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`expense-panel-${tab}`}
        aria-labelledby={`expense-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && (
            <dl className={styles.details}>
              <Fact label="Status">
                <ExpenseStatusBadge expense={expense} />
              </Fact>
              <Fact label="Total">
                <span className={styles.amount}>{rupees(expense.total)}</span>
              </Fact>
              <Fact label="Expense date">{longDate(expense.expense_date)}</Fact>
              <Fact label="Expense head">{EXPENSE_CATEGORY_LABEL[expense.category]}</Fact>
              <Fact label="Amount (before GST)">{rupees(expense.amount)}</Fact>
              <Fact label="GST">
                {gst === 0
                  ? "None"
                  : expense.tax_mode === "INTRA"
                    ? `${Number(expense.gst_rate)}% · CGST ${rupees(expense.cgst)} + SGST ${rupees(expense.sgst)}`
                    : `${Number(expense.gst_rate)}% · IGST ${rupees(expense.igst)}`}
              </Fact>
              <Fact label="Paid to">{expense.paid_to}</Fact>
              {expense.vendor_gstin && <Fact label="Vendor GSTIN">{expense.vendor_gstin}</Fact>}
              <Fact label="Receipt / invoice #">{expense.reference_no}</Fact>
              <Fact label="Payment mode">{PAYMENT_MODE_LABEL[expense.mode]}</Fact>
              {expense.mode !== "CASH" && (
                <Fact label="UTR / transaction ref">{expense.transaction_ref}</Fact>
              )}
              <Fact label="Paid from">
                {expense.paid_through === "BANK"
                  ? expense.bank_account_label
                  : PAID_THROUGH_LABEL[expense.paid_through]}
              </Fact>
              {expense.status === "VOID" && (
                <Fact label="Voided" wide>
                  {`${longDate(expense.voided_at)}${expense.void_reason ? ` · ${expense.void_reason}` : ""}`}
                </Fact>
              )}
              {expense.notes && (
                <Fact label="Notes" wide>
                  {expense.notes}
                </Fact>
              )}
              <Fact label="Proof of payment" wide>
                <ExpenseProof expense={expense} />
              </Fact>
            </dl>
          )}

          {tab === "history" && (
            <ul className={styles.items}>
              <li className={styles.item}>
                <div className={styles.itemBody}>
                  <p className={styles.itemTitle}>Recorded as {expense.expense_no}</p>
                  <p className={styles.itemMeta}>{when(expense.created_at)}</p>
                </div>
              </li>
              {expense.status === "VOID" && (
                <li className={styles.item}>
                  <div className={styles.itemBody}>
                    <p className={styles.itemTitle}>Voided</p>
                    <p className={styles.itemMeta}>{when(expense.voided_at)}</p>
                    {expense.void_reason && <p className={styles.itemText}>{expense.void_reason}</p>}
                  </div>
                </li>
              )}
            </ul>
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function ExpenseProof({ expense }: { expense: Expense }) {
  const add = useAddExpenseProof();
  return (
    <ProofList
      files={expense.attachments}
      canAdd={expense.status !== "VOID"}
      pending={add.isPending}
      onAdd={(files, done) => add.mutate({ expenseId: expense.id, files }, done)}
    />
  );
}
