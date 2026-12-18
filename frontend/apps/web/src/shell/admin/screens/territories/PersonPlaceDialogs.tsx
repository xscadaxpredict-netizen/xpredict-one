/**
 * The People tab's Remove (the owner, 2026-11-24) -- from this territory IN
 * EVERY APP THEY HOLD (2026-12-16): a person works at one territory, the same
 * in every app.
 *
 * NO MOVE (the owner, 2026-12-15): a person works at one territory at most.
 * To put somebody elsewhere they are removed here -- which also clears
 * everything ticked under "Can see records of" -- and then assigned at the
 * other territory. The dialog says so before it happens.
 */

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  asProblem,
  useRemovePerson,
  type Territory,
  type TerritoryApp,
  type TerritoryPerson,
} from "@xpredict/api-client";

import { Button } from "../../../components/Button";
import { FormBanner } from "../../../components/FormBanner";
import confirm from "../../components/RemoveUserDialog.module.css";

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
  const ticks = person.can_see.length;
  const apps = person.apps.length > 0 ? person.apps : [app.name];
  const listed = apps.length === 1 ? apps[0] : `${apps.slice(0, -1).join(", ")} and ${apps.at(-1) ?? ""}`;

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
          {/* R2 (the owner, 2026-12-18): leaving a territory means starting fresh --
              every app goes, with its role and position, so nobody keeps a role
              that belongs to a territory they no longer work at. */}
          <Dialog.Description className={confirm.description}>
            <strong>{name}</strong> loses {apps.length === 1 ? "the app" : "every app"} they
            hold — <strong>{listed}</strong>
            {person.role ? ` (${app.name}: ${person.role.name})` : ""} — with{" "}
            {apps.length === 1 ? "its role and position" : "their roles and positions"}.
            {ticks > 0 &&
              ` The ${String(ticks)} ${ticks === 1 ? "territory" : "territories"} ticked under "Can see records of" ${ticks === 1 ? "is" : "are"} cleared too.`}{" "}
            They stay in the organisation, holding no app.
          </Dialog.Description>
          <p className={confirm.alternative}>
            To put them at another territory, remove them here, give them their apps, roles
            and position again, then assign them there.
          </p>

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
