/**
 * The Admin panel -> Security & Controls -> POSITION (the owner, 2026-12-17;
 * it was DMS settings' Position tab from 2026-11-27): the organisation's ONE
 * reporting chart, which every app but the Admin panel places its people on.
 * TOP-DOWN like Territory Management's tree -- the organisation's box on top FOR THE PICTURE ONLY,
 * then the OWNER position (held by the owner, above everybody), then each
 * position under the one it reports to. A box shows its name, how many hold
 * it, and "Shares with peers" when that is on.
 *
 * CLICKING A BOX opens it beside the chart (`PositionPanel`) at
 * `positions/<id>`. NEW POSITION and Edit are their own page.
 *
 * `admin.position.*` IS ORGANISATION-ONLY: nobody at a territory reaches this.
 * The topbar's box searches the chart: matches are ringed and unfolded.
 */

import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, listPageStyles as listStyles } from "@xpredict/ui";

import { useAccess } from "../../../access";
import { useShellContext } from "../../../context";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import {
  buildChart,
  peopleWord,
  positionsAbove,
  type PositionNode,
} from "../../api/positions";
import { usePositions } from "../../hooks/usePositions";
import { PositionPanel } from "./PositionPanel";
// The chart draws exactly like Territory Management's (one set of styles).
import chartStyles from "../territories/TerritoryManagement.module.css";
import styles from "./Positions.module.css";

export function PositionScreen() {
  const { membership } = useShellContext();
  const {
    data: positions,
    isPending,
    isError,
    error,
    refetch,
  } = usePositions();
  const query = usePageSearch((state) => state.query);
  const canCreate = useAccess().can("admin.position.create");

  const { positionId } = useParams<{ positionId: string }>();
  const navigate = useNavigate();
  const basePath = `/${membership.org_slug}/admin/positions`;

  const chart = useMemo(() => buildChart(positions ?? []), [positions]);
  const selected = positionId ? chart.byId.get(positionId) : undefined;
  const [folded, setFolded] = useState<Set<string>>(() => new Set());

  // Opening a position by its address unfolds whatever hides it.
  useEffect(() => {
    if (!selected) return;
    const above = positionsAbove(selected);
    setFolded((current) =>
      above.some((id) => current.has(id))
        ? new Set([...current].filter((id) => !above.includes(id)))
        : current,
    );
  }, [selected]);

  const matches = useMemo(
    () => [...chart.byId.values()].filter((node) => matchesSearch(node, query)),
    [chart, query],
  );
  const forcedOpen = useMemo(
    () => new Set(matches.flatMap(positionsAbove)),
    [matches],
  );

  const toggle = (id: string) =>
    setFolded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const total = chart.byId.size > 0 ? chart.byId.size - 1 : 0;

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Position</h1>
      </div>
      <div className={listStyles.toolbar}>
        <button
          type="button"
          className={chartStyles.toolButton}
          onClick={() => setFolded(new Set())}
        >
          Expand all
        </button>
        <button
          type="button"
          className={chartStyles.toolButton}
          onClick={() =>
            setFolded(
              new Set(
                [...chart.byId.values()]
                  .filter(
                    (node) =>
                      node.children.length > 0 && !node.position.is_root,
                  )
                  .map((node) => node.position.id),
              ),
            )
          }
        >
          Collapse all
        </button>
        {positions && (
          <span className={listStyles.count} aria-live="polite">
            {query.trim()
              ? `${String(matches.length)} ${matches.length === 1 ? "match" : "matches"}`
              : total === 1
                ? "1 position"
                : `${String(total)} positions`}
          </span>
        )}
        <span className={listStyles.spacer} />
        {canCreate ? (
          <Link
            to={`${basePath}/new`}
            className={listStyles.primaryButton}
          >
            <PlusIcon />
            New Position
          </Link>
        ) : (
          <button
            type="button"
            className={listStyles.primaryButton}
            aria-disabled="true"
            title="You do not have permission to add positions"
          >
            <PlusIcon />
            New Position
          </button>
        )}
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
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

          {chart.root && (
            <div className={chartStyles.chart}>
              <section
                className={chartStyles.tree}
                aria-label="Position chart"
              >
                <ul>
                  {/*
                   * THE ORGANISATION, ON TOP, FOR THE PICTURE ONLY (the owner,
                   * 2026-11-27): the Owner position hangs under it. It is not a
                   * position -- nothing opens, nobody holds it, nothing reports
                   * to it but the Owner.
                   */}
                  <li>
                    <div className={chartStyles.node}>
                      <div
                        className={`${chartStyles.box} ${styles.orgBox}`}
                        data-root=""
                        aria-label={`${membership.org_name}, the organisation`}
                      >
                        <span className={chartStyles.boxName}>
                          {membership.org_name}
                        </span>
                        <span className={chartStyles.meta}>Organisation</span>
                      </div>
                    </div>
                    <ul>
                      <Branch
                        node={chart.root}
                        selectedId={selected?.position.id}
                        folded={folded}
                        forcedOpen={forcedOpen}
                        query={query}
                        onToggle={toggle}
                        onOpen={(id) =>
                          void navigate(`${basePath}/${id}`)
                        }
                      />
                    </ul>
                  </li>
                </ul>
              </section>
            </div>
          )}
          {query.trim() && positions && matches.length === 0 && (
            <p className={listStyles.empty}>
              No positions match “{query.trim()}”.
            </p>
          )}
          {positionId && positions && !selected && (
            <p className={listStyles.missing} role="status">
              That position is not on the chart.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to the chart
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <PositionPanel
              key={selected.position.id}
              node={selected}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function matchesSearch(node: PositionNode, query: string): boolean {
  const needle = query.trim().toLowerCase();
  return (
    Boolean(needle) &&
    !node.position.is_root &&
    node.position.name.toLowerCase().includes(needle)
  );
}

interface BranchProps {
  node: PositionNode;
  selectedId: string | undefined;
  folded: Set<string>;
  forcedOpen: Set<string>;
  query: string;
  onToggle: (id: string) => void;
  onOpen: (id: string) => void;
}

/** One position and, unless folded, everything reporting to it. */
function Branch({
  node,
  selectedId,
  folded,
  forcedOpen,
  query,
  onToggle,
  onOpen,
}: BranchProps) {
  const { position, children } = node;
  const hasChildren = children.length > 0;
  const open =
    hasChildren && (!folded.has(position.id) || forcedOpen.has(position.id));

  return (
    <li>
      <div className={chartStyles.node}>
        <button
          type="button"
          className={chartStyles.box}
          data-match={matchesSearch(node, query) || undefined}
          aria-current={position.id === selectedId ? "true" : undefined}
          onClick={() => onOpen(position.id)}
        >
          <span className={chartStyles.boxName}>{position.name}</span>
          <span className={chartStyles.meta}>
            {peopleWord(position.people_count)}
          </span>
          {position.share_with_peers && (
            <span className={styles.peersTag}>Shares with peers</span>
          )}
        </button>
        {hasChildren && (
          <button
            type="button"
            className={chartStyles.fold}
            aria-expanded={open}
            aria-label={`${open ? "Fold" : "Unfold"} ${position.name}`}
            onClick={() => onToggle(position.id)}
          >
            {open ? "−" : "+"}
          </button>
        )}
      </div>

      {open && (
        <ul>
          {children.map((child) => (
            <Branch
              key={child.position.id}
              node={child}
              selectedId={selectedId}
              folded={folded}
              forcedOpen={forcedOpen}
              query={query}
              onToggle={onToggle}
              onOpen={onOpen}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

function PlusIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 16 16"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M8 3v10M3 8h10"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
    </svg>
  );
}
