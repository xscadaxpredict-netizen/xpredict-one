/**
 * Accounts -> Payables -> PAYMENTS MADE (the owner, 2026-12-15): every payment
 * to a vendor, in the Payments Received list's format -- a status filter, a ⋮
 * per row, a payment opening beside the list at `payables/payments/<id>`.
 * Recorded once and final; its one action after that is Void, which puts its
 * bills back to Open / Partially paid.
 */

import { useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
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
import { PAYMENT_MODE_LABEL, longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { PaymentMade } from "../api/types";
import { PaymentMadePanel, PaymentMadeStatusBadge } from "../components/PaymentMadePanel";
import { VoidReasonDialog } from "../components/VoidReasonDialog";
import { usePaymentsMade, useVoidPaymentMade } from "../hooks/useAccounts";

type Filter = "all" | PaymentMade["status"];

const FILTERS = [
  { value: "all", label: "All payments" },
  { value: "RECORDED", label: "Recorded" },
  { value: "VOID", label: "Void" },
] as const;

function readFilter(value: string | null): Filter {
  return FILTERS.find((f) => f.value === value)?.value ?? "all";
}

export function PaymentsMadeScreen() {
  const { membership } = useShellContext();
  const { data: payments, isPending, isError, error, refetch } = usePaymentsMade();
  const voidIt = useVoidPaymentMade();
  const query = usePageSearch((state) => state.query);
  const [search] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(readFilter(search.get("status")));

  const { paymentId } = useParams<{ paymentId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/accounts/payables/payments`;
  const [voiding, setVoiding] = useState<PaymentMade | null>(null);

  const period = usePeriodFilter();
  const companies = companyOptions(payments, (r) => ({ id: r.vendor_id, name: r.vendor_name }));
  const shown = payments?.filter(
    (p) =>
      (filter === "all" || p.status === filter) &&
      matches(p, query) &&
      period.matches(p.payment_date, p.vendor_id, p.vendor_name),
  );
  const selected = paymentId ? payments?.find((p) => p.id === paymentId) : undefined;

  const menu = (payment: PaymentMade) => (
    <RowMenu
      label={`More actions for ${payment.payment_no}`}
      items={[
        { label: "View details", onSelect: () => void navigate(`${basePath}/${payment.id}`) },
        ...(payment.status === "RECORDED"
          ? [{ label: "Void", danger: true, onSelect: () => setVoiding(payment) }]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Payments Made</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="payments-made-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="payments-made-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
          companyLabel="vendor"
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
          onClick={() => void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`)}
        >
          <PlusIcon />
          Record Payment
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="payments" columns={[200, 220, 120, 110, 110, 56]} rows={5} />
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
                  Every payment made to a vendor. Select one to see the bills it paid.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Payment</th>
                    <th scope="col">Vendor</th>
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
                              {payment.allocations.map((a) => a.bill_no).join(", ")}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{payment.vendor_name}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {PAYMENT_MODE_LABEL[payment.mode]}
                              {payment.reference_no ? ` · ${payment.reference_no}` : ""}
                            </span>
                          </div>
                        </td>
                        <td className={styles.numericCell}>
                          <span className={styles.amount}>{rupees(payment.amount)}</span>
                        </td>
                        <td className={styles.nowrap}>{longDate(payment.payment_date)}</td>
                        <td>
                          <PaymentMadeStatusBadge payment={payment} />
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
                    ? "No payments made yet. Record one against a vendor's open bills."
                    : query.trim()
                      ? `No payments match “${query.trim()}”.`
                      : "No payments."}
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
            <PaymentMadePanel
              key={selected.id}
              payment={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <VoidReasonDialog
        recordNo={voiding?.payment_no ?? null}
        noun="payment"
        description="The payment stays on record with its number, marked Void. Every bill it paid goes back to Open or Partially paid."
        pending={voidIt.isPending}
        onVoid={(reason, callbacks) =>
          voiding && voidIt.mutate({ paymentId: voiding.id, reason }, callbacks)
        }
        onClose={() => setVoiding(null)}
      />
    </div>
  );
}

function matches(payment: PaymentMade, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    payment.payment_no,
    payment.vendor_name,
    payment.reference_no,
    ...payment.allocations.flatMap((a) => [a.bill_no, a.vendor_bill_no]),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}
