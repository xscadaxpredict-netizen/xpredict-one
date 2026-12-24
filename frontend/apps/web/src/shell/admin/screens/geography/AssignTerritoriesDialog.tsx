/**
 * A location's "+ Assign territories" (the owner, 2026-12-22): pick territories
 * of the organisation's tree, in tree order, and they are at this location
 * from now on. ONE LOCATION PER TERRITORY: one that sits elsewhere MOVES here
 * -- its row says where it is now. Those already here are shown ticked and
 * locked. The organisation's own box may be assigned too. One request, all or
 * nothing; the server applies every rule again.
 */

import { useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  asProblem,
  buildTree,
  territoryLabel,
  useTerritories,
  type TreeNode,
} from "@xpredict/api-client";
import { SearchIcon, XIcon } from "lucide-react";

import { Button } from "../../../components/Button";
import { FormBanner } from "../../../components/FormBanner";
import type { Location } from "../../api/geography";
import { useAssignTerritories } from "../../hooks/useGeography";
import dialog from "../../components/InviteUserDialog.module.css";
import styles from "../../components/AssignAppsDialog.module.css";

interface AssignTerritoriesDialogProps {
  location: Location;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AssignTerritoriesDialog({
  location,
  open,
  onOpenChange,
}: AssignTerritoriesDialogProps) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={dialog.overlay} />
        <Dialog.Content className={dialog.dialog} aria-describedby={undefined}>
          {/* Remounted on each open, so nothing ticked last time lingers. */}
          {open && <AssignTerritories location={location} onDone={() => onOpenChange(false)} />}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function AssignTerritories({ location, onDone }: { location: Location; onDone: () => void }) {
  const { data: territories, isPending: loading } = useTerritories();
  const { mutateAsync: assign, isPending: saving } = useAssignTerritories();
  const [chosen, setChosen] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  const rows = useMemo(() => {
    const tree = buildTree(territories ?? []);
    return [...tree.byId.values()];
  }, [territories]);

  const needle = query.trim().toLowerCase();
  const shown = rows.filter(
    (node) => !needle || node.territory.name.toLowerCase().includes(needle),
  );

  function whereNow(node: TreeNode): string {
    const at = node.territory.location;
    if (at?.id === location.id) return `Already in ${location.name}`;
    if (at) return `In ${at.name} — moves here`;
    return "No location yet";
  }

  async function onAssign() {
    setError(null);
    try {
      await assign({ locationId: location.id, territories: chosen });
      onDone();
    } catch (failure) {
      setError(asProblem(failure).detail);
    }
  }

  return (
    <>
      <div className={styles.header}>
        <div className={styles.heading}>
          <Dialog.Title className={dialog.title}>Assign territories</Dialog.Title>
          <p className={dialog.description}>to {location.name}</p>
        </div>
        <Dialog.Close className={styles.iconButton} aria-label="Close">
          <XIcon size={18} aria-hidden="true" />
        </Dialog.Close>
      </div>

      <div className={dialog.body}>
        {error && <FormBanner>{error}</FormBanner>}
        {loading ? (
          <p className={styles.hint} role="status">
            Loading territories…
          </p>
        ) : (
          <>
            <label className={styles.search}>
              <SearchIcon size={16} aria-hidden="true" />
              <span className={styles.visuallyHidden}>Search territories</span>
              <input
                type="search"
                placeholder="Search territories"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>

            <ul className={styles.list} aria-label={`Territories that can be in ${location.name}`}>
              {shown.map((node) => {
                const here = node.territory.location?.id === location.id;
                const ticked = here || chosen.includes(node.territory.id);
                return (
                  <li
                    key={node.territory.id}
                    className={styles.row}
                    data-chosen={ticked ? "" : undefined}
                  >
                    <label className={styles.rowLabel} aria-disabled={here ? "true" : undefined}>
                      <input
                        type="checkbox"
                        checked={ticked}
                        disabled={here}
                        onChange={() =>
                          setChosen((current) =>
                            current.includes(node.territory.id)
                              ? current.filter((id) => id !== node.territory.id)
                              : [...current, node.territory.id],
                          )
                        }
                      />
                      <span className={styles.rowText}>
                        <span className={styles.rowName}>{territoryLabel(node)}</span>
                        <span className={styles.rowSub}>{whereNow(node)}</span>
                      </span>
                    </label>
                  </li>
                );
              })}
              {shown.length === 0 && (
                <li className={styles.hint}>Nothing matches “{query.trim()}”.</li>
              )}
            </ul>

            <p className={styles.hint}>
              A territory is in one location only: one that is somewhere else moves to{" "}
              {location.name}.
            </p>
          </>
        )}
      </div>

      <div className={dialog.actions}>
        <Dialog.Close asChild>
          <Button type="button" variant="secondary">
            Cancel
          </Button>
        </Dialog.Close>
        <Button
          type="button"
          isLoading={saving}
          disabled={saving || chosen.length === 0}
          onClick={() => void onAssign()}
        >
          {saving ? "Assigning…" : `Assign (${String(chosen.length)})`}
        </Button>
      </div>
    </>
  );
}
