/**
 * "Edit what they can see" (T4b, the owner 2026-12-14): the territories whose
 * records somebody sees in ONE app, beside their place -- exactly what is
 * ticked, nothing under it unless ticked too. ONLY WHAT IS UNDER THEIR OWN
 * TERRITORY is offered (2026-12-15); their place is locked; where the app does
 * not run is greyed. The People tab's row ⋮ opens it.
 *
 * THE SERVER DECIDES (C19): it refuses a territory beside or above theirs, or
 * where the app does not run, whatever the list shows.
 */

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  asProblem,
  sightRows,
  useSetCanSee,
  type TerritoryApp,
  type TerritoryPerson,
  type Tree,
} from "@xpredict/api-client";
import { TerritoryTickList } from "@xpredict/ui";

import { Button } from "../../../components/Button";
import { FormBanner } from "../../../components/FormBanner";
import confirm from "../../components/RemoveUserDialog.module.css";
import { personName } from "./PersonPlaceDialogs";

interface CanSeeDialogProps {
  app: TerritoryApp;
  person: TerritoryPerson;
  tree: Tree;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CanSeeDialog({ app, person, tree, open, onOpenChange }: CanSeeDialogProps) {
  const name = personName(person);
  const [ticked, setTicked] = useState(() => person.can_see.map((place) => place.id));
  const [error, setError] = useState<string | null>(null);
  const { mutateAsync: save, isPending } = useSetCanSee();
  const rows = sightRows(
    tree,
    app,
    person.places.map((place) => place.id),
  );

  // THE ADMIN PANEL'S TICKS (TB1) are whose people a territory admin manages.
  const managing = app.code === "admin";

  async function onSave() {
    setError(null);
    try {
      // Only what the list shows: a tick from before the rule (beside or above
      // their territory) is not offered, so saving lets it go.
      const shown = ticked.filter((id) => rows.some((row) => row.id === id && !row.locked));
      await save({ personId: person.id, app: app.code, territories: shown });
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
            {managing ? `Whose people ${name} manages` : `What ${name} can see`}
          </Dialog.Title>
          <Dialog.Description className={confirm.description}>
            {managing
              ? "Their own territory, and the territories under it ticked here. A tick gives that territory's people only — not what is under it, and not territories added later."
              : `The ${app.name} records of territories under where they work. A tick gives that territory only — not what is under it, and not territories added later.`}
          </Dialog.Description>

          <TerritoryTickList
            rows={rows}
            value={ticked}
            onChange={setTicked}
            label={managing ? `${name} can manage people of` : `${name} can see records of`}
          />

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
              disabled={isPending}
              onClick={() => void onSave()}
            >
              {isPending ? "Saving…" : "Save"}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
