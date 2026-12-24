/**
 * Inventory settings -> ADJUSTMENT REASONS (2026-12-22; laid out as every other list since
 * 2026-12-24): the choices the Reason box of a stock adjustment offers. What a reason DOES
 * is a guard -- "Damaged" can only take stock out, so a plus typed by mistake is refused.
 * Seven come with every organisation. An inactive one is not offered any more; adjustments
 * that used it keep it.
 */

import { useEffect, useRef, useState, type FormEvent } from "react";
import { PlusIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  RowMenu,
  TableSkeleton,
  formDialogStyles as dialog,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { usePageSearch } from "../../../stores/pageSearchStore";
import type { AdjustmentReason, ReasonDirection } from "../api/stock";
import { useCreateReason, useReasons, useUpdateReason } from "../hooks/useStock";
import styles from "../components/Inventory.module.css";

const DOES: { value: ReasonDirection; label: string; hint: string }[] = [
  { value: "DECREASE", label: "Takes stock out", hint: "Only a minus is accepted, as for damaged goods." },
  { value: "INCREASE", label: "Adds stock", hint: "Only a plus is accepted, as for goods found." },
  { value: "BOTH", label: "Adds or takes out", hint: "Either is accepted, as for a count difference." },
];

const doesLabel = (direction: ReasonDirection) => DOES.find((d) => d.value === direction)?.label;

export function AdjustmentReasonsScreen() {
  const { data, isPending, isError, error, refetch } = useReasons();
  const update = useUpdateReason();
  const query = usePageSearch((state) => state.query)
    .trim()
    .toLowerCase();
  /** The form: a new reason, or the one being edited. */
  const [form, setForm] = useState<{ reason?: AdjustmentReason } | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const shown = data?.filter((reason) => reason.name.toLowerCase().includes(query));

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Adjustment Reasons</h1>
      </div>
      <p className={styles.muted}>
        When you correct stock in Stock Adjustments, you pick one of these to say why.
      </p>

      <div className={listStyles.toolbar}>
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 reason" : `${String(shown.length)} reasons`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button type="button" className={listStyles.primaryButton} onClick={() => setForm({})}>
          <PlusIcon />
          New Reason
        </button>
      </div>

      {isPending && <TableSkeleton label="reasons" columns={[240, 200, 100, 56]} rows={5} />}
      {isError && (
        <ErrorState
          title="Could not load reasons"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {shown && (
        <div className={listStyles.tableWrap}>
          <table className={listStyles.table}>
            <caption className={listStyles.visuallyHidden}>
              The reasons a stock adjustment may give, and what each does to stock.
            </caption>
            <thead>
              <tr>
                <th scope="col">Reason</th>
                <th scope="col">What it does to stock</th>
                <th scope="col">Status</th>
                <th scope="col" className={listStyles.actions}>
                  <span className={listStyles.visuallyHidden}>Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((reason) => (
                <tr key={reason.id}>
                  <th scope="row">
                    <span className={listStyles.primary}>{reason.name}</span>
                  </th>
                  <td>{doesLabel(reason.direction)}</td>
                  <td>
                    <span className={styles.badge} data-tone={reason.is_active ? "good" : undefined}>
                      {reason.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td className={listStyles.actions}>
                    <RowMenu
                      label={`More actions for ${reason.name}`}
                      items={[
                        { label: "Edit", onSelect: () => setForm({ reason }) },
                        {
                          label: reason.is_active ? "Mark inactive" : "Mark active",
                          onSelect: () =>
                            update.mutate(
                              { id: reason.id, input: { is_active: !reason.is_active } },
                              { onError: (e) => setFailure(apiErrorMessage(e, "Not changed.")) },
                            ),
                        },
                      ]}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {shown.length === 0 && <p className={listStyles.empty}>No reason matches.</p>}
        </div>
      )}

      {form && (
        <ReasonDialog
          key={form.reason?.id ?? "new"}
          reason={form.reason}
          onClose={() => setForm(null)}
        />
      )}
      <ConfirmDialog
        open={failure !== null}
        title="Not changed"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </div>
  );
}

function ReasonDialog({ reason, onClose }: { reason?: AdjustmentReason; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const create = useCreateReason();
  const update = useUpdateReason();
  const [name, setName] = useState(reason?.name ?? "");
  const [direction, setDirection] = useState<ReasonDirection>(reason?.direction ?? "DECREASE");
  const [error, setError] = useState("");
  const pending = create.isPending || update.isPending;
  const title = reason ? "Edit Reason" : "New Reason";

  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setError("Give the reason a name.");
      return;
    }
    const input = { name: name.trim(), direction };
    const callbacks = {
      onSuccess: onClose,
      onError: (e: unknown) => setError(apiErrorMessage(e, "The reason was not saved.")),
    };
    if (reason) update.mutate({ id: reason.id, input }, callbacks);
    else create.mutate(input, callbacks);
  };

  return (
    <dialog ref={ref} className={dialog.dialog} onClose={onClose} aria-label={title}>
      <div className={dialog.header}>
        <div>
          <h2 className={dialog.title}>{title}</h2>
          <p className={dialog.description}>Offered in the Reason box of a stock adjustment.</p>
        </div>
      </div>
      <form className={dialog.form} onSubmit={submit} noValidate>
        <div className={dialog.body}>
          <div className={dialog.field}>
            <label className={dialog.label} htmlFor="reason-name">
              Name<span className={dialog.required}>*</span>
            </label>
            <input
              id="reason-name"
              className={dialog.input}
              maxLength={80}
              value={name}
              placeholder="Damaged in transit"
              onChange={(e) => {
                setName(e.target.value);
                setError("");
              }}
            />
          </div>
          <div className={dialog.field}>
            <label className={dialog.label} htmlFor="reason-does">
              What it does to stock
            </label>
            <select
              id="reason-does"
              className={dialog.select}
              value={direction}
              onChange={(e) => setDirection(e.target.value as ReasonDirection)}
            >
              {DOES.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label}
                </option>
              ))}
            </select>
            <p className={dialog.hint}>{DOES.find((d) => d.value === direction)?.hint}</p>
          </div>
          {error && (
            <p className={dialog.error} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={dialog.footer}>
          <button type="button" className={dialog.btnSecondary} onClick={onClose} disabled={pending}>
            Cancel
          </button>
          <button type="submit" className={dialog.btnPrimary} disabled={pending}>
            {pending ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
