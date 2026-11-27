/**
 * NEW POSITION and EDIT POSITION -- one form on its OWN PAGE (position chart
 * step 4, 2026-11-27), as on the canvas, in the big-form format
 * (`formPageStyles`): name, Reports to, description, "Share records with
 * peers"; Save / Cancel.
 *
 * EDIT IS THIS PAGE FILLED IN, and changing Reports to MOVES the position and
 * everything under it -- no separate Move, as a territory's Parent territory.
 * Reports to never offers the position itself or anything under it.
 *
 *   position-sharing/positions/new
 *   position-sharing/positions/<id>/edit
 *
 * THE SERVER DECIDES (C19): a taken name or a refused move shows on its field.
 */

import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  formPageStyles as page,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useAccess } from "../../../shell/access";
import { useShellContext } from "../../../shell/context";
import {
  buildChart,
  positionsUnder,
  type PositionChart,
  type PositionInput,
  type PositionNode,
} from "./positions";
import {
  useCreatePosition,
  useDmsPositions,
  useUpdatePosition,
} from "./usePositions";
import styles from "./Positions.module.css";

export function PositionFormScreen({ mode }: { mode: "new" | "edit" }) {
  const { membership } = useShellContext();
  const { positionId } = useParams<{ positionId: string }>();
  const {
    data: positions,
    isPending,
    isError,
    error,
    refetch,
  } = useDmsPositions();
  const chart = useMemo(() => buildChart(positions ?? []), [positions]);
  const navigate = useNavigate();

  const chartPath = `/${membership.org_slug}/dms/settings/position-sharing`;
  const editing = mode === "edit";
  const node = positionId ? chart.byId.get(positionId) : undefined;
  const backPath =
    editing && positionId ? `${chartPath}/positions/${positionId}` : chartPath;

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <Link to={backPath} className={page.back} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </Link>
          <div>
            <h1 className={page.title}>
              {editing ? "Edit Position" : "New Position"}
            </h1>
          </div>
        </div>
      </header>

      {isPending && (
        <p className={listStyles.missing}>Loading the position chart…</p>
      )}
      {isError && (
        <ErrorState
          title="Could not load the position chart"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {positions && editing && (!node || node.position.is_root) && (
        <p className={listStyles.missing} role="status">
          {node
            ? "This is the Owner position. It is not edited here."
            : "That position is not on the chart."}{" "}
          <Link to={chartPath} className={listStyles.linkButton}>
            Back to the chart
          </Link>
        </p>
      )}

      {positions &&
        chart.root &&
        (!editing || (node && !node.position.is_root)) && (
          <PositionForm
            chart={chart}
            editing={node}
            onCancel={() => void navigate(backPath)}
            onSaved={(id) => void navigate(`${chartPath}/positions/${id}`)}
          />
        )}
    </div>
  );
}

type Errors = Partial<Record<"name" | "reports_to" | "form", string>>;

function PositionForm({
  chart,
  editing,
  onCancel,
  onSaved,
}: {
  chart: PositionChart;
  editing: PositionNode | undefined;
  onCancel: () => void;
  onSaved: (positionId: string) => void;
}) {
  const allowed = useAccess().can(
    editing ? "dms.position.update" : "dms.position.create",
  );
  const create = useCreatePosition();
  const update = useUpdatePosition();
  const saving = create.isPending || update.isPending;
  const rootId = chart.root?.position.id ?? "";

  const [name, setName] = useState(editing?.position.name ?? "");
  const [description, setDescription] = useState(
    editing?.position.description ?? "",
  );
  const [sharePeers, setSharePeers] = useState(
    editing?.position.share_with_peers ?? false,
  );
  const [reportsTo, setReportsTo] = useState(
    editing?.parent?.position.id ?? rootId,
  );
  const [errors, setErrors] = useState<Errors>({});

  // Never itself or anything under it: that would cut the branch off the chart.
  const excluded = useMemo(() => {
    if (!editing) return new Set<string>();
    const under = positionsUnder(editing);
    under.add(editing.position.id);
    return under;
  }, [editing]);
  const options = [...chart.byId.values()].filter(
    (node) => !excluded.has(node.position.id),
  );

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setErrors({ name: "A position needs a name." });
      return;
    }
    const body: PositionInput = {
      name: name.trim(),
      description,
      share_with_peers: sharePeers,
      // The top is the Owner position: the server takes null for it.
      reports_to_id: reportsTo === rootId ? null : reportsTo,
    };
    const onError = (err: unknown) => {
      const problem = asProblem(err);
      if (
        problem.code === "position_name_taken" ||
        problem.code === "position_name_missing"
      ) {
        setErrors({ name: problem.detail });
      } else if (problem.code === "position_move_into_itself") {
        setErrors({ reports_to: problem.detail });
      } else {
        setErrors({
          form:
            problem.detail || "The position was not saved. Please try again.",
        });
      }
    };
    const onSuccess = (saved: { id: string }) => onSaved(saved.id);
    if (editing) {
      update.mutate(
        { positionId: editing.position.id, body },
        { onSuccess, onError },
      );
    } else {
      create.mutate(body, { onSuccess, onError });
    }
  };

  return (
    <>
      <form
        id="position-form"
        className={page.body}
        onSubmit={handleSubmit}
        noValidate
      >
        {!allowed && (
          <p className={page.notice}>
            You can view positions but not {editing ? "edit" : "add"} them.
          </p>
        )}
        {errors.form && (
          <p className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        <section className={page.card} aria-labelledby="position-card">
          <h2 id="position-card" className={page.cardTitle}>
            Position
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="position-name">
                Position name<span className={page.required}>*</span>
              </label>
              <input
                id="position-name"
                className={page.input}
                value={name}
                placeholder="e.g. Sales Manager"
                aria-invalid={errors.name ? true : undefined}
                aria-describedby={
                  errors.name ? "position-name-error" : undefined
                }
                onChange={(event) => {
                  setName(event.target.value);
                  setErrors({});
                }}
              />
              {errors.name && (
                <p id="position-name-error" className={page.fieldError}>
                  {errors.name}
                </p>
              )}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="position-reports-to">
                Reports to<span className={page.required}>*</span>
              </label>
              <select
                id="position-reports-to"
                className={page.select}
                value={reportsTo}
                aria-invalid={errors.reports_to ? true : undefined}
                aria-describedby={
                  errors.reports_to ? "position-reports-to-error" : undefined
                }
                onChange={(event) => {
                  setReportsTo(event.target.value);
                  setErrors({});
                }}
              >
                {options.map((node) => (
                  <option key={node.position.id} value={node.position.id}>
                    {node.position.is_root
                      ? `${node.position.name} (top)`
                      : node.position.name}
                  </option>
                ))}
              </select>
              {errors.reports_to && (
                <p id="position-reports-to-error" className={page.fieldError}>
                  {errors.reports_to}
                </p>
              )}
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="position-description">
                Description
              </label>
              <textarea
                id="position-description"
                className={page.textarea}
                rows={3}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={styles.peersToggle}>
                <input
                  type="checkbox"
                  checked={sharePeers}
                  onChange={(event) => setSharePeers(event.target.checked)}
                />
                <strong>Share records with peers</strong>
              </label>
            </div>
          </div>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="position-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save"}
        </button>
        <button
          type="button"
          className={page.btnSecondary}
          onClick={onCancel}
          disabled={saving}
        >
          Cancel
        </button>
      </footer>
    </>
  );
}
