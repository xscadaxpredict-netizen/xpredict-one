/**
 * Sales -> SALES ORDERS (the owner, 2026-11-28; was Confirmed Orders): every
 * sales order -- the formal order confirmation (OC) made from a sent quote --
 * in the shared list format, with a status filter, a ⋮ per row, and an order
 * opening beside the list at its own address (`sales/orders/<id>`).
 *
 * Its actions follow its status: a DRAFT is edited (its own page), confirmed
 * or deleted; a CONFIRMED one is invoiced (Create invoice, 2026-11-30 -- one
 * invoice per order) or voided; an INVOICED one opens its invoice; every order
 * is viewed and printed as a document. Paid comes with Payments Received.
 */

import { dmsAccess } from "../../../../shared/appContext";
import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import {
  PeriodFilter,
  companyOptions,
  usePeriodFilter,
} from "../../../../shared/components/PeriodFilter";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useDeleteSalesOrder, useSalesOrders } from "../hooks/useSalesOrders";
import { SalesOrderPanel } from "../components/SalesOrderPanel";
import { SalesOrderDocument } from "../components/SalesOrderDocument";
import { ConfirmOrderDialog, VoidOrderDialog } from "../components/OrderActionDialogs";
import { ORDER_STATUS_LABEL, QUOTE_TYPE_LABEL, longDate, money } from "../components/salesWords";
import type { SalesOrder, SalesOrderStatus, QuoteType } from "../api/types";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { MADE_BY, appName, listsEveryAppsOrders, useCreatedIn } from "../../../../shared/createdIn";
import styles from "./Sales.module.css";

type Filter = "all" | SalesOrderStatus | QuoteType;

const FILTERS = [
  { value: "all", label: "All sales orders" },
  { value: "DRAFT", label: "Draft" },
  { value: "CONFIRMED", label: "Confirmed" },
  { value: "INVOICED", label: "Invoiced" },
  { value: "PARTIALLY_PAID", label: "Partially paid" },
  { value: "PAID", label: "Paid" },
  { value: "VOID", label: "Void" },
  { value: "STANDARD", label: "Standard" },
  { value: "AMC", label: "AMC" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  DRAFT: "draft ",
  CONFIRMED: "confirmed ",
  INVOICED: "invoiced ",
  PARTIALLY_PAID: "partially paid ",
  PAID: "paid ",
  VOID: "void ",
  STANDARD: "standard ",
  AMC: "AMC ",
};

function readFilter(value: string | null): Filter {
  return FILTERS.find((f) => f.value === value)?.value ?? "all";
}

export function SalesOrdersScreen({
  basePath: customBasePath,
  invoicesPath,
  packagesPath,
}: {
  basePath?: string;
  /** Where invoices are made; left out (DMS), the invoice actions are not offered. */
  invoicesPath?: string;
  /** Where goods are packed; left out, Convert to package is not offered. */
  packagesPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const access = dmsAccess(membership);
  const canCreate = access.can("dms.order.create");
  const { data: orders, isPending, isError, error, refetch } = useSalesOrders();
  const query = usePageSearch((state) => state.query);
  // `?type=AMC` (old AMC links) and `?status=` open the list filtered.
  const [search] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(
    readFilter(search.get("status") ?? search.get("type")),
  );

  const { orderId } = useParams<{ orderId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = customBasePath ?? `/${membership.org_slug}/dms/sales/orders`;

  const deleteOrder = useDeleteSalesOrder();
  // INVOICING AND PACKING ARE NOT DMS'S (the owner, 2026-12-17): Open / Create
  // invoice and Convert to package are offered only by an app that says where.
  // In DMS a sales order is made, edited, confirmed and voided.
  const [viewing, setViewing] = useState<SalesOrder | null>(null);
  const [confirming, setConfirming] = useState<SalesOrder | null>(null);
  const [voiding, setVoiding] = useState<SalesOrder | null>(null);
  const [notice, setNotice] = useState<{ title: string; message: ReactNode; onConfirm?: () => void } | null>(
    null,
  );

  const period = usePeriodFilter();
  const companies = companyOptions(orders, (o) => ({ id: o.company_id, name: o.customer_name }));
  const createdIn = useCreatedIn(orders, MADE_BY.salesOrders, {
    everyApps: listsEveryAppsOrders(),
  });
  const shown = orders?.filter(
    (order) =>
      (filter === "all" || order.status === filter || order.type === filter) &&
      matches(order, query) &&
      createdIn.matches(order) &&
      period.matches(order.order_date, order.company_id, order.customer_name),
  );
  const selected = orderId ? orders?.find((order) => order.id === orderId) : undefined;

  const handleDelete = (order: SalesOrder) =>
    setNotice({
      title: "Delete draft",
      message: order.quote_no
        ? `Delete draft ${order.order_no}? Its quote ${order.quote_no} stays sent.`
        : `Delete draft ${order.order_no}?`,
      onConfirm: () =>
        deleteOrder.mutate(order.id, {
          onSuccess: () => {
            if (order.id === selected?.id) void navigate(basePath);
          },
          onError: (err) =>
            setNotice({ title: "Not deleted", message: apiErrorMessage(err, "Failed to delete.") }),
        }),
    });

  const menu = (order: SalesOrder) => (
    <RowMenu
      label={`More actions for ${order.order_no}`}
      items={[
        { label: "View document", onSelect: () => setViewing(order) },
        ...(packagesPath &&
        order.packing_status &&
        order.packing_status !== "NOT_APPLICABLE" &&
        order.packing_status !== "PACKED"
          ? [
              {
                label: "Convert to package",
                disabled: !access.can("dms.order.confirm"),
                onSelect: () =>
                  void navigate(
                    `${packagesPath}/new?order=${order.id}&back=${encodeURIComponent(pathname)}`,
                  ),
              },
            ]
          : []),
        // Edit until invoiced (the owner, 2026-12-15).
        ...(order.status === "DRAFT" || order.status === "CONFIRMED"
          ? [
              {
                label: "Edit",
                disabled: !access.can("dms.order.update"),
                onSelect: () =>
                  void navigate(`${basePath}/${order.id}/edit?back=${encodeURIComponent(pathname)}`),
              },
            ]
          : []),
        ...(order.status === "DRAFT"
          ? [
              {
                label: "Confirm",
                disabled: !access.can("dms.order.confirm"),
                onSelect: () => setConfirming(order),
              },
              {
                label: "Delete",
                danger: true,
                disabled: !access.can("dms.order.delete"),
                onSelect: () => handleDelete(order),
              },
            ]
          : []),
        ...(!invoicesPath
          ? []
          : order.invoice
          ? [
              {
                label: "Open invoice",
                disabled: !access.can("dms.invoice.view"),
                onSelect: () => void navigate(`${invoicesPath}/${order.invoice?.id ?? ""}`),
              },
            ]
          : order.status === "CONFIRMED"
            ? [
                {
                  label: "Create invoice",
                  disabled: !access.can("dms.invoice.create"),
                  // THE REVIEW PAGE (2026-11-30): nothing is saved until Create there.
                  onSelect: () =>
                    void navigate(
                      `${invoicesPath}/new?order=${order.id}&back=${encodeURIComponent(pathname)}`,
                    ),
                },
              ]
            : []),
        ...(order.status === "CONFIRMED"
          ? [
              {
                label: "Void",
                danger: true,
                disabled: !access.can("dms.order.void") || Boolean(order.invoice),
                onSelect: () => setVoiding(order),
              },
            ]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Sales Orders</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="orders-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="orders-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
        />
        {createdIn.filter}
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 sales order" : `${String(shown.length)} sales orders`}
          </span>
        )}
        <span className={listStyles.spacer} />
        {/* A DIRECT order (2026-12-02): no quote, no enquiry. An order from a quote
            is made by converting the quote. */}
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view sales orders but not create them."}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`);
          }}
        >
          + New Sales Order
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="sales orders" columns={[200, 220, 96, 120, 110, 110, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load sales orders"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every sales order. Select one to see its details, lines and history.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Sales order</th>
                    <th scope="col">Company / Contact</th>
                    <th scope="col">Type</th>
                    <th scope="col" className={styles.numericHead}>
                      Amount
                    </th>
                    <th scope="col">Date</th>
                    {createdIn.shown && <th scope="col">Created in</th>}
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((order) => {
                    const isOpen = order.id === selected?.id;
                    return (
                      <tr
                        key={order.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${order.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${order.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {order.order_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {order.quote_no ?? (order.reference_no || "Direct order")}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{order.customer_name}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {order.enquiry_no ?? "No enquiry"}
                            </span>
                          </div>
                        </td>
                        <td>{QUOTE_TYPE_LABEL[order.type]}</td>
                        <td className={styles.numericCell}>
                          <span className={styles.amount}>{money(order.amount)}</span>
                        </td>
                        <td className={styles.nowrap}>{longDate(order.order_date)}</td>
                        {createdIn.shown && (
                          <td className={styles.nowrap}>{appName(order.source_app)}</td>
                        )}
                        <td>
                          <span className={styles.status} data-status={order.status}>
                            {ORDER_STATUS_LABEL[order.status]}
                          </span>
                        </td>
                        <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
                          {menu(order)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {orders && orders.length === 0
                    ? "No sales orders yet. Convert a sent quote on Quotations to make one."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}sales orders match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}sales orders.`}
                </p>
              )}
            </div>
          )}

          {orderId && orders && !selected && (
            <p className={listStyles.missing} role="status">
              That sales order no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all sales orders
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <SalesOrderPanel
              key={selected.id}
              order={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <SalesOrderDocument order={viewing} onClose={() => setViewing(null)} />
      <ConfirmOrderDialog order={confirming} onClose={() => setConfirming(null)} />
      <VoidOrderDialog order={voiding} onClose={() => setVoiding(null)} />
      <ConfirmDialog
        open={notice !== null}
        title={notice?.title ?? ""}
        message={notice?.message ?? ""}
        intent={notice?.onConfirm ? "danger" : "primary"}
        confirmLabel={notice?.onConfirm ? "Delete" : "OK"}
        onConfirm={() => {
          notice?.onConfirm?.();
          setNotice(null);
        }}
        onCancel={() => setNotice(null)}
      />
    </div>
  );
}

/** Case-insensitive, across what somebody would type: numbers and the customer. */
function matches(order: SalesOrder, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [order.order_no, order.quote_no, order.enquiry_no, order.reference_no, order.customer_name, order.quote_title]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}
