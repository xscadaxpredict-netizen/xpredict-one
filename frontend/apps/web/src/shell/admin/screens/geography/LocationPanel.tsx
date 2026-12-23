/**
 * A location opened beside the map (the geography tree, 2026-12-22): the
 * shared side panel (`recordPanelStyles`) -- badge, name, where it sits, the
 * ⋮ -- and two tabs:
 *
 *   Basic Info   where it sits, territories assigned, locations under it
 *   Territories  the territories assigned AT it, and + Assign territories
 *
 * THE ⋮: Edit (its own page) and Delete. Delete is greyed while locations sit
 * under it or territories are assigned to it; the server refuses those too,
 * and its words show here. The top shows the organisation: nothing to edit,
 * and no territory is assigned to it.
 *
 * ONE LOCATION PER TERRITORY (the owner, 2026-12-22): assigning a territory
 * that sits elsewhere MOVES it here; there is no "remove" -- a territory's
 * location is only ever moved.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  DetailPanel,
  ErrorState,
  RowMenu,
  recordPanelStyles as panel,
} from "@xpredict/ui";

import { useAccess } from "../../../access";
import { useShellContext } from "../../../context";
import { territoriesWord, type LocationNode } from "../../api/geography";
import { useDeleteLocation, useLocationTerritories } from "../../hooks/useGeography";
import factStyles from "../positions/Positions.module.css";
import peopleStyles from "../territories/TerritoryPeople.module.css";
import { AssignTerritoriesDialog } from "./AssignTerritoriesDialog";

type Tab = "info" | "territories";

const KIND_WORD: Record<string, string> = {
  organisation: "Organisation",
  dealer: "Dealer",
  branch: "Branch",
  warehouse: "Warehouse",
};

export function LocationPanel({ node, onClose }: { node: LocationNode; onClose: () => void }) {
  const { location } = node;
  const [tab, setTab] = useState<Tab>(location.is_root ? "info" : "territories");
  const [failure, setFailure] = useState<string | null>(null);

  const where = location.is_root
    ? "Top of the map"
    : `In ${node.parent?.location.name ?? "—"}`;

  return (
    <DetailPanel
      label={location.name}
      onClose={onClose}
      header={
        <>
          <span className={panel.badge} aria-hidden="true">
            {initialsOf(location.name)}
          </span>
          <div className={panel.heading}>
            <h2 className={panel.name}>{location.name}</h2>
            <p className={panel.description}>{where}</p>
          </div>
          <LocationActions node={node} onFailure={setFailure} />
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${location.name} details`}>
        <button
          type="button"
          role="tab"
          id="location-tab-info"
          aria-selected={tab === "info"}
          aria-controls="location-panel"
          className={panel.tab}
          onClick={() => setTab("info")}
        >
          Basic Info
        </button>
        {!location.is_root && (
          <button
            type="button"
            role="tab"
            id="location-tab-territories"
            aria-selected={tab === "territories"}
            aria-controls="location-panel"
            className={panel.tab}
            onClick={() => setTab("territories")}
          >
            Territories ({String(location.territory_count)})
          </button>
        )}
      </div>

      <div
        role="tabpanel"
        id="location-panel"
        aria-labelledby={tab === "info" ? "location-tab-info" : "location-tab-territories"}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {failure && (
            <p className={factStyles.error} role="alert">
              {failure}
            </p>
          )}
          {tab === "territories" && !location.is_root ? (
            <TerritoriesTab node={node} />
          ) : (
            <BasicInfo node={node} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function BasicInfo({ node }: { node: LocationNode }) {
  const { location } = node;
  return (
    <dl className={factStyles.facts}>
      {!location.is_root && (
        <div>
          <dt>In</dt>
          <dd>{node.parent?.location.name ?? "—"}</dd>
        </div>
      )}
      {!location.is_root && (
        <div>
          <dt>Territories assigned</dt>
          <dd>{territoriesWord(location.territory_count)}</dd>
        </div>
      )}
      <div>
        <dt>Locations under it</dt>
        <dd>{String(node.below)}</dd>
      </div>
      {location.is_root && (
        <div>
          <dt>About the map</dt>
          <dd>
            Every territory is assigned to one location. It is a label: records are filtered by
            territory, and the map lets territories be picked by place.
          </dd>
        </div>
      )}
    </dl>
  );
}

function TerritoriesTab({ node }: { node: LocationNode }) {
  const { location } = node;
  const canAssign = useAccess().can("admin.geography.assign_territories");
  const [assigning, setAssigning] = useState(false);
  const { data: territories, isPending, isError, error, refetch } = useLocationTerritories(
    location.id,
  );

  return (
    <div className={peopleStyles.tab}>
      <div className={peopleStyles.toolbar}>
        <span className={peopleStyles.caption}>{territoriesWord(location.territory_count)}</span>
        <button
          type="button"
          className={peopleStyles.assign}
          aria-disabled={canAssign ? undefined : "true"}
          title={canAssign ? undefined : "Your role lets you see the map, not assign territories"}
          onClick={() => canAssign && setAssigning(true)}
        >
          + Assign territories
        </button>
      </div>

      {isPending && <p className={peopleStyles.caption}>Loading territories…</p>}
      {isError && (
        <ErrorState
          title="Could not load the territories here"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {territories &&
        (territories.length === 0 ? (
          <p className={peopleStyles.empty}>No territory is assigned to {location.name} yet.</p>
        ) : (
          <ul className={peopleStyles.list} aria-label={`Territories in ${location.name}`}>
            {territories.map((territory) => (
              <li key={territory.id} className={peopleStyles.row}>
                <span className={peopleStyles.badge} aria-hidden="true">
                  {initialsOf(territory.name)}
                </span>
                <span className={peopleStyles.text}>
                  <span className={peopleStyles.name}>{territory.name}</span>
                  <span className={peopleStyles.sub}>
                    {KIND_WORD[territory.kind] ?? territory.kind}
                    {territory.parent_name ? ` · under ${territory.parent_name}` : ""}
                  </span>
                </span>
                {territory.status === "disabled" && (
                  <span className={peopleStyles.off}>Closed</span>
                )}
              </li>
            ))}
          </ul>
        ))}

      <AssignTerritoriesDialog location={location} open={assigning} onOpenChange={setAssigning} />
    </div>
  );
}

function LocationActions({
  node,
  onFailure,
}: {
  node: LocationNode;
  onFailure: (message: string | null) => void;
}) {
  const { location } = node;
  const { membership } = useShellContext();
  const navigate = useNavigate();
  const access = useAccess();
  const canEdit = access.can("admin.geography.update");
  const canDelete = access.can("admin.geography.delete");
  const [confirming, setConfirming] = useState(false);
  const remove = useDeleteLocation();
  const basePath = `/${membership.org_slug}/admin/geography`;

  const hasChildren = node.children.length > 0;
  const used = location.territory_count > 0;

  return (
    <>
      <RowMenu
        label={`More actions for ${location.name}`}
        items={[
          {
            label: "Edit",
            disabled: !canEdit || location.is_root,
            onSelect: () => void navigate(`${basePath}/${location.id}/edit`),
          },
          {
            label: "Delete",
            danger: true,
            disabled: !canDelete || location.is_root || hasChildren || used,
            onSelect: () => setConfirming(true),
          },
        ]}
        note={
          location.is_root
            ? "This is the top of the map: it shows the organisation and is not edited or deleted."
            : canDelete && (hasChildren || used)
              ? "To delete it, first move the locations under it and assign its territories to another location."
              : !canEdit && !canDelete
                ? "Your role lets you see the map, not change it."
                : undefined
        }
      />
      <ConfirmDialog
        open={confirming}
        title={`Delete ${location.name}?`}
        message="It comes off the map. No territory is assigned to it and nothing sits under it."
        confirmLabel="Delete"
        intent="danger"
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          remove.mutate(location.id, {
            onSuccess: () => {
              onFailure(null);
              void navigate(basePath);
            },
            onError: (error) => onFailure(asProblem(error).detail),
          });
        }}
      />
    </>
  );
}

function initialsOf(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const letters =
    words.length > 1
      ? words
          .slice(0, 2)
          .map((word) => word.charAt(0))
          .join("")
      : name.trim().slice(0, 2);
  return letters.toUpperCase();
}
