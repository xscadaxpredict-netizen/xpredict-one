/**
 * The Admin panel -> Security & Controls -> GEOGRAPHY (the owner, 2026-12-22):
 * the organisation's own free map -- "India" > "Karnataka" > "Bangalore", or
 * "North Zone" -- to which every territory is assigned. A LABEL ONLY: records
 * are filtered by territory, never by location; the map lets people be given
 * territories by place.
 *
 * TOP-DOWN like Territory Management's tree and the position chart: the top
 * shows the organisation (never a place a territory is assigned to), then each
 * location under its parent. A box shows its name and how many territories
 * are assigned to it.
 *
 * CLICKING A BOX opens it beside the map (`LocationPanel`) at
 * `geography/<id>`; its Territories tab assigns them. NEW LOCATION and Edit
 * are their own page. `admin.geography.*` is organisation-only. The topbar's
 * box searches the map: matches are ringed and unfolded.
 */

import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, listPageStyles as listStyles } from "@xpredict/ui";

import { useAccess } from "../../../access";
import { useShellContext } from "../../../context";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import {
  buildMap,
  locationsAbove,
  territoriesWord,
  type LocationNode,
} from "../../api/geography";
import { useLocations } from "../../hooks/useGeography";
import { LocationPanel } from "./LocationPanel";
// The map draws exactly like Territory Management's tree (one set of styles).
import chartStyles from "../territories/TerritoryManagement.module.css";

export function GeographyScreen() {
  const { membership } = useShellContext();
  const { data: locations, isPending, isError, error, refetch } = useLocations();
  const query = usePageSearch((state) => state.query);
  const canCreate = useAccess().can("admin.geography.create");

  const { locationId } = useParams<{ locationId: string }>();
  const navigate = useNavigate();
  const basePath = `/${membership.org_slug}/admin/geography`;

  const map = useMemo(() => buildMap(locations ?? []), [locations]);
  const selected = locationId ? map.byId.get(locationId) : undefined;
  const [folded, setFolded] = useState<Set<string>>(() => new Set());

  // Opening a location by its address unfolds whatever hides it.
  useEffect(() => {
    if (!selected) return;
    const above = locationsAbove(selected);
    setFolded((current) =>
      above.some((id) => current.has(id))
        ? new Set([...current].filter((id) => !above.includes(id)))
        : current,
    );
  }, [selected]);

  const matches = useMemo(
    () => [...map.byId.values()].filter((node) => matchesSearch(node, query)),
    [map, query],
  );
  const forcedOpen = useMemo(() => new Set(matches.flatMap(locationsAbove)), [matches]);

  const toggle = (id: string) =>
    setFolded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const total = map.byId.size > 0 ? map.byId.size - 1 : 0;

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Geography</h1>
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
                [...map.byId.values()]
                  .filter((node) => node.children.length > 0 && !node.location.is_root)
                  .map((node) => node.location.id),
              ),
            )
          }
        >
          Collapse all
        </button>
        {locations && (
          <span className={listStyles.count} aria-live="polite">
            {query.trim()
              ? `${String(matches.length)} ${matches.length === 1 ? "match" : "matches"}`
              : total === 1
                ? "1 location"
                : `${String(total)} locations`}
          </span>
        )}
        <span className={listStyles.spacer} />
        {canCreate ? (
          <Link to={`${basePath}/new`} className={listStyles.primaryButton}>
            <PlusIcon />
            New Location
          </Link>
        ) : (
          <button
            type="button"
            className={listStyles.primaryButton}
            aria-disabled="true"
            title="You do not have permission to add locations"
          >
            <PlusIcon />
            New Location
          </button>
        )}
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && <p className={listStyles.missing}>Loading the map…</p>}
          {isError && (
            <ErrorState
              title="Could not load the map"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {map.root && (
            <div className={chartStyles.chart}>
              <section className={chartStyles.tree} aria-label="Geography tree">
                <ul>
                  <Branch
                    node={map.root}
                    selectedId={selected?.location.id}
                    folded={folded}
                    forcedOpen={forcedOpen}
                    query={query}
                    onToggle={toggle}
                    onOpen={(id) => void navigate(`${basePath}/${id}`)}
                  />
                </ul>
              </section>
            </div>
          )}
          {map.root && map.root.children.length === 0 && !query.trim() && (
            <p className={listStyles.empty}>
              No locations yet. Add the places your territories are in (a country, a state, a
              city), then assign each territory to one.
            </p>
          )}
          {query.trim() && locations && matches.length === 0 && (
            <p className={listStyles.empty}>No locations match “{query.trim()}”.</p>
          )}
          {locationId && locations && !selected && (
            <p className={listStyles.missing} role="status">
              That location is not on the map.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to the map
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <LocationPanel
              key={selected.location.id}
              node={selected}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>
    </div>
  );
}

function matchesSearch(node: LocationNode, query: string): boolean {
  const needle = query.trim().toLowerCase();
  return (
    Boolean(needle) &&
    !node.location.is_root &&
    node.location.name.toLowerCase().includes(needle)
  );
}

interface BranchProps {
  node: LocationNode;
  selectedId: string | undefined;
  folded: Set<string>;
  forcedOpen: Set<string>;
  query: string;
  onToggle: (id: string) => void;
  onOpen: (id: string) => void;
}

/** One location and, unless folded, everything under it. */
function Branch({ node, selectedId, folded, forcedOpen, query, onToggle, onOpen }: BranchProps) {
  const { location, children } = node;
  const hasChildren = children.length > 0;
  const open = hasChildren && (!folded.has(location.id) || forcedOpen.has(location.id));

  return (
    <li>
      <div className={chartStyles.node}>
        <button
          type="button"
          className={chartStyles.box}
          data-root={location.is_root ? "" : undefined}
          data-match={matchesSearch(node, query) || undefined}
          aria-current={location.id === selectedId ? "true" : undefined}
          onClick={() => onOpen(location.id)}
        >
          {location.is_root && <span className={chartStyles.meta}>Organisation</span>}
          <span className={chartStyles.boxName}>{location.name}</span>
          <span className={chartStyles.meta}>
            {location.is_root
              ? `${String(node.below)} ${node.below === 1 ? "location" : "locations"}`
              : territoriesWord(location.territory_count)}
          </span>
        </button>
        {hasChildren && (
          <button
            type="button"
            className={chartStyles.fold}
            aria-expanded={open}
            aria-label={`${open ? "Fold" : "Unfold"} ${location.name}`}
            onClick={() => onToggle(location.id)}
          >
            {open ? "−" : "+"}
          </button>
        )}
      </div>

      {open && (
        <ul>
          {children.map((child) => (
            <Branch
              key={child.location.id}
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
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}
