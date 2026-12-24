/**
 * ACCOUNTS DASHBOARD (the owner, 2026-12-16): "dashboard view, company wise -- amount
 * due, payments received, sales returns, all in one place", for a date range.
 * The server works out each company's figures for the range; picking one
 * company narrows the rows and the tiles here, so the company list stays whole.
 * A customer's row opens its statement (passbook).
 */

import { Link, useNavigate } from "react-router-dom";
import {
  BanknoteIcon,
  BoxesIcon,
  FileTextIcon,
  PercentIcon,
  ReceiptIcon,
  RotateCcwIcon,
  TicketPercentIcon,
  WalletIcon,
} from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import {
  CountBadge,
  DashboardTile,
  DashboardTiles,
  dashboardStyles,
} from "../../../shared/components/Dashboard";
import {
  PeriodFilter,
  companyOptions,
  usePeriodFilter,
} from "../../../shared/components/PeriodFilter";
import { organisationHas } from "../../../shared/otherApp";
import { rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { DashboardCustomerRow, DashboardVendorRow } from "../api/types";
import { useAccountsDashboard } from "../hooks/useAccounts";
import own from "./AccountsDashboard.module.css";

const sum = <T,>(rows: T[], pick: (row: T) => string | number) =>
  rows.reduce((total, row) => total + Number(pick(row)), 0);

/** A company's balance: what they owe (Dr) or what we owe them (Cr). */
export function BalanceText({ value }: { value: string | number }) {
  const n = Number(value);
  if (Math.abs(n) < 0.005) return <span>{rupees(0)}</span>;
  return (
    <span className={n > 0 ? own.owed : own.inFavour}>
      {rupees(Math.abs(n))} {n > 0 ? "Dr" : "Cr"}
    </span>
  );
}

export function AccountsDashboardScreen() {
  const { membership } = useShellContext();
  const base = `/${membership.org_slug}/accounts`;
  const navigate = useNavigate();
  const period = usePeriodFilter({ period: "this_fy" });
  const vendorFilter = usePeriodFilter();
  const { data, isPending, isError, error, refetch } = useAccountsDashboard({
    date_from: period.range.from,
    date_to: period.range.to,
  });

  const customerChoices = companyOptions(data?.customers, (r) => ({
    id: r.customer_id,
    name: r.name,
  }));
  const vendorChoices = companyOptions(data?.vendors, (r) => ({ id: r.vendor_id, name: r.name }));
  const pickedCustomer = period.state.company;
  const pickedVendor = vendorFilter.state.company;
  const customers: DashboardCustomerRow[] = (data?.customers ?? []).filter(
    (r) => !pickedCustomer || r.key === pickedCustomer,
  );
  const vendors: DashboardVendorRow[] = (data?.vendors ?? []).filter(
    (r) => !pickedVendor || r.key === pickedVendor,
  );
  const statementPath = (row: DashboardCustomerRow) => {
    const q = new URLSearchParams();
    if (period.range.from) q.set("from", period.range.from);
    if (period.range.to) q.set("to", period.range.to);
    const tail = q.toString();
    return `${base}/dashboard/statement/${encodeURIComponent(row.key)}${tail ? `?${tail}` : ""}`;
  };

  const returnsPending = pickedCustomer ? null : data?.receivables.returns_pending;

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Accounts Dashboard</h1>
      </div>

      <div className={listStyles.toolbar}>
        <PeriodFilter
          id="accounts-home"
          state={period.state}
          onChange={period.setState}
          companies={customerChoices}
        />
        <span className={listStyles.spacer} />
      </div>

      {isPending && <TableSkeleton label="accounts dashboard" columns={[200, 120, 120, 120]} rows={4} />}
      {isError && (
        <ErrorState
          title="Could not load the accounts dashboard"
          code={asProblem(error).code}
          onRetry={() => void refetch()}
        />
      )}

      {data && (
        <div className={dashboardStyles.body}>
          <h2 className={dashboardStyles.sectionTitle}>Receivables</h2>
          <DashboardTiles>
            <DashboardTile
              label="Invoiced"
              value={rupees(sum(customers, (r) => r.invoiced))}
              footer={`${String(sum(customers, (r) => r.invoice_count))} invoices`}
              icon={<FileTextIcon size={18} />}
              tone="blue"
              to={`${base}/sales/invoices`}
            />
            <DashboardTile
              label="Payments received"
              value={rupees(sum(customers, (r) => r.received))}
              footer="Money in, against invoices"
              icon={<WalletIcon size={18} />}
              tone="green"
              to={`${base}/sales/payments`}
            />
            <DashboardTile
              label="Amount due"
              value={rupees(sum(customers, (r) => r.due))}
              footer="Still to collect on these invoices"
              icon={<ReceiptIcon size={18} />}
              tone="amber"
              to={`${base}/sales/invoices?status=DUE`}
            />
            <DashboardTile
              label="Sales returns"
              value={rupees(sum(customers, (r) => r.returns_value))}
              footer={
                <>
                  {sum(customers, (r) => r.returns_count)} returns
                  <CountBadge count={returnsPending ?? 0} word="not yet received" />
                </>
              }
              icon={<RotateCcwIcon size={18} />}
              tone="purple"
              to={`${base}/sales/returns`}
            />
            <DashboardTile
              label="Credit notes"
              value={rupees(sum(customers, (r) => r.credit_notes))}
              footer={
                <>
                  Adjusted {rupees(sum(customers, (r) => r.credit_applied))} · Unused{" "}
                  {rupees(sum(customers, (r) => r.unused_credit))}
                </>
              }
              icon={<TicketPercentIcon size={18} />}
              tone="blue"
              to={`${base}/sales/credit-notes`}
            />
            <DashboardTile
              label="Refunded"
              value={rupees(sum(customers, (r) => r.refunded))}
              footer="Credit paid back to customers"
              icon={<BanknoteIcon size={18} />}
              tone="amber"
              to={`${base}/sales/credit-notes`}
            />
          </DashboardTiles>

          <div className={listStyles.tableWrap}>
            <table className={listStyles.table}>
              <caption className={listStyles.visuallyHidden}>
                Each customer's figures for the period. Select one to see its statement.
              </caption>
              <thead>
                <tr>
                  <th scope="col">Customer</th>
                  <th scope="col" className={styles.numericHead}>Invoiced</th>
                  <th scope="col" className={styles.numericHead}>Received</th>
                  <th scope="col" className={styles.numericHead}>Returns</th>
                  <th scope="col" className={styles.numericHead}>Credit notes</th>
                  <th scope="col" className={styles.numericHead}>Refunded</th>
                  <th scope="col" className={styles.numericHead}>Due</th>
                  <th scope="col" className={styles.numericHead}>Balance</th>
                </tr>
              </thead>
              <tbody>
                {customers.length === 0 && (
                  <tr>
                    <td colSpan={8} className={listStyles.empty}>
                      Nothing for this period.
                    </td>
                  </tr>
                )}
                {customers.map((row) => (
                  <tr
                    key={row.key}
                    className={listStyles.row}
                    onClick={() => void navigate(statementPath(row))}
                  >
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <Link
                          to={statementPath(row)}
                          className={listStyles.primary}
                          onClick={(e) => e.stopPropagation()}
                        >
                          {row.name}
                        </Link>
                        <span className={listStyles.sub}>
                          {row.invoice_count} invoices · statement
                        </span>
                      </div>
                    </th>
                    <td className={styles.numericCell}>{rupees(row.invoiced)}</td>
                    <td className={styles.numericCell}>{rupees(row.received)}</td>
                    <td className={styles.numericCell}>
                      {row.returns_count ? rupees(row.returns_value) : "—"}
                    </td>
                    <td className={styles.numericCell}>
                      <div className={listStyles.stack}>
                        <span>{Number(row.credit_notes) ? rupees(row.credit_notes) : "—"}</span>
                        {Number(row.unused_credit) > 0 && (
                          <span className={listStyles.sub}>
                            Unused {rupees(row.unused_credit)}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className={styles.numericCell}>
                      {Number(row.refunded) ? rupees(row.refunded) : "—"}
                    </td>
                    <td className={styles.numericCell}>
                      <span className={styles.amount}>{rupees(row.due)}</span>
                    </td>
                    <td className={styles.numericCell}>
                      <BalanceText value={row.balance} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={own.hint}>
            Balance: Dr — the customer owes you; Cr — you owe the customer (unused credit,
            advance).
          </p>

          <div className={listStyles.toolbar}>
            <h2 className={dashboardStyles.sectionTitle}>Payables</h2>
            <span className={listStyles.spacer} />
            <PeriodFilter
              id="accounts-home-vendors"
              state={{ ...vendorFilter.state, period: "all" }}
              onChange={(next) => vendorFilter.setState({ ...vendorFilter.state, company: next.company })}
              companies={vendorChoices}
              companyLabel="vendor"
              hidePeriod
            />
          </div>
          <DashboardTiles>
            <DashboardTile
              label="Billed"
              value={rupees(sum(vendors, (r) => r.billed))}
              footer={`${String(sum(vendors, (r) => r.bill_count))} bills`}
              icon={<FileTextIcon size={18} />}
              tone="blue"
              to={`${base}/payables/bills`}
            />
            <DashboardTile
              label="Payments made"
              value={rupees(sum(vendors, (r) => r.paid))}
              footer="Money out, against bills"
              icon={<WalletIcon size={18} />}
              tone="green"
              to={`${base}/payables/payments`}
            />
            <DashboardTile
              label="Payable due"
              value={rupees(sum(vendors, (r) => r.due))}
              footer={
                <>
                  {rupees(sum(vendors, (r) => r.overdue))} overdue ·{" "}
                  {rupees(sum(vendors, (r) => r.due_week))} due in 7 days
                </>
              }
              icon={<ReceiptIcon size={18} />}
              tone="amber"
              to={`${base}/payables/planner`}
            />
            {!pickedVendor && (
              <DashboardTile
                label="Agent commissions"
                value={rupees(data.payables.commissions_paid)}
                footer={`Paid · ${rupees(data.payables.commissions_payable)} payable now`}
                icon={<PercentIcon size={18} />}
                tone="green"
                to={`${base}/payouts/commissions`}
              />
            )}
            {/* Inventory's figure: shown here, its report is opened in that app. */}
            {!pickedVendor && organisationHas(membership, "inventory") && (
              <DashboardTile
                label="Stock value"
                value={rupees(data.stock_value ?? 0)}
                footer="In stock today, at cost price"
                icon={<BoxesIcon size={18} />}
                tone="purple"
              />
            )}
          </DashboardTiles>
          <div className={listStyles.tableWrap}>
            <table className={listStyles.table}>
              <caption className={listStyles.visuallyHidden}>
                Each vendor's figures for the period.
              </caption>
              <thead>
                <tr>
                  <th scope="col">Vendor</th>
                  <th scope="col" className={styles.numericHead}>Billed</th>
                  <th scope="col" className={styles.numericHead}>Paid</th>
                  <th scope="col" className={styles.numericHead}>Due</th>
                </tr>
              </thead>
              <tbody>
                {vendors.length === 0 && (
                  <tr>
                    <td colSpan={4} className={listStyles.empty}>
                      Nothing for this period.
                    </td>
                  </tr>
                )}
                {vendors.map((row) => (
                  <tr key={row.key}>
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <span className={listStyles.primary}>{row.name || "Unnamed"}</span>
                        <span className={listStyles.sub}>{row.bill_count} bills</span>
                      </div>
                    </th>
                    <td className={styles.numericCell}>{rupees(row.billed)}</td>
                    <td className={styles.numericCell}>{rupees(row.paid)}</td>
                    <td className={styles.numericCell}>
                      <span className={styles.amount}>{rupees(row.due)}</span>
                      {Number(row.overdue) > 0 && (
                        <div className={listStyles.sub} style={{ color: "var(--color-danger-700)" }}>
                          {rupees(row.overdue)} overdue
                        </div>
                      )}
                      {Number(row.due_week) > 0 && (
                        <div className={listStyles.sub} style={{ color: "var(--color-warning-700)" }}>
                          {rupees(row.due_week)} in 7 days
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
