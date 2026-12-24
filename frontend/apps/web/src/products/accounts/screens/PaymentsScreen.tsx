import { useState } from "react";
import { dmsAccess } from "../../../shared/appContext";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import {
  PeriodFilter,
  companyOptions,
  usePeriodFilter,
} from "../../../shared/components/PeriodFilter";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { usePayments } from "../hooks/usePayments";
import {
  PaymentPanel,
  PaymentStatusBadge,
  paymentDisplayStatus,
  type PaymentDisplayStatus,
} from "../components/PaymentPanel";
import { VoidPaymentDialog } from "../components/PaymentActionDialogs";
import {
  DEPOSIT_KIND_LABEL,
  PAYMENT_MODE_LABEL,
  longDate,
  rupees,
} from "../../dms/sales/components/salesWords";
import type { PaymentReceived } from "../../dms/sales/api/types";
import styles from "../../dms/sales/screens/Sales.module.css";

type Filter = "all" | PaymentDisplayStatus;

const FILTERS = [
  { value: "all", label: "All payments" },
  { value: "PAID", label: "Paid" },
  { value: "PARTIALLY_PAID", label: "Partially paid" },
  { value: "VOID", label: "Void" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  PAID: "paid ",
  PARTIALLY_PAID: "partially paid ",
  VOID: "void ",
};

function readFilter(value: string | null): Filter {
  return FILTERS.find((f) => f.value === value)?.value ?? "all";
}

export function PaymentsScreen({
  basePath: customBasePath,
}: {
  basePath?: string;
} = {}) {
  const { membership } = useShellContext();
  const access = dmsAccess(membership);
  const { data: payments, isPending, isError, error, refetch } = usePayments();
  const query = usePageSearch((state) => state.query);
  const [search] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(readFilter(search.get("status")));

  const { paymentId } = useParams<{ paymentId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = customBasePath ?? `/${membership.org_slug}/accounts/sales/payments`;
  const canCreate = access.can("dms.invoice.create");

  const [voiding, setVoiding] = useState<PaymentReceived | null>(null);

  const period = usePeriodFilter();
  const companies = companyOptions(payments, (r) => ({ id: r.company_id, name: r.customer_name }));
  const shown = payments?.filter(
    (p) =>
      (filter === "all" || paymentDisplayStatus(p) === filter) &&
      matches(p, query) &&
      period.matches(p.payment_date, p.company_id, p.customer_name),
  );
  const selected = paymentId ? payments?.find((p) => p.id === paymentId) : undefined;

  const menu = (payment: PaymentReceived) => (
    <RowMenu
      label={`More actions for ${payment.payment_no}`}
      items={[
        { label: "View details", onSelect: () => void navigate(`${basePath}/${payment.id}`) },
        ...(payment.status === "RECORDED"
          ? [
              {
                label: "Void",
                danger: true,
                disabled: !access.can("dms.invoice.void"),
                onSelect: () => setVoiding(payment),
              },
            ]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Payments Received</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="payments-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="payments-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 payment" : `${String(shown.length)} payments`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view payments but not record them."}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`);
          }}
        >
          <PlusIcon />
          Record Payment
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="payments" columns={[180, 200, 160, 110, 110, 90, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load payments"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every payment received. Select one to see its details and allocated invoices.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Payment #</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Mode / Deposit To</th>
                    <th scope="col" className={styles.numericHead}>
                      Amount
                    </th>
                    <th scope="col">Date</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((payment) => {
                    const isOpen = payment.id === selected?.id;
                    const depositText =
                      payment.deposit_kind === "BANK" && payment.bank
                        ? `${payment.bank.bank_name} — ${payment.bank.account_no}`
                        : DEPOSIT_KIND_LABEL[payment.deposit_kind];
                    return (
                      <tr
                        key={payment.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${payment.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${payment.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {payment.payment_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {payment.reference_no || "No reference"}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{payment.customer_name || "Customer"}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {payment.allocations.map((a) => a.invoice_no).join(", ")}
                            </span>
                          </div>
                        </td>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{PAYMENT_MODE_LABEL[payment.mode]}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>{depositText}</span>
                          </div>
                        </td>
                        <td className={styles.numericCell}>
                          <span className={styles.amount}>{rupees(payment.amount)}</span>
                        </td>
                        <td className={styles.nowrap}>{longDate(payment.payment_date)}</td>
                        <td>
                          <PaymentStatusBadge payment={payment} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(payment)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {payments && payments.length === 0
                    ? "No payments recorded yet. Record one from an invoice or with Record Payment."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}payments match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}payments.`}
                </p>
              )}
            </div>
          )}

          {paymentId && payments && !selected && (
            <p className={listStyles.missing} role="status">
              That payment no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all payments
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <PaymentPanel
              key={selected.id}
              payment={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <VoidPaymentDialog payment={voiding} onClose={() => setVoiding(null)} />
    </div>
  );
}

function matches(payment: PaymentReceived, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    payment.payment_no,
    payment.customer_name,
    payment.reference_no,
    ...payment.allocations.map((a) => a.invoice_no),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}
