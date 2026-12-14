/**
 * The People tab's row actions (the owner, 2026-11-24), IN ONE APP (T3):
 *
 *   Move   -- this place swapped for another; their role and other places stay.
 *             Only territories where that app runs; the others are greyed,
 *             saying so.
 *   Remove -- this place comes off. Their LAST place may go: in DMS they then
 *             see no records until somebody assigns them a territory again,
 *             which the dialog says before it happens.
 */

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  asProblem,
  runsApp,
  territoryLabel,
  useMovePerson,
  useRemovePerson,
  type Territory,
  type TerritoryApp,
  type TerritoryPerson,
  type Tree,
} from "@xpredict/api-client";

import { Button } from "../../../components/Button";
import { FormBanner } from "../../../components/FormBanner";
import confirm from "../../components/RemoveUserDialog.module.css";
import pickerStyles from "../../components/RolePicker.module.css";

export function personName(person: Pick<TerritoryPerson, "first_name" | "last_name" | "email">) {
  return `${person.first_name} ${person.last_name}`.trim() || person.email;
}

interface DialogProps {
  territory: Territory;
  /** The app the place is in. */
  app: TerritoryApp;
  person: TerritoryPerson;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function RemovePersonDialog({ territory, app, person, open, onOpenChange }: DialogProps) {
  const [error, setError] = useState<string | null>(null);
  const { mutateAsync: remove, isPending } = useRemovePerson();
  const name = personName(person);
  const isLast = person.other_places.length === 0;

  async function onConfirm() {
    setError(null);
    try {
      await remove({ territoryId: territory.id, app: app.code, personId: person.id });
      onOpenChange(false);
    } catch (failure) {
      setError(asProblem(failure).detail);
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={confirm.overlay} />
        <Dialog.Content className={confirm.dialog}>
          <Dialog.Title className={confirm.title}>
            Remove {name} from {territory.name}?
          </Dialog.Title>
          <Dialog.Description className={confirm.description}>
            {isLast ? (
              <>
                This is the only territory <strong>{name}</strong> works at in {app.name}. They
                keep {app.name} and their role
                {app.code === "dms"
                  ? ", but see no DMS records until they are assigned a territory again."
                  : "."}
              </>
            ) : (
              <>
                <strong>{name}</strong> stops working at {territory.name} and keeps{" "}
                {person.other_places.join(", ")}.
              </>
            )}
          </Dialog.Description>
          {isLast && (
            <p className={confirm.alternative}>
              To put them somewhere else instead, use <strong>Move</strong>.
            </p>
          )}

          {error && <FormBanner>{error}</FormBanner>}

          <div className={confirm.actions}>
            <Dialog.Close asChild>
              <Button type="button" variant="secondary">
                Keep them here
              </Button>
            </Dialog.Close>
            <button
              type="button"
              className={confirm.confirm}
              disabled={isPending}
              onClick={() => void onConfirm()}
            >
              {isPending ? "Removing…" : "Remove"}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function MovePersonDialog({
  territory,
  app,
  person,
  tree,
  open,
  onOpenChange,
}: DialogProps & { tree: Tree }) {
  const [error, setError] = useState<string | null>(null);
  const [to, setTo] = useState("");
  const { mutateAsync: move, isPending } = useMovePerson();
  const name = personName(person);

  // Anywhere in the tree but here, in tree order, indented by depth -- greyed
  // where the app does not run (T3: people are placed only where it does).
  const options = [...tree.byId.values()].filter((node) => node.territory.id !== territory.id);

  async function onMove() {
    setError(null);
    try {
      await move({ territoryId: territory.id, app: app.code, personId: person.id, to });
      onOpenChange(false);
    } catch (failure) {
      setError(asProblem(failure).detail);
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={confirm.overlay} />
        <Dialog.Content className={confirm.dialog}>
          <Dialog.Title className={confirm.title}>Move {name}</Dialog.Title>
          <Dialog.Description className={confirm.description}>
            From <strong>{territory.name}</strong> to another territory, in {app.name}. Their role
            {person.other_places.length > 0 ? " and their other places stay." : " stays."}
          </Dialog.Description>

          <div className={pickerStyles.field}>
            <label className={pickerStyles.label} htmlFor="move-to">
              Move to
            </label>
            <select
              id="move-to"
              className={pickerStyles.select}
              value={to}
              onChange={(event) => setTo(event.target.value)}
            >
              <option value="">Choose a territory…</option>
              {options.map((node) => {
                const runs = runsApp(node.territory, app.code);
                return (
                  <option key={node.territory.id} value={node.territory.id} disabled={!runs}>
                    {runs
                      ? territoryLabel(node)
                      : `${territoryLabel(node)} — doesn't run ${app.name}`}
                  </option>
                );
              })}
            </select>
            <p className={pickerStyles.hint}>
              Only territories where {app.name} runs. Assign it in a territory's Apps tab.
            </p>
          </div>

          {error && <FormBanner>{error}</FormBanner>}

          <div className={confirm.actions}>
            <Dialog.Close asChild>
              <Button type="button" variant="secondary">
                Cancel
              </Button>
            </Dialog.Close>
            <Button
              type="button"
              isLoading={isPending}
              disabled={!to || isPending}
              onClick={() => void onMove()}
            >
              {isPending ? "Moving…" : "Move"}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
