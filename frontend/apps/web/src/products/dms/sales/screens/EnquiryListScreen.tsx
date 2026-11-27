/**
 * Sales -> ENQUIRIES, in the shared list format (the owner, 2026-11-26: Sales
 * like the Admin panel and DMS settings): title, toolbar with the status filter
 * on the left and New Enquiry on the right, the list with a ⋮ per row, and an
 * enquiry opening beside it at its own address (`sales/enquiries/<id>`) with
 * Details, Follow-ups and Quotations (`EnquiryDetailPanel`). New Enquiry and
 * Edit are their own page (`EnquiryFormScreen`, the owner, 2026-11-27).
 *
 * Was a table of expanding rows with a row of icon buttons; what the rows
 * showed is in the panel now. Every dialog and every rule behind an action is
 * the old one, unchanged -- this is a change of layout only.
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
  useAddFollowup,
  useConfirmAmcQuote,
  useConfirmOrder,
  useDeleteQuotation,
  useQuotationDependencies,
  useEnquiries,
  useDeleteEnquiry,
  useUpdateFollowup,
  useDeleteFollowup,
} from "../hooks/useEnquiries";
import { EnquiryDetailPanel } from "../components/EnquiryDetailPanel";
import { ENQUIRY_STATUS_LABEL, money } from "../components/salesWords";
import { FollowupDialog } from "../components/FollowupDialog";
import { QuotationPreviewDialog } from "../components/QuotationPreviewDialog";
import type {
  NewFollowup,
  Enquiry,
  EnquiryStatus,
  Quotation,
  Followup,
} from "../api/types";
import { formatDate } from "../../shared/format/date";
import styles from "./Sales.module.css";
import { quoteFormPath } from "../quoteFormPath";
import { enquiryFormPath } from "../enquiryFormPath";
import { planQuotationDelete } from "../../shared/deleteChecks";
import { apiErrorMessage } from "../../shared/api/errorMessage";

type Filter = "all" | EnquiryStatus;

const FILTERS = [
  { value: "all", label: "All enquiries" },
  { value: "PENDING", label: "Pending" },
  { value: "CONFIRMED", label: "Confirmed" },
  { value: "LOST", label: "Lost" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  PENDING: "pending ",
  CONFIRMED: "confirmed ",
  LOST: "lost ",
};

export function EnquiryListScreen() {
  const { membership } = useShellContext();
  // Every action checks its own permission (`permissions/0029`), as the server does.
  const access = useAccess();
  const canCreate = access.can("dms.enquiry.create");
  const { data: enquiries, isPending, isError, error, refetch } = useEnquiries();
  // The TOPBAR's box searches this page ("Search enquiries", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");

  const { enquiryId } = useParams<{ enquiryId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/dms/sales/enquiries`;

  // ---- Dialog state --------------------------------------------------------
  // New Enquiry and Edit are a page; they come back here (`back`).
  const openEnquiryForm = (id?: string) =>
    void navigate(enquiryFormPath({ orgSlug: membership.org_slug, enquiryId: id, back: pathname }));
  const [followupEnquiryId, setFollowupEnquiryId] = useState<string | null>(null);
  const [editingFollowup, setEditingFollowup] = useState<{
    enquiryId: string;
    followup: Followup;
  } | null>(null);

  // ---- Mutations -----------------------------------------------------------
  const addFollowup = useAddFollowup();
  const updateFollowup = useUpdateFollowup();
  const deleteFollowup = useDeleteFollowup();
  const confirmOrder = useConfirmOrder();
  const confirmAmc = useConfirmAmcQuote();
  const deleteQuotation = useDeleteQuotation();
  const quotationDependencies = useQuotationDependencies();
  const deleteEnquiry = useDeleteEnquiry();

  const [viewingQuote, setViewingQuote] = useState<{
    enquiry: Enquiry;
    quote: Quotation;
  } | null>(null);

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

  // ---- Filtering -----------------------------------------------------------
  /*
   * `shown` is the LIST's view (filter, search); `selected` is what the URL
   * says is OPEN, looked up in the FULL list -- a search is no reason to close
   * the enquiry somebody is reading.
   */
  const shown = enquiries?.filter(
    (enq) => (filter === "all" || enq.status === filter) && matches(enq, query),
  );
  const selected = enquiryId ? enquiries?.find((enq) => enq.id === enquiryId) : undefined;

  // ---- Handlers ------------------------------------------------------------
  const handleDeleteEnquiry = (enquiryId: string) => {
    setConfirmState({
      title: "Delete Enquiry",
      message: "Are you sure you want to permanently delete this enquiry?",
      intent: "danger",
      confirmLabel: "Delete",
      onConfirm: () =>
        deleteEnquiry.mutate(enquiryId, {
          // The open enquiry is gone: back to the list.
          onSuccess: () => {
            if (enquiryId === selected?.id) void navigate(basePath);
          },
          onError: (err) => showError("Enquiry not deleted", err, "Failed to delete enquiry."),
        })
    });
  };

  const handleAddFollowup = (body: NewFollowup) => {
    if (!followupEnquiryId) return;
    addFollowup.mutate(
      { enquiryId: followupEnquiryId, body },
      {
        onSuccess: () => {
          setFollowupEnquiryId(null);
        },
      },
    );
  };

  const handleEditFollowupSubmit = (body: NewFollowup) => {
    if (!editingFollowup) return;
    updateFollowup.mutate(
      { enquiryId: editingFollowup.enquiryId, followupId: editingFollowup.followup.id, body },
      {
        onSuccess: () => {
          setEditingFollowup(null);
        },
      },
    );
  };

  const handleDeleteFollowup = (enquiryId: string, followupId: string) => {
    setConfirmState({
      title: "Delete Follow-up",
      message: "Are you sure you want to delete this follow-up entry?",
      intent: "danger",
      confirmLabel: "Delete",
      onConfirm: () => deleteFollowup.mutate({ enquiryId, followupId }),
    });
  };

  /**
   * ONE CONFIRM (the owner, 2026-11-26): the confirmed order takes the quote's
   * type. A Quotation or Spares quote marks the enquiry won; an AMC becomes
   * its order's AMC contract. Either way it gets an OC number.
   */
  const handleConfirmOrder = (enquiryId: string, quoteId: string) => {
    const quote = enquiries?.find((e) => e.id === enquiryId)?.quotes.find((q) => q.id === quoteId);
    const amc = quote?.type === "AMC";
    setConfirmState({
      title: amc ? "Confirm AMC" : "Confirm order",
      message: amc
        ? "Confirm this AMC? It becomes the order's active AMC, gets an OC number, and its service visits are scheduled."
        : "Confirm this order? The enquiry is marked won and the order gets an OC number.",
      intent: "primary",
      confirmLabel: "Confirm",
      onConfirm: () =>
        (amc ? confirmAmc : confirmOrder).mutate(
          { enquiryId, quoteId },
          { onError: (err) => showError("Not confirmed", err, "Failed to confirm.") },
        ),
    });
  };

  const handleDeleteQuote = async (enquiryId: string, quoteId: string) => {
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
        deleteQuotation.mutate(
          { enquiryId, quoteId, confirm },
          { onError: (err) => showError("Quote not deleted", err, "Failed to delete quote.") },
        ),
    });
  };

  const handleCreateQuote = (enquiryId: string) => {
    // The quote form is its own page; it comes back here (`back`). Every type
    // may be raised on an open enquiry -- Quotation, AMC (no site yet) or
    // Spares -- and the person picks which (the owner, 2026-11-26).
    void navigate(quoteFormPath({ orgSlug: membership.org_slug, enquiryId, back: pathname }));
  };

  const handleEditQuote = (enquiryId: string, quoteId: string) => {
    void navigate(quoteFormPath({ orgSlug: membership.org_slug, enquiryId, quoteId, back: pathname }));
  };

  const handleViewQuote = (enquiryId: string, quoteId: string) => {
    const enq = enquiries?.find(e => e.id === enquiryId);
    if (!enq) return;
    const quote = enq.quotes.find(q => q.id === quoteId);
    if (quote) {
      setViewingQuote({ enquiry: enq, quote });
    }
  };

  /** The ⋮ of a row, and of the open enquiry's panel: the same four actions. */
  const menu = (enq: Enquiry) => {
    const won = enq.status === "CONFIRMED";
    return (
      <RowMenu
        label={`More actions for ${enq.customer_name}`}
        items={[
          {
            label: "Edit",
            disabled: !access.can("dms.enquiry.update"),
            onSelect: () => openEnquiryForm(enq.id),
          },
          {
            label: "Add follow-up",
            disabled: !access.can("dms.enquiry.add_followup"),
            onSelect: () => setFollowupEnquiryId(enq.id),
          },
          // A won enquiry takes no new sales quote: a new sale is a new enquiry.
          {
            label: "Create quote",
            disabled: won || !access.can("dms.quotation.create"),
            onSelect: () => handleCreateQuote(enq.id),
          },
          {
            label: "Delete",
            danger: true,
            disabled: !access.can("dms.enquiry.delete"),
            onSelect: () => handleDeleteEnquiry(enq.id),
          },
        ]}
        note={won ? "A won enquiry takes no new quote: a new sale is a new enquiry." : undefined}
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Enquiries</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="enquiries-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 enquiry" : `${String(shown.length)} enquiries`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view enquiries but not add them."}
          onClick={() => {
            if (canCreate) openEnquiryForm();
          }}
        >
          <PlusIcon />
          New Enquiry
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="enquiries" columns={[240, 160, 200, 200, 96, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load enquiries"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Customer enquiries. Select one to see its follow-ups and quotations.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Customer</th>
                    <th scope="col">Contact</th>
                    <th scope="col">Latest follow-up</th>
                    <th scope="col">Latest quotation</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((enq) => (
                    <EnquiryRow
                      key={enq.id}
                      enquiry={enq}
                      basePath={basePath}
                      isOpen={enq.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${enq.id}`)}
                      menu={menu(enq)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {enquiries && enquiries.length === 0
                    ? "No enquiries yet. Create the first with New Enquiry."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}enquiries match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}enquiries.`}
                </p>
              )}
            </div>
          )}

          {/* An address naming an enquiry not in the list: a stale link, or
              one deleted since. Said, not silently dropped. */}
          {enquiryId && enquiries && !selected && (
            <p className={listStyles.missing} role="status">
              That enquiry no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all enquiries
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            {/* A NEW panel per enquiry, so one enquiry's tab never carries to the next. */}
            <EnquiryDetailPanel
              key={selected.id}
              enquiry={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
              onAddFollowup={() => setFollowupEnquiryId(selected.id)}
              onEditFollowup={(followup) => setEditingFollowup({ enquiryId: selected.id, followup })}
              onDeleteFollowup={(followupId) => handleDeleteFollowup(selected.id, followupId)}
              onCreateQuote={() => handleCreateQuote(selected.id)}
              onViewQuote={(quoteId) => handleViewQuote(selected.id, quoteId)}
              onEditQuote={(quoteId) => handleEditQuote(selected.id, quoteId)}
              onConfirmOrder={(quoteId) => handleConfirmOrder(selected.id, quoteId)}
              onDeleteQuote={(quoteId) => void handleDeleteQuote(selected.id, quoteId)}
            />
          </div>
        )}
      </div>

      {/* ---- Dialogs (unchanged) ---- */}

      <FollowupDialog
        open={followupEnquiryId !== null}
        onClose={() => setFollowupEnquiryId(null)}
        onSubmit={handleAddFollowup}
        isPending={addFollowup.isPending}
      />

      {editingFollowup && (
        <FollowupDialog
          open={true}
          onClose={() => setEditingFollowup(null)}
          onSubmit={handleEditFollowupSubmit}
          isPending={updateFollowup.isPending}
          initialData={editingFollowup.followup}
        />
      )}

      {viewingQuote && (
        <QuotationPreviewDialog
          open={true}
          onClose={() => setViewingQuote(null)}
          quotation={viewingQuote.quote}
          enquiry={viewingQuote.enquiry}
          onEdit={
            () => handleEditQuote(viewingQuote.enquiry.id, viewingQuote.quote.id)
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
          confirmState?.onConfirm();
          setConfirmState(null);
        }}
        onCancel={() => setConfirmState(null)}
      />
    </div>
  );
}


// ---- Row -------------------------------------------------------------------

function EnquiryRow({
  enquiry,
  basePath,
  isOpen,
  onSelect,
  menu,
}: {
  enquiry: Enquiry;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const latestFollowup = enquiry.followups[0] ?? null;
  const latestQuote = enquiry.quotes[enquiry.quotes.length - 1] ?? null;

  return (
    <tr className={listStyles.row} data-open={isOpen || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${enquiry.id}`}
            className={listStyles.primary}
            aria-current={isOpen ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {enquiry.customer_name}
          </Link>
          <span className={`${listStyles.sub} ${styles.nowrap}`}>{enquiry.enquiry_no}</span>
        </div>
      </th>
      <td>
        <div className={listStyles.stack}>
          <span>{enquiry.customer.contact_person || <span className={listStyles.none}>—</span>}</span>
          {enquiry.customer.phone && <span className={listStyles.sub}>{enquiry.customer.phone}</span>}
        </div>
      </td>
      <td>
        {latestFollowup ? (
          <div className={listStyles.stack}>
            <span>
              {latestFollowup.next_followup_date
                ? formatDate(latestFollowup.next_followup_date)
                : "No date set"}
            </span>
            {latestFollowup.remarks && (
              <span className={`${listStyles.sub} ${styles.clip}`}>{latestFollowup.remarks}</span>
            )}
          </div>
        ) : (
          <span className={listStyles.none}>None yet</span>
        )}
      </td>
      <td>
        {latestQuote ? (
          <div className={listStyles.stack}>
            <span className={styles.clip}>
              {latestQuote.title}
              {latestQuote.status === "DRAFT" && " (draft)"}
            </span>
            <span className={`${listStyles.sub} ${styles.amount}`}>{money(latestQuote.amount)}</span>
          </div>
        ) : (
          <span className={listStyles.none}>None yet</span>
        )}
      </td>
      <td>
        <span className={styles.status} data-status={enquiry.status}>
          {ENQUIRY_STATUS_LABEL[enquiry.status]}
        </span>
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

/** Case-insensitive, across what somebody would type: customer, number, contact, phone. */
function matches(enq: Enquiry, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return `${enq.customer_name} ${enq.enquiry_no} ${enq.customer.contact_person} ${enq.customer.phone}`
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
