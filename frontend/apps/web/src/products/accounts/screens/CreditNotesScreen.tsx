import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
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
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { CreditNote, CreditNoteStatus } from "../api/types";
import { ApplyCreditDialog } from "../components/ApplyCreditDialog";
import { CreditNotePanel, CreditNoteStatusBadge } from "../components/CreditNotePanel";
import { RefundCreditDialog } from "../components/RefundCreditDialog";
import { VoidReasonDialog } from "../components/VoidReasonDialog";
import { useCreditNotes, useVoidCreditNote } from "../hooks/useAccounts";

type Filter = "all" | CreditNoteStatus;

const FILTERS = [
  { value: "all", label: "All credit notes" },
  { value: "OPEN", label: "Open" },
  { value: "CLOSED", label: "Closed" },
  { value: "VOID", label: "Void" },
] as const;

export function CreditNotesScreen() {
  const { membership } = useShellContext();
  const { data: notes, isPending, isError, error, refetch } = useCreditNotes();
  const voidNote = useVoidCreditNote();

  const [filter, setFilter] = useState<Filter>("all");
  const [applying, setApplying] = useState<CreditNote | null>(null);
  const [refunding, setRefunding] = useState<CreditNote | null>(null);
  const [voiding, setVoiding] = useState<CreditNote | null>(null);

  const query = usePageSearch((state) => state.query);
  const { creditNoteId } = useParams<{ creditNoteId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/accounts/sales/credit-notes`;

  const needle = query.trim().toLowerCase();
  const period = usePeriodFilter();
  const companies = companyOptions(notes, (r) => ({ id: r.customer_id, name: r.buyer_name }));
  const shown = notes?.filter((cn) => {
    if (filter !== "all" && cn.status !== filter) return false;
    if (!period.matches(cn.credit_date, cn.customer_id, cn.buyer_name)) return false;
    if (!needle) return true;
    return [cn.credit_note_no, cn.buyer_name, cn.invoice_no, cn.return_no, cn.reason]
      .join(" ")
      .toLowerCase()
      .includes(needle);
  });
  const selected = creditNoteId ? notes?.find((cn) => cn.id === creditNoteId) : undefined;

  const menu = (cn: CreditNote) => {
    const canUse = cn.status === "OPEN" && Number(cn.balance_remaining) > 0;
    const canVoid = cn.status === "OPEN" && Number(cn.credits_used) === 0;
    return (
      <RowMenu
        label={`More actions for ${cn.credit_note_no}`}
        items={[
          // Always something to open (2026-12-16): a closed or void note has no
          // other action, and its menu opened empty.
          { label: "View details", onSelect: () => void navigate(`${basePath}/${cn.id}`) },
          ...(canUse
            ? [
                { label: "Adjust against invoice", onSelect: () => setApplying(cn) },
                { label: "Refund to customer", onSelect: () => setRefunding(cn) },
              ]
            : []),
          ...(canVoid
            ? [
                {
                  label: "Void",
                  danger: true,
                  onSelect: () => setVoiding(cn),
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
        <h1 className={listStyles.title}>Credit Notes</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="credit-notes-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="credit-notes-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 credit note" : `${String(shown.length)} credit notes`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          onClick={() => void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`)}
        >
          <PlusIcon />
          New Credit Note
        </button>
      </div>


      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton
              label="credit notes"
              columns={[140, 200, 140, 110, 110, 110, 56]}
              rows={5}
            />
          )}

          {isError && (
            <ErrorState
              title="Could not load credit notes"
              code={asProblem(error).code}
              onRetry={() => void refetch()}
            />
          )}

          {shown && shown.length === 0 && (
            <p className={listStyles.empty}>
              {notes?.length === 0
                ? "No credit notes yet."
                : "No credit notes match the current filter."}
            </p>
          )}

          {shown && shown.length > 0 && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every credit note. Select one to see its details, items, and credits used.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Credit Note</th>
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
                  {shown.map((cn) => {
                    const isOpen = cn.id === selected?.id;
                    return (
                      <tr
                        key={cn.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${cn.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${cn.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(e) => e.stopPropagation()}
                            >
                              {cn.credit_note_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {cn.invoice_no || cn.return_no || "Standalone"}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{cn.buyer_name}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {cn.buyer_gstin || "Unregistered"}
                            </span>
                          </div>
                        </td>
                        <td className={styles.numericCell}>
                          <div className={listStyles.stack}>
                            <span className={styles.amount}>{rupees(cn.total)}</span>
                            {Number(cn.balance_remaining) > 0 &&
                              Number(cn.credits_used) > 0 && (
                                <span className={`${listStyles.sub} ${styles.nowrap}`}>
                                  Left {rupees(cn.balance_remaining)}
                                </span>
                              )}
                          </div>
                        </td>
                        <td className={styles.nowrap}>{longDate(cn.credit_date)}</td>
                        <td>
                          <CreditNoteStatusBadge creditNote={cn} />
                        </td>
                        <td className={listStyles.actions} onClick={(e) => e.stopPropagation()}>
                          {menu(cn)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {creditNoteId && !isPending && notes && !selected && (
            <p className={listStyles.missing} role="status">
              That credit note does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to credit notes
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <CreditNotePanel
            creditNote={selected}
            menu={menu(selected)}
            onClose={() => void navigate(basePath)}
            onAdjust={() => setApplying(selected)}
            onRefund={() => setRefunding(selected)}
          />
        )}
      </div>

      <ApplyCreditDialog creditNote={applying} onClose={() => setApplying(null)} />
      <RefundCreditDialog creditNote={refunding} onClose={() => setRefunding(null)} />
      <VoidReasonDialog
        recordNo={voiding?.credit_note_no ?? null}
        noun="credit note"
        description="The credit note stays on record with its number, marked Void, and can no longer be applied or refunded."
        pending={voidNote.isPending}
        onVoid={(reason, callbacks) =>
          voiding && voidNote.mutate({ creditNoteId: voiding.id, reason }, callbacks)
        }
        onClose={() => setVoiding(null)}
      />
    </div>
  );
}
