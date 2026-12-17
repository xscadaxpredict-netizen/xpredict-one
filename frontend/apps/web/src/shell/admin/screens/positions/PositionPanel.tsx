/**
 * A position opened beside the chart (position chart step 4, 2026-11-27; in
 * the Admin panel since 2026-12-17), as
 * on the canvas: the shared side panel (`recordPanelStyles`) -- badge, name,
 * whom it reports to, the ⋮ -- and two tabs:
 *
 *   Basic Info  reports to, description, "Share records with peers", counts
 *   People      who holds it -- ONE ROW PER APP they hold it in, with that
 *               app's role and their territory
 *
 * THE ⋮: Edit (its own page) and Delete. Delete is greyed for the top, and
 * while positions report to it or people hold it; the server refuses those
 * and a pending invitation's position too, and its words show here.
 *
 * THE PEOPLE TAB ONLY LISTS (the owner, 2026-11-27): there is no Assign users
 * here. A person gets their position where they get an app -- Assign
 * applications, Assign users, the app tile's Edit, or DMS settings -> Users.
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
import { peopleWord, personName, type PositionNode } from "../../api/positions";
import { useDeletePosition, usePositionPeople } from "../../hooks/usePositions";
import peopleStyles from "../territories/TerritoryPeople.module.css";
import styles from "./Positions.module.css";

type Tab = "info" | "people";

export function PositionPanel({
  node,
  onClose,
}: {
  node: PositionNode;
  onClose: () => void;
}) {
  const { position } = node;
  const [tab, setTab] = useState<Tab>("info");
  const [failure, setFailure] = useState<string | null>(null);

  const where = position.is_root
    ? "Top of the chart"
    : `Reports to ${node.parent?.position.name ?? "—"}`;

  return (
    <DetailPanel
      label={position.name}
      onClose={onClose}
      header={
        <>
          <span className={panel.badge} aria-hidden="true">
            {initialsOf(position.name)}
          </span>
          <div className={panel.heading}>
            <h2 className={panel.name}>{position.name}</h2>
            <p className={panel.description}>{where}</p>
          </div>
          <PositionActions node={node} onFailure={setFailure} />
        </>
      }
    >
      <div
        className={panel.tabs}
        role="tablist"
        aria-label={`${position.name} details`}
      >
        <button
          type="button"
          role="tab"
          id="position-tab-info"
          aria-selected={tab === "info"}
          aria-controls="position-panel"
          className={panel.tab}
          onClick={() => setTab("info")}
        >
          Basic Info
        </button>
        <button
          type="button"
          role="tab"
          id="position-tab-people"
          aria-selected={tab === "people"}
          aria-controls="position-panel"
          className={panel.tab}
          onClick={() => setTab("people")}
        >
          People ({String(position.people_count)})
        </button>
      </div>

      <div
        role="tabpanel"
        id="position-panel"
        aria-labelledby={
          tab === "info" ? "position-tab-info" : "position-tab-people"
        }
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {failure && (
            <p className={styles.error} role="alert">
              {failure}
            </p>
          )}
          {tab === "people" ? (
            <PeopleTab node={node} />
          ) : (
            <BasicInfo node={node} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function BasicInfo({ node }: { node: PositionNode }) {
  const { position } = node;
  if (position.is_root) {
    return (
      <dl className={styles.facts}>
        <div>
          <dt>Held by</dt>
          <dd>The owner</dd>
        </div>
        <div>
          <dt>Positions on the chart</dt>
          <dd>{String(node.below)}</dd>
        </div>
      </dl>
    );
  }
  return (
    <dl className={styles.facts}>
      <div>
        <dt>Reports to</dt>
        <dd>{node.parent?.position.name ?? "—"}</dd>
      </div>
      <div>
        <dt>Description</dt>
        <dd>
          {position.description || <span className={styles.unset}>—</span>}
        </dd>
      </div>
      <div>
        <dt>Share records with peers</dt>
        <dd>{position.share_with_peers ? "On" : "Off"}</dd>
      </div>
      <div>
        <dt>People</dt>
        <dd>{peopleWord(position.people_count)}</dd>
      </div>
      <div>
        <dt>Positions under it</dt>
        <dd>{String(node.below)}</dd>
      </div>
    </dl>
  );
}

function PeopleTab({ node }: { node: PositionNode }) {
  const { position } = node;
  const {
    data: people,
    isPending,
    isError,
    error,
    refetch,
  } = usePositionPeople(position.id);

  return (
    <div className={peopleStyles.tab}>
      <div className={peopleStyles.toolbar}>
        <span className={peopleStyles.caption}>
          {peopleWord(position.people_count)}
        </span>
      </div>

      {isPending && <p className={peopleStyles.caption}>Loading people…</p>}
      {isError && (
        <ErrorState
          title="Could not load the people in this position"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {people &&
        (people.length === 0 ? (
          <p className={peopleStyles.empty}>
            Nobody holds {position.name} yet.
          </p>
        ) : (
          <ul
            className={peopleStyles.list}
            aria-label={`People in ${position.name}`}
          >
            {people.map((person) => (
              <li key={`${person.id}-${person.app}`} className={peopleStyles.row}>
                <span className={peopleStyles.badge} aria-hidden="true">
                  {initialsOf(personName(person))}
                </span>
                <span className={peopleStyles.text}>
                  <span className={peopleStyles.name}>
                    {personName(person)}
                  </span>
                  <span className={peopleStyles.sub}>
                    {person.app_name || "Every app"}
                    {" · "}
                    {person.email}
                    {person.places.length > 0 &&
                      ` · ${person.places.join(", ")}`}
                  </span>
                </span>
                {person.access_status === "disabled" && (
                  <span className={peopleStyles.off}>{person.app_name} off</span>
                )}
                <span className={peopleStyles.role}>
                  {person.role?.name ?? "—"}
                </span>
              </li>
            ))}
          </ul>
        ))}
    </div>
  );
}

function PositionActions({
  node,
  onFailure,
}: {
  node: PositionNode;
  onFailure: (message: string | null) => void;
}) {
  const { position } = node;
  const { membership } = useShellContext();
  const navigate = useNavigate();
  const access = useAccess();
  const canEdit = access.can("admin.position.update");
  const canDelete = access.can("admin.position.delete");
  const [confirming, setConfirming] = useState(false);
  const remove = useDeletePosition();
  const basePath = `/${membership.org_slug}/admin/positions`;

  const hasChildren = node.children.length > 0;
  const held = position.people_count > 0;

  return (
    <>
      <RowMenu
        label={`More actions for ${position.name}`}
        items={[
          {
            label: "Edit",
            disabled: !canEdit || Boolean(position.is_root),
            onSelect: () =>
              void navigate(`${basePath}/${position.id}/edit`),
          },
          {
            label: "Delete",
            danger: true,
            disabled: !canDelete || position.is_root || hasChildren || held,
            onSelect: () => setConfirming(true),
          },
        ]}
        note={
          position.is_root
            ? "This is the Owner position: it is not edited or deleted, and only the owner holds it."
            : canDelete && (hasChildren || held)
              ? "To delete it, first move the positions under it and give its people another position."
              : !canEdit && !canDelete
                ? "Your role lets you see positions, not change them."
                : undefined
        }
      />
      <ConfirmDialog
        open={confirming}
        title={`Delete ${position.name}?`}
        message="It comes off the chart. Nobody holds it and nothing reports to it."
        confirmLabel="Delete"
        intent="danger"
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          remove.mutate(position.id, {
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
