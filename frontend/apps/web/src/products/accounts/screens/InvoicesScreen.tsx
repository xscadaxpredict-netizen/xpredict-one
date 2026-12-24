/**
 * Sales -> INVOICES (the owner, 2026-11-30): every tax invoice, in the shared
 * list format of Sales Orders -- a status filter, a ⋮ per row, and an invoice
 * opening beside the list at its own address (`sales/invoices/<id>`).
 *
 * NO DRAFTS: an invoice is made on the review page -- from a confirmed sales
 * order (Sales Orders -> Create invoice) or standalone (New Invoice, here) --
 * and saved numbered and final. Its only action after that is Void; every one
 * is viewed and printed as a Tax Invoice. No due dates (the owner, 2026-12-01).
 */

import { useState } from "react";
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
import { dmsAccess, isAccountsRoute } from "../../../shared/appContext";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { useInvoices } from "../hooks/useInvoices";
import { InvoicePanel, InvoiceStatusBadge } from "../components/InvoicePanel";
import { InvoiceDocument } from "../components/InvoiceDocument";
import { VoidInvoiceDialog } from "../components/InvoiceActionDialogs";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import type { Invoice } from "../../dms/sales/api/types";
import styles from "../../dms/sales/screens/Sales.module.css";

type Filter = "all" | "SENT" | "PARTIALLY_PAID" | "PAID" | "DUE" | "VOID" | "ORDER" | "STANDALONE";

const FILTERS = [
  { value: "all", label: "All invoices" },
  { value: "SENT", label: "Sent" },
  { value: "PARTIALLY_PAID", label: "Partially paid" },
  { value: "PAID", label: "Paid" },
  { value: "DUE", label: "Amount due" },
  { value: "VOID", label: "Void" },
  { value: "ORDER", label: "From a sales order" },
  { value: "STANDALONE", label: "Standalone" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  SENT: "sent ",
  PARTIALLY_PAID: "partially paid ",
  PAID: "paid ",
  DUE: "unpaid ",
  VOID: "void ",
  ORDER: "sales-order ",
  STANDALONE: "standalone ",
};

function readFilter(value: string | null): Filter {
  return FILTERS.find((f) => f.value === value)?.value ?? "all";
}

function inFilter(invoice: Invoice, filter: Filter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "ORDER":
      return invoice.sales_order_id !== null;
    case "STANDALONE":
      return invoice.sales_order_id === null;
    case "DUE":
      // Something still to collect (the Accounts dashboard's Amount due tile).
      return invoice.status === "SENT" || invoice.status === "PARTIALLY_PAID";
    default:
      return invoice.status === filter;
  }
}

export function InvoicesScreen({
  basePath: customBasePath,
  paymentsPath: customPaymentsPath,
}: {
  basePath?: string;
  paymentsPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const access = dmsAccess(membership);
  const { data: invoices, isPending, isError, error, refetch } = useInvoices();
  const query = usePageSearch((state) => state.query);
  const [search] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(readFilter(search.get("status")));

  const { invoiceId } = useParams<{ invoiceId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = customBasePath ?? `/${membership.org_slug}/accounts/sales/invoices`;
  const paymentsPath = customPaymentsPath ?? `/${membership.org_slug}/accounts/sales/payments`;
  const canCreate = access.can("dms.invoice.create");

  const [viewing, setViewing] = useState<Invoice | null>(null);
  const [voiding, setVoiding] = useState<Invoice | null>(null);

  const period = usePeriodFilter();
  const companies = companyOptions(invoices, (r) => ({ id: r.company_id, name: r.buyer_name }));
  const shown = invoices?.filter(
    (invoice) =>
      inFilter(invoice, filter) &&
      matches(invoice, query) &&
      period.matches(invoice.invoice_date, invoice.company_id, invoice.buyer_name),
  );
  const selected = invoiceId ? invoices?.find((invoice) => invoice.id === invoiceId) : undefined;

  const accountsMode = isAccountsRoute(pathname);
  const menu = (invoice: Invoice) => {
    const canPay = invoice.status === "SENT" || invoice.status === "PARTIALLY_PAID";
    const hasPayments = Number(invoice.amount_paid ?? 0) > 0;
    return (
      <RowMenu
        label={`More actions for ${invoice.invoice_no}`}
        items={[
          { label: "View / print", onSelect: () => setViewing(invoice) },
          ...(canPay
            ? [
                {
                  label: "Record payment",
                  disabled: !canCreate,
                  onSelect: () =>
                    void navigate(
                      `${paymentsPath}/new?invoice=${invoice.id}&back=${encodeURIComponent(pathname)}`,
                    ),
                },
              ]
            : []),
          ...(accountsMode && invoice.status !== "VOID"
            ? [
                // Nothing left to return once every line came back.
                ...(invoice.return_status !== "RETURNED"
                  ? [
                      {
                        label: "Create sales return",
                        onSelect: () =>
                          void navigate(
                            `/${membership.org_slug}/accounts/sales/returns/new?invoice=${invoice.id}&back=${encodeURIComponent(pathname)}`,
                          ),
                      },
                    ]
                  : []),
                {
                  label: "Create credit note",
                  onSelect: () =>
                    void navigate(
                      `/${membership.org_slug}/accounts/sales/credit-notes/new?invoice=${invoice.id}&back=${encodeURIComponent(pathname)}`,
                    ),
                },
              ]
            : []),
          ...(invoice.status === "SENT" && !hasPayments
            ? [
                {
                  label: "Void",
                  danger: true,
                  disabled: !access.can("dms.invoice.void"),
                  onSelect: () => setVoiding(invoice),
                },
              ]
            : []),
        ]}
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Invoices</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="invoices-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="invoices-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 invoice" : `${String(shown.length)} invoices`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view invoices but not create them."}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`);
          }}
        >
          <PlusIcon />
          New Invoice
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="invoices" columns={[200, 220, 120, 110, 110, 96, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load invoices"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every invoice. Select one to see its details and lines.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Invoice</th>
                    <th scope="col">Customer</th>
                    <th scope="col" className={styles.numericHead}>
                      Total
                    </th>
                    <th scope="col">Date</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((invoice) => {
                    const isOpen = invoice.id === selected?.id;
                    return (
                      <tr
                        key={invoice.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${invoice.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${invoice.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {invoice.invoice_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {invoice.order_no ?? "Standalone"}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{invoice.buyer_name}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {invoice.buyer_gstin || "Unregistered"}
                            </span>
                          </div>
                        </td>
                        <td className={styles.numericCell}>
                          <div className={listStyles.stack}>
                            <span className={styles.amount}>{rupees(invoice.total)}</span>
                            {Number(invoice.amount_paid ?? 0) > 0 &&
                              Number(invoice.balance_due ?? 0) > 0 && (
                                <span className={`${listStyles.sub} ${styles.nowrap}`}>
                                  Due {rupees(invoice.balance_due)}
                                </span>
                              )}
                          </div>
                        </td>
                        <td className={styles.nowrap}>{longDate(invoice.invoice_date)}</td>
                        <td>
                          <InvoiceStatusBadge invoice={invoice} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(invoice)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {invoices && invoices.length === 0
                    ? "No invoices yet. Create one from a confirmed sales order, or with New Invoice."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}invoices match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}invoices.`}
                </p>
              )}
            </div>
          )}

          {invoiceId && invoices && !selected && (
            <p className={listStyles.missing} role="status">
              That invoice no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all invoices
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <InvoicePanel
              key={selected.id}
              invoice={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <InvoiceDocument invoice={viewing} onClose={() => setViewing(null)} />
      <VoidInvoiceDialog invoice={voiding} onClose={() => setVoiding(null)} />
    </div>
  );
}

/** Case-insensitive, across what somebody would type: numbers, the customer, the GSTIN. */
function matches(invoice: Invoice, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [invoice.invoice_no, invoice.order_no, invoice.enquiry_no, invoice.buyer_name, invoice.buyer_gstin]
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
