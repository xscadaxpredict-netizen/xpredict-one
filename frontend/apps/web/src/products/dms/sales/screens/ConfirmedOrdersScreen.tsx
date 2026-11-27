/**
 * Sales -> CONFIRMED ORDERS, in the shared list format (the owner, 2026-11-26).
 *
 * AN ORDER IS A CONFIRMED QUOTE, and takes the quote's type: a standard order
 * or an AMC contract (2026-11-27: spares quotes became standard). Each has its
 * own OC number from the one OC series. Standard orders are the enquiries that
 * were won; AMC contracts are the confirmed AMC quotes, raised on an order.
 *
 * Toolbar: the type filter on the left. Each row's ⋮ and an order opening
 * beside the list at its own address (`sales/orders/<quoteId>`) with Details
 * and -- for a machine order -- AMC, where an AMC quote is created (the quote
 * page, its type fixed to AMC and its Reference the order's OC). Replaces the
 * AMC page, which is gone.
 *
 * AN ORDER'S REFERENCE IS THE QUOTE IT CONFIRMED (the owner, 2026-11-26): its
 * quote number, which opens the quote. No Edit order details (it edited the
 * enquiry) and no follow-ups: an order is not followed up.
 */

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

import { useAccess } from "../../../../shell/access";
import { useShellContext } from "../../../../shell/context";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useEnquiries, useUnconfirmAmcQuote, useUnconfirmOrder } from "../hooks/useEnquiries";
import { QuotationPreviewDialog } from "../components/QuotationPreviewDialog";
import { RecordPayoutModal, type PayoutTargetRecord } from "../components/RecordPayoutModal";
import { ConfirmedOrderPanel, type ConfirmedOrder } from "../components/ConfirmedOrderPanel";
import { QUOTE_TYPE_LABEL, money } from "../components/salesWords";
import type { Enquiry, Quotation, QuoteType } from "../api/types";
import { formatDate } from "../../shared/format/date";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { quoteFormPath } from "../quoteFormPath";
import styles from "./Sales.module.css";

type Filter = "all" | QuoteType;

const FILTERS = [
  { value: "all", label: "All types" },
  { value: "STANDARD", label: "Standard" },
  { value: "AMC", label: "AMC" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  STANDARD: "standard ",
  AMC: "AMC ",
};

/** Every confirmed order: each won enquiry's confirmed quote, and every confirmed AMC. */
export function confirmedOrdersOf(enquiries: readonly Enquiry[]): ConfirmedOrder[] {
  const orders: ConfirmedOrder[] = [];
  for (const enquiry of enquiries) {
    for (const quote of enquiry.quotes) {
      if (quote.type === "AMC") {
        if (quote.status === "CONFIRMED") {
          orders.push({ quote, enquiry, oc: quote.oc_number ?? "—" });
        }
      } else if (enquiry.status === "CONFIRMED" && enquiry.confirmed_quote_id === quote.id) {
        orders.push({ quote, enquiry, oc: quote.oc_number ?? enquiry.oc_number ?? "—" });
      }
    }
  }
  // Newest OC first: the numbers count up.
  return orders.sort((a, b) => b.oc.localeCompare(a.oc));
}

/** Why a machine order cannot take a new AMC quote, or null when it can. */
function amcBlockedFor(order: ConfirmedOrder): string | null {
  if (order.quote.type !== "STANDARD") return "Only a standard order takes an AMC.";
  const active = order.enquiry.quotes.find((q) => q.type === "AMC" && q.status === "CONFIRMED");
  return active
    ? `This order already has an active AMC (${active.oc_number ?? active.quote_no}). Unconfirm it first.`
    : null;
}

export function ConfirmedOrdersScreen() {
  const { membership } = useShellContext();
  // Every action checks its own permission (`permissions/0029`), as the server does.
  const access = useAccess();
  const { data: enquiries, isPending, isError, error, refetch } = useEnquiries();
  // The TOPBAR's box searches this page ("Search orders", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  // `?type=AMC` opens the list filtered (the old AMC page's address lands here).
  const [search] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(() => {
    const type = search.get("type");
    return type === "STANDARD" || type === "AMC" ? type : "all";
  });

  const { quoteId } = useParams<{ quoteId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/dms/sales/orders`;

  const unconfirmOrder = useUnconfirmOrder();
  const unconfirmAmc = useUnconfirmAmcQuote();

  const [viewingQuote, setViewingQuote] = useState<{ enquiry: Enquiry; quote: Quotation } | null>(null);
  const [payingCommissionRecord, setPayingCommissionRecord] = useState<PayoutTargetRecord | null>(null);
  const [confirmState, setConfirmState] = useState<{
    title: string;
    message: string | ReactNode;
    intent: "primary" | "danger";
    confirmLabel: string;
    onConfirm: () => void;
  } | null>(null);

  const showError = (title: string, err: unknown, fallback: string) =>
    setConfirmState({
      title,
      message: <span style={{ whiteSpace: "pre-line" }}>{apiErrorMessage(err, fallback)}</span>,
      intent: "primary",
      confirmLabel: "OK",
      onConfirm: () => undefined,
    });

  const allOrders = enquiries ? confirmedOrdersOf(enquiries) : undefined;
  const shown = allOrders?.filter(
    (order) => (filter === "all" || order.quote.type === filter) && matches(order, query),
  );
  const selected = quoteId ? allOrders?.find((order) => order.quote.id === quoteId) : undefined;

  // ---- Actions ----

  const openAmcQuote = (order: ConfirmedOrder) =>
    void navigate(
      quoteFormPath({
        orgSlug: membership.org_slug,
        enquiryId: order.enquiry.id,
        types: ["AMC"],
        back: pathname,
      }),
    );

  const openAgentPayout = ({ quote, enquiry }: ConfirmedOrder) =>
    setPayingCommissionRecord({
      type: "COMMISSION",
      reference_id: quote.id,
      agent_name: quote.agent_name || enquiry.agent_name || "",
      customer_name: enquiry.customer_name,
      deal_title: quote.title || quote.quote_no,
      amount: quote.commission_amount || 0,
      paid_amount: quote.paid_amount || 0,
      balance_amount:
        quote.balance_amount !== undefined
          ? quote.balance_amount
          : Math.max(0, (quote.commission_amount || 0) - (quote.paid_amount || 0)),
      status: quote.commission_status || "PAYABLE",
      payouts: quote.payouts,
    });

  const afterUnconfirm = (order: ConfirmedOrder) => {
    if (order.quote.id === selected?.quote.id) void navigate(basePath);
  };

  const handleUnconfirm = (order: ConfirmedOrder) => {
    if (order.quote.type !== "AMC") {
      setConfirmState({
        title: "Unconfirm order",
        message: `Unconfirm ${order.oc}? The enquiry goes back to Pending; the OC number stays with the order for when it is confirmed again.`,
        intent: "danger",
        confirmLabel: "Unconfirm",
        onConfirm: () =>
          unconfirmOrder.mutate(order.enquiry.id, {
            onSuccess: () => afterUnconfirm(order),
            onError: (err) => showError("Order not unconfirmed", err, "Failed to unconfirm order."),
          }),
      });
      return;
    }
    // An AMC: refused once a visit was carried out; upcoming visits are
    // cancelled only after a second yes (the server says how many).
    const run = (confirm: boolean) =>
      unconfirmAmc.mutate(
        { enquiryId: order.enquiry.id, quoteId: order.quote.id, confirm },
        {
          onSuccess: () => afterUnconfirm(order),
          onError: (err) => {
            const problem = asProblem(err);
            if (!confirm && problem.code === "has_dependents") {
              setConfirmState({
                title: "Cancel scheduled visits?",
                message: `${problem.detail ?? "Scheduled visits under this AMC will be cancelled."} Continue?`,
                intent: "danger",
                confirmLabel: "Unconfirm and cancel visits",
                onConfirm: () => run(true),
              });
              return;
            }
            showError("AMC not unconfirmed", err, "The AMC could not be unconfirmed.");
          },
        },
      );
    setConfirmState({
      title: "Unconfirm AMC",
      message: `${order.oc} goes back to "Quote sent" and keeps its OC number. Another AMC quote for this order can then be confirmed.`,
      intent: "danger",
      confirmLabel: "Unconfirm",
      onConfirm: () => run(false),
    });
  };

  /** The ⋮ of a row, and of the open order's panel. */
  const menu = (order: ConfirmedOrder) => {
    const isAmc = order.quote.type === "AMC";
    const amcBlocked = amcBlockedFor(order);
    return (
      <RowMenu
        label={`More actions for ${order.oc}`}
        items={[
          { label: "View quote", onSelect: () => setViewingQuote(order) },
          ...(order.quote.type === "STANDARD"
            ? [
                {
                  label: "Create AMC quote",
                  disabled: Boolean(amcBlocked) || !access.can("dms.quotation.create"),
                  onSelect: () => openAmcQuote(order),
                },
              ]
            : []),
          ...(order.quote.agent_name
            ? [
                {
                  label: "Agent payout",
                  disabled: !access.can("dms.commission.record_payout"),
                  onSelect: () => openAgentPayout(order),
                },
              ]
            : []),
          {
            label: isAmc ? "Unconfirm AMC" : "Unconfirm",
            danger: true,
            disabled: !access.can("dms.order.unconfirm"),
            onSelect: () => handleUnconfirm(order),
          },
        ]}
        note={order.quote.type === "STANDARD" && amcBlocked ? amcBlocked : undefined}
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Confirmed Orders</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="orders-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 order" : `${String(shown.length)} orders`}
          </span>
        )}
        <span className={listStyles.spacer} />
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="orders" columns={[200, 96, 200, 200, 120, 110, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load orders"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Confirmed orders: standard and AMC. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">OC number</th>
                    <th scope="col">Type</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Reference</th>
                    <th scope="col" className={styles.numericHead}>
                      Amount
                    </th>
                    <th scope="col">Quote date</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((order) => {
                    const isOpen = order.quote.id === selected?.quote.id;
                    return (
                      <tr
                        key={order.quote.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${order.quote.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${order.quote.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {order.oc}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.clip}`}>{order.quote.title}</span>
                          </div>
                        </th>
                        <td>{QUOTE_TYPE_LABEL[order.quote.type]}</td>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{order.enquiry.customer_name}</span>
                            {order.enquiry.customer.contact_person && (
                              <span className={listStyles.sub}>{order.enquiry.customer.contact_person}</span>
                            )}
                          </div>
                        </td>
                        {/* The reference is the quote the order confirmed. */}
                        <td className={styles.nowrap}>{order.quote.quote_no}</td>
                        <td className={styles.numericCell}>
                          <span className={styles.amount}>{money(order.quote.amount)}</span>
                        </td>
                        <td className={styles.nowrap}>{formatDate(order.quote.date)}</td>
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
                  {allOrders && allOrders.length === 0
                    ? "No confirmed orders yet. Confirm a quote on Quotations or Enquiries."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}orders match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}orders.`}
                </p>
              )}
            </div>
          )}

          {quoteId && allOrders && !selected && (
            <p className={listStyles.missing} role="status">
              That order is no longer confirmed.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all orders
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <ConfirmedOrderPanel
              key={selected.quote.id}
              order={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
              onCreateAmcQuote={() => openAmcQuote(selected)}
              onViewQuote={(quote) => setViewingQuote({ enquiry: selected.enquiry, quote })}
              amcBlocked={amcBlockedFor(selected)}
            />
          </div>
        )}
      </div>

      {/* ---- Dialogs (the old ones, unchanged) ---- */}

      {viewingQuote && (
        <QuotationPreviewDialog
          open={true}
          onClose={() => setViewingQuote(null)}
          quotation={viewingQuote.quote}
          enquiry={viewingQuote.enquiry}
          onEdit={() =>
            // The quote form is its own page; it comes back here (`back`).
            void navigate(
              quoteFormPath({
                orgSlug: membership.org_slug,
                enquiryId: viewingQuote.enquiry.id,
                quoteId: viewingQuote.quote.id,
                back: pathname,
              }),
            )
          }
        />
      )}

      <ConfirmDialog
        open={confirmState !== null}
        title={confirmState?.title || ""}
        message={confirmState?.message || ""}
        intent={confirmState?.intent || "primary"}
        confirmLabel={confirmState?.confirmLabel}
        onConfirm={() => {
          const next = confirmState;
          setConfirmState(null);
          next?.onConfirm();
        }}
        onCancel={() => setConfirmState(null)}
      />

      <RecordPayoutModal
        open={payingCommissionRecord !== null}
        onClose={() => setPayingCommissionRecord(null)}
        record={payingCommissionRecord}
        onSuccess={() => void refetch()}
      />
    </div>
  );
}

/** Case-insensitive, across what somebody would type: OC, reference, customer, quote. */
function matches({ quote, enquiry, oc }: ConfirmedOrder, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [oc, quote.reference_no, quote.title, quote.quote_no, enquiry.customer_name, enquiry.enquiry_no]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}
