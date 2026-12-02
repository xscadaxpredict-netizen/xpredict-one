/**
 * Sales -> QUOTATIONS, in the shared list format (the owner, 2026-11-26: Sales
 * like the Admin panel and DMS settings): every quotation of every enquiry --
 * standard and AMC -- with the type filter on the left and Create Quote on
 * the right, a ⋮ per row, and a quote opening beside the list at its own
 * address (`sales/quotations/<id>`) with Details, Items and, when an agent
 * brought the deal, Agent commission (`QuotationDetailPanel`).
 *
 * THE QUOTE'S ACTIONS FOLLOW ITS STATUS (the owner, 2026-11-28): a Draft is
 * edited; a Sent one is Converted to a sales order or Rejected; a Rejected one
 * is marked sent again. Confirmed comes only from its order.
 *
 * REVISIONS (the owner, 2026-11-30): a Sent or Rejected quote is never edited
 * -- Revise makes a new draft version ("-R1", "-R2") and keeps the old one as
 * Revised. The list shows each quote's LATEST version only; the earlier ones
 * are on the open quote's Revisions tab, and open from there.
 *
 * VALIDITY (the owner, 2026-11-30): a Sent quote shows when it expires, and
 * reads "Expired" once past -- the server's word, never stored. An expired
 * quote is not converted: Revise it. The filter finds Expired ones and those
 * expiring within 7 days, to chase.
 */

import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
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
import {
  useEnquiries,
  useQuotesWithoutEnquiry,
  useDeleteQuotation,
  useQuotationDependencies,
  useRejectQuotation,
  useReopenQuotation,
} from "../hooks/useEnquiries";
import { useConvertToSalesOrder } from "../hooks/useSalesOrders";
import { QuotationPreviewDialog } from "../components/QuotationPreviewDialog";
import { ReviseQuoteDialog } from "../components/ReviseQuoteDialog";
import { QuotationDetailPanel } from "../components/QuotationDetailPanel";
import { RecordPayoutModal, type PayoutTargetRecord } from "../components/RecordPayoutModal";
import {
  QUOTE_TYPE_LABEL,
  canEditQuote,
  quoteStatusKey,
  quoteStatusLabel,
  validityNote,
  canReviseQuote,
  isLatestVersion,
  money,
  versionsOf,
} from "../components/salesWords";
import type { Enquiry, Quotation, QuoteType } from "../api/types";
import { formatDate } from "../../shared/format/date";
import { planQuotationDelete } from "../../shared/deleteChecks";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import styles from "./Sales.module.css";
import { quoteFormPath } from "../quoteFormPath";

interface QuoteRow {
  quote: Quotation;
  /** The enquiry it was made from; null for a quote with no enquiry (2026-12-02). */
  enquiry: Enquiry | null;
}

type Filter = "all" | QuoteType | "EXPIRED" | "EXPIRING";

const FILTERS = [
  { value: "all", label: "All quotations" },
  { value: "STANDARD", label: "Standard quotes" },
  { value: "AMC", label: "AMC" },
  { value: "EXPIRED", label: "Expired" },
  { value: "EXPIRING", label: "Expiring in 7 days" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  STANDARD: "standard ",
  AMC: "AMC ",
  EXPIRED: "expired ",
  EXPIRING: "soon-expiring ",
};

/** Whether a quote is in the filter's view (type, or how soon it expires). */
function inFilter(quote: Quotation, filter: Filter): boolean {
  if (filter === "all") return true;
  if (filter === "EXPIRED") return Boolean(quote.is_expired);
  if (filter === "EXPIRING") {
    return quote.days_left !== null && quote.days_left !== undefined
      ? quote.days_left >= 0 && quote.days_left <= 7
      : false;
  }
  return quote.type === filter;
}

export function QuotationsScreen() {
  const { membership } = useShellContext();
  // Every action checks its own permission (`permissions/0029`), as the server does.
  const access = useAccess();
  const canCreate = access.can("dms.quotation.create");
  const enquiryList = useEnquiries();
  // QUOTES MADE WITH NO ENQUIRY (2026-12-02) come from their own list.
  const looseList = useQuotesWithoutEnquiry();
  const enquiries = enquiryList.data;
  const looseQuotes = looseList.data;
  const isPending = enquiryList.isPending || looseList.isPending;
  const isError = enquiryList.isError || looseList.isError;
  const error = enquiryList.error ?? looseList.error;
  const refetch = () => Promise.all([enquiryList.refetch(), looseList.refetch()]);
  // The TOPBAR's box searches this page ("Search quotations", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");

  const { quoteId } = useParams<{ quoteId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/dms/sales/quotations`;
  // The quote form is its own page; it comes back here (`back`).
  const openQuoteForm = (target: { enquiryId?: string | null; quoteId?: string }) =>
    void navigate(
      quoteFormPath({
        orgSlug: membership.org_slug,
        quoteId: target.quoteId,
        enquiryId: target.enquiryId ?? undefined,
        back: pathname,
      }),
    );

  const deleteQuote = useDeleteQuotation();
  const quotationDependencies = useQuotationDependencies();
  const rejectQuote = useRejectQuotation();
  const reopenQuote = useReopenQuotation();
  const convert = useConvertToSalesOrder();
  const ordersPath = `/${membership.org_slug}/dms/sales/orders`;

  const [viewingQuote, setViewingQuote] = useState<QuoteRow | null>(null);
  const [revising, setRevising] = useState<QuoteRow | null>(null);
  const [payingCommissionRecord, setPayingCommissionRecord] = useState<PayoutTargetRecord | null>(
    null,
  );
  const [confirmState, setConfirmState] = useState<{
    title: string;
    message: string | ReactNode;
    intent: "primary" | "danger";
    confirmLabel: string;
    onConfirm: () => void;
  } | null>(null);

  /** A failed action, with the backend's actual reason (not the generic title). */
  const showError = (title: string, err: unknown, fallback: string) => {
    setConfirmState({
      title,
      message: <span style={{ whiteSpace: "pre-line" }}>{apiErrorMessage(err, fallback)}</span>,
      intent: "primary",
      confirmLabel: "OK",
      onConfirm: () => undefined,
    });
  };

  // Every quote of every enquiry, and every quote with none, one row each,
  // newest first.
  const allQuotes: QuoteRow[] | undefined =
    enquiries && looseQuotes
      ? [
          ...enquiries.flatMap((enquiry) => enquiry.quotes.map((quote) => ({ quote, enquiry }))),
          ...looseQuotes.map((quote) => ({ quote, enquiry: null })),
        ].sort((a, b) => (b.quote.created_at ?? b.quote.date).localeCompare(a.quote.created_at ?? a.quote.date))
      : undefined;
  /*
   * `shown` is the LIST's view (filter, search); `selected` is what the URL
   * says is OPEN, looked up in the FULL list -- a search is no reason to close
   * the quote somebody is reading.
   */
  const shown = allQuotes?.filter(
    (row) =>
      // Each quote once: its latest version (2026-11-30).
      isLatestVersion(row.quote) &&
      inFilter(row.quote, filter) &&
      matches(row, query),
  );
  const selected = quoteId ? allQuotes?.find((row) => row.quote.id === quoteId) : undefined;

  const openAgentPayout = ({ quote, enquiry }: QuoteRow) => {
    setPayingCommissionRecord({
      type: "COMMISSION",
      reference_id: quote.id,
      agent_name: quote.agent_name || enquiry?.agent_name || "",
      customer_name: quote.customer_name || enquiry?.customer_name || "",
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
  };

  const handleDelete = async (enquiryId: string | null, quoteId: string) => {
    // Ask the backend what depends on this quote and say so in the dialog.
    let plan;
    try {
      plan = planQuotationDelete(await quotationDependencies.mutateAsync({ enquiryId, quoteId }));
    } catch {
      plan = null;
    }
    if (!plan) {
      setConfirmState({
        title: "Cannot check quote",
        message: "Could not check what depends on this quote. Please try again.",
        intent: "primary",
        confirmLabel: "OK",
        onConfirm: () => undefined,
      });
      return;
    }
    if (plan.blocked) {
      setConfirmState({
        title: "Cannot delete quote",
        message: plan.blocked,
        intent: "primary",
        confirmLabel: "OK",
        onConfirm: () => undefined,
      });
      return;
    }
    const confirm = plan.confirm;
    setConfirmState({
      title: "Delete Quote",
      message: <span style={{ whiteSpace: "pre-line" }}>{plan.message}</span>,
      intent: "danger",
      confirmLabel: "Delete",
      onConfirm: () =>
        deleteQuote.mutate(
          { enquiryId, quoteId, confirm },
          {
            // The open quote is gone: back to the list.
            onSuccess: () => {
              if (quoteId === selected?.quote.id) void navigate(basePath);
            },
            onError: (err) => showError("Quote not deleted", err, "Failed to delete quote."),
          },
        ),
    });
  };

  /**
   * CONVERT TO SALES ORDER (2026-11-28): a draft order copying this quote. The
   * quote stays Sent until the order is confirmed on Sales Orders.
   */
  const handleConvert = ({ quote, enquiry }: QuoteRow) => {
    setConfirmState({
      title: "Convert to sales order",
      message: enquiry
        ? `Make a draft sales order from ${quote.quote_no}? Check it, then confirm it to close ${enquiry.enquiry_no}.`
        : `Make a draft sales order from ${quote.quote_no}? Check it, then confirm it.`,
      intent: "primary",
      confirmLabel: "Convert",
      onConfirm: () =>
        convert.mutate(
          { enquiryId: enquiry?.id ?? null, quoteId: quote.id },
          {
            onSuccess: (order) => void navigate(`${ordersPath}/${order.id}`),
            onError: (err) => showError("Not converted", err, "Failed to convert the quote."),
          },
        ),
    });
  };

  const handleReject = ({ quote, enquiry }: QuoteRow) => {
    setConfirmState({
      title: "Reject quote",
      message: enquiry
        ? `Mark ${quote.quote_no} as rejected by the customer? If every quote on ${enquiry.enquiry_no} is rejected, the enquiry is lost.`
        : `Mark ${quote.quote_no} as rejected by the customer?`,
      intent: "danger",
      confirmLabel: "Reject",
      onConfirm: () =>
        rejectQuote.mutate(
          { enquiryId: enquiry?.id ?? null, quoteId: quote.id },
          { onError: (err) => showError("Not rejected", err, "Failed to reject the quote.") },
        ),
    });
  };

  const handleReopen = ({ quote, enquiry }: QuoteRow) =>
    reopenQuote.mutate(
      { enquiryId: enquiry?.id ?? null, quoteId: quote.id },
      { onError: (err) => showError("Not reopened", err, `Failed to reopen ${quote.quote_no}.`) },
    );

  /** The ⋮ of a row, and of the open quote's panel. */
  const menu = (row: QuoteRow) => {
    const { quote, enquiry } = row;
    return (
      <RowMenu
        label={`More actions for ${quote.title}`}
        items={[
          { label: "View", onSelect: () => setViewingQuote(row) },
          ...(canEditQuote(quote)
            ? [
                {
                  label: "Edit",
                  disabled: !access.can("dms.quotation.update"),
                  onSelect: () => openQuoteForm({ enquiryId: enquiry?.id, quoteId: quote.id }),
                },
              ]
            : []),
          // A sent quote is changed by revising it (2026-11-30).
          ...(canReviseQuote(quote, enquiry)
            ? [
                {
                  label: "Revise",
                  disabled: !access.can("dms.quotation.update"),
                  onSelect: () => setRevising(row),
                },
              ]
            : []),
          ...(quote.status === "SENT" && !quote.sales_order && enquiry?.status !== "CLOSED"
            ? [
                {
                  label: "Convert to sales order",
                  // An expired quote's prices no longer hold: revise it (2026-11-30).
                  disabled: !access.can("dms.order.create") || Boolean(quote.is_expired),
                  onSelect: () => handleConvert(row),
                },
                {
                  label: "Reject",
                  disabled: !access.can("dms.quotation.reject"),
                  onSelect: () => handleReject(row),
                },
              ]
            : []),
          ...(quote.sales_order
            ? [
                {
                  label: `Open sales order ${quote.sales_order.order_no}`,
                  disabled: !access.can("dms.order.view"),
                  onSelect: () => void navigate(`${ordersPath}/${quote.sales_order?.id ?? ""}`),
                },
              ]
            : []),
          ...(quote.status === "REJECTED" && enquiry?.status !== "CLOSED"
            ? [
                {
                  label: "Mark as sent",
                  disabled: !access.can("dms.quotation.send"),
                  onSelect: () => handleReopen(row),
                },
              ]
            : []),
          ...(quote.agent_name
            ? [
                {
                  label: "Agent payout",
                  disabled: !access.can("dms.commission.record_payout"),
                  onSelect: () => openAgentPayout(row),
                },
              ]
            : []),
          // An earlier version is a record: only the latest may be deleted.
          ...(isLatestVersion(quote)
            ? [
                {
                  label: "Delete",
                  danger: true,
                  disabled: !access.can("dms.quotation.delete"),
                  onSelect: () => void handleDelete(enquiry?.id ?? null, quote.id),
                },
              ]
            : []),
        ]}
        note={
          quote.is_expired && !quote.sales_order
            ? `Expired on ${formatDate(quote.valid_until)}: revise it to send fresh terms.`
            : undefined
        }
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Quotations</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="quotations-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 quotation" : `${String(shown.length)} quotations`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view quotations but not create them."}
          onClick={() => {
            if (canCreate) openQuoteForm({});
          }}
        >
          <PlusIcon />
          Create Quote
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="quotations" columns={[240, 96, 200, 120, 110, 110, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load quotations"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every quotation, standard and AMC. Select one to see its details and items.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Quotation</th>
                    <th scope="col">Type</th>
                    <th scope="col">Company / Contact</th>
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
                  {shown.map((row) => (
                    <QuoteRowView
                      key={row.quote.id}
                      row={row}
                      basePath={basePath}
                      isOpen={row.quote.id === selected?.quote.id}
                      onSelect={() => void navigate(`${basePath}/${row.quote.id}`)}
                      menu={menu(row)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {allQuotes && allQuotes.length === 0
                    ? "No quotations yet. Create one here, or from an enquiry."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}quotations match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}quotations.`}
                </p>
              )}
            </div>
          )}

          {/* An address naming a quote not in the list: a stale link, or one
              deleted since. Said, not silently dropped. */}
          {quoteId && allQuotes && !selected && (
            <p className={listStyles.missing} role="status">
              That quotation no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all quotations
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            {/* A NEW panel per quote, so one quote's tab never carries to the next. */}
            <QuotationDetailPanel
              key={selected.quote.id}
              quote={selected.quote}
              enquiry={selected.enquiry}
              menu={menu(selected)}
              versions={versionsOf(selected.quote, selected.enquiry?.quotes ?? looseQuotes ?? [])}
              basePath={basePath}
              onClose={() => void navigate(basePath)}
              onRecordPayout={() => openAgentPayout(selected)}
            />
          </div>
        )}
      </div>

      {/* ---- Dialogs (unchanged) ---- */}

      {viewingQuote && (
        <QuotationPreviewDialog
          open={true}
          onClose={() => setViewingQuote(null)}
          quotation={viewingQuote.quote}
          enquiry={viewingQuote.enquiry}
          onEdit={
            canEditQuote(viewingQuote.quote)
              ? () =>
                  openQuoteForm({
                    enquiryId: viewingQuote.enquiry?.id,
                    quoteId: viewingQuote.quote.id,
                  })
              : undefined
          }
        />
      )}

      <ReviseQuoteDialog
        target={revising}
        onClose={() => setRevising(null)}
        onRevised={(revision, enquiry) => {
          setRevising(null);
          // The new draft opens in the quote form, to change and send.
          openQuoteForm({ enquiryId: enquiry?.id, quoteId: revision.id });
        }}
      />

      <ConfirmDialog
        open={confirmState !== null}
        title={confirmState?.title || ""}
        message={confirmState?.message || ""}
        intent={confirmState?.intent || "primary"}
        confirmLabel={confirmState?.confirmLabel}
        onConfirm={() => {
          confirmState?.onConfirm();
          setConfirmState(null);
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

// ---- Row -------------------------------------------------------------------

function QuoteRowView({
  row,
  basePath,
  isOpen,
  onSelect,
  menu,
}: {
  row: QuoteRow;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const { quote, enquiry } = row;

  return (
    <tr className={listStyles.row} data-open={isOpen || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${quote.id}`}
            className={listStyles.primary}
            aria-current={isOpen ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {quote.title}
          </Link>
          <span className={`${listStyles.sub} ${styles.nowrap}`}>{quote.quote_no}</span>
        </div>
      </th>
      <td>{QUOTE_TYPE_LABEL[quote.type]}</td>
      <td>
        <div className={listStyles.stack}>
          <span>{quote.customer_name || enquiry?.customer_name}</span>
          <span className={`${listStyles.sub} ${styles.nowrap}`}>
            {quote.reference_no || enquiry?.enquiry_no || "No enquiry"}
          </span>
        </div>
      </td>
      <td className={styles.numericCell}>
        <div className={listStyles.stack}>
          <span className={styles.amount}>{money(quote.amount)}</span>
          {quote.agent_name && (
            <span className={listStyles.sub}>Agent: {quote.agent_name}</span>
          )}
        </div>
      </td>
      <td className={styles.nowrap}>{formatDate(quote.date)}</td>
      <td>
        <div className={listStyles.stack}>
          <span>
            <span className={styles.status} data-status={quoteStatusKey(quote)}>
              {quoteStatusLabel(quote)}
            </span>
          </span>
          {/* How long a sent quote holds (2026-11-30). */}
          {!quote.sales_order && validityNote(quote) && (
            <span className={`${listStyles.sub} ${styles.nowrap}`}>{validityNote(quote)}</span>
          )}
          {quote.sales_order && (
            <span className={`${listStyles.sub} ${styles.nowrap}`}>
              {quote.sales_order.order_no}
            </span>
          )}
        </div>
      </td>
      {/* Stops clicks from the ⋮ and its dialogs (portals, which React still
          bubbles) reaching the row and opening it. */}
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

// ---- Helpers ----------------------------------------------------------------

/** Case-insensitive, across what somebody would type: title, numbers, customer. */
function matches({ quote, enquiry }: QuoteRow, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    quote.title,
    quote.quote_no,
    quote.reference_no,
    quote.sales_order?.order_no,
    quote.customer_name,
    enquiry?.customer_name,
    enquiry?.enquiry_no,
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
