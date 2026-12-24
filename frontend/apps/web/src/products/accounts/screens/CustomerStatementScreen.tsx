/**
 * A COMPANY'S STATEMENT -- its passbook (the owner, 2026-12-16). Every invoice
 * (Dr), payment and credit note (Cr) and refund (Dr) in date order with the
 * running balance, from the balance brought forward. A credit adjusted against
 * an invoice and goods returned are listed in grey: they move nothing, the
 * credit note already did. Reached from Accounts Home's customer rows.
 */

import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { PeriodFilter, usePeriodFilter } from "../../../shared/components/PeriodFilter";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import kpi from "../../dms/sales/screens/SalesDashboardScreen.module.css";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { StatementEntry, StatementEntryKind } from "../api/types";
import { useCustomerStatement } from "../hooks/useAccounts";
import own from "./AccountsDashboard.module.css";
import { BalanceText } from "./AccountsDashboardScreen";

const KIND_LABEL: Record<StatementEntryKind, string> = {
  invoice: "Invoice",
  payment: "Payment received",
  return: "Sales return",
  credit_note: "Credit note",
  adjustment: "Credit adjusted",
  refund: "Refund",
};

export function CustomerStatementScreen() {
  const { membership } = useShellContext();
  const base = `/${membership.org_slug}/accounts`;
  const { customerKey = "" } = useParams<{ customerKey: string }>();
  const customer = decodeURIComponent(customerKey);
  const [search] = useSearchParams();
  const from = search.get("from") ?? "";
  const to = search.get("to") ?? "";
  const period = usePeriodFilter(from || to ? { period: "custom", from, to } : {});
  const { data, isPending, isError, error, refetch } = useCustomerStatement(
    customer,
    period.range.from,
    period.range.to,
  );

  const link = (entry: StatementEntry): string | null => {
    if (!entry.record_id) return null;
    switch (entry.kind) {
      case "invoice":
        return `${base}/sales/invoices/${entry.record_id}`;
      case "payment":
        return `${base}/sales/payments/${entry.record_id}`;
      case "return":
        return `${base}/sales/returns/${entry.record_id}`;
      default:
        return `${base}/sales/credit-notes/${entry.record_id}`;
    }
  };

  return (
    <div className={listStyles.page}>
      <Link to={`${base}/dashboard`} className={own.backLink}>
        <ArrowLeftIcon size={14} aria-hidden="true" />
        Accounts Dashboard
      </Link>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>
          {data ? `${data.name} — Statement` : "Statement"}
        </h1>
      </div>

      <div className={listStyles.toolbar}>
        <PeriodFilter id="statement" state={period.state} onChange={period.setState} />
        <span className={listStyles.spacer} />
      </div>

      {isPending && <TableSkeleton label="statement" columns={[110, 140, 140, 240, 110, 110, 120]} rows={6} />}
      {isError && (
        <ErrorState
          title="Could not load the statement"
          code={asProblem(error).code}
          onRetry={() => void refetch()}
        />
      )}

      {data && (
        <>
          <div className={kpi.kpiGrid}>
            <div className={kpi.kpiCard}>
              <span className={kpi.kpiLabel}>Opening balance</span>
              <div className={own.kpiValueSmall}>
                <BalanceText value={data.opening_balance} />
              </div>
            </div>
            <div className={kpi.kpiCard}>
              <span className={kpi.kpiLabel}>Debits</span>
              <div className={own.kpiValueSmall}>{rupees(data.total_debit)}</div>
              <div className={kpi.kpiFooter}>Invoices and refunds</div>
            </div>
            <div className={kpi.kpiCard}>
              <span className={kpi.kpiLabel}>Credits</span>
              <div className={own.kpiValueSmall}>{rupees(data.total_credit)}</div>
              <div className={kpi.kpiFooter}>Payments and credit notes</div>
            </div>
            <div className={kpi.kpiCard}>
              <span className={kpi.kpiLabel}>Closing balance</span>
              <div className={own.kpiValueSmall}>
                <BalanceText value={data.closing_balance} />
              </div>
            </div>
          </div>

          <div className={listStyles.tableWrap}>
            <table className={listStyles.table} aria-label={`${data.name} statement`}>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Type</th>
                  <th scope="col">Reference</th>
                  <th scope="col">Details</th>
                  <th scope="col" className={styles.numericHead}>Debit</th>
                  <th scope="col" className={styles.numericHead}>Credit</th>
                  <th scope="col" className={styles.numericHead}>Balance</th>
                </tr>
              </thead>
              <tbody>
                <tr className={own.totalRow}>
                  <td className={styles.nowrap}>
                    {data.date_from ? longDate(data.date_from) : "—"}
                  </td>
                  <td colSpan={5}>Balance brought forward</td>
                  <td className={styles.numericCell}>
                    <BalanceText value={data.opening_balance} />
                  </td>
                </tr>
                {data.entries.length === 0 && (
                  <tr>
                    <td colSpan={7} className={listStyles.empty}>
                      Nothing in this period.
                    </td>
                  </tr>
                )}
                {data.entries.map((entry, index) => {
                  const to = link(entry);
                  const quiet = entry.amount !== null;
                  return (
                    <tr key={`${entry.kind}-${entry.reference}-${String(index)}`}>
                      <td className={styles.nowrap}>{longDate(entry.date)}</td>
                      <td className={quiet ? own.info : undefined}>{KIND_LABEL[entry.kind]}</td>
                      <td className={styles.nowrap}>
                        {to ? <Link to={to}>{entry.reference}</Link> : entry.reference}
                      </td>
                      <td className={quiet ? own.info : undefined}>
                        {entry.detail}
                        {quiet && ` — ${rupees(entry.amount)}, no change to the balance`}
                      </td>
                      <td className={styles.numericCell}>
                        {Number(entry.debit) ? rupees(entry.debit) : "—"}
                      </td>
                      <td className={styles.numericCell}>
                        {Number(entry.credit) ? rupees(entry.credit) : "—"}
                      </td>
                      <td className={styles.numericCell}>
                        <BalanceText value={entry.balance} />
                      </td>
                    </tr>
                  );
                })}
                <tr className={own.totalRow}>
                  <td colSpan={4}>Closing balance</td>
                  <td className={styles.numericCell}>{rupees(data.total_debit)}</td>
                  <td className={styles.numericCell}>{rupees(data.total_credit)}</td>
                  <td className={styles.numericCell}>
                    <BalanceText value={data.closing_balance} />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className={own.hint}>
            Dr — the customer owes you; Cr — you owe the customer. Lines in grey are for the
            record only.
          </p>
        </>
      )}
    </div>
  );
}
