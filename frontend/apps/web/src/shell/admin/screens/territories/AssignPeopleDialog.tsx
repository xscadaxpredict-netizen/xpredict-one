/**
 * A territory's Assign users (the owner, 2026-11-24; per app since T3): pick
 * people who hold the app and ADD this territory to where each works in it.
 * NO ROLE -- they got it with the app -- and NO "current place" choice: it
 * only adds (moving is the People tab's Move, or DMS Users -> Edit). One
 * request, all or nothing.
 *
 * TWO STEPS (T4b): who, then what they can see -- "Can see records of", this
 * territory locked (their new place), extra ticks ADDED to what each already
 * sees (never replacing it). Skipping the second step adds nothing.
 *
 * The list is the server's (`people/candidates/?app=`): everybody who has
 * joined and holds the app, not placed here yet -- never the owner (everywhere
 * by rule), never somebody pending (placed once they join). NONE OF THIS IS
 * SECURITY: the server applies every rule again.
 */

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  asProblem,
  sightRows,
  useAssignPeople,
  useTerritoryCandidates,
  type Territory,
  type TerritoryApp,
  type TerritoryPerson,
  type Tree,
} from "@xpredict/api-client";
import { TerritoryTickList } from "@xpredict/ui";
import { SearchIcon, XIcon } from "lucide-react";

import { Button } from "../../../components/Button";
import { FormBanner } from "../../../components/FormBanner";
import dialog from "../../components/InviteUserDialog.module.css";
import styles from "../../components/AssignAppsDialog.module.css";

function displayName(user: Pick<TerritoryPerson, "first_name" | "last_name" | "email">): string {
  return `${user.first_name} ${user.last_name}`.trim() || user.email;
}

function initials(user: Pick<TerritoryPerson, "first_name" | "last_name" | "email">): string {
  const letters = [user.first_name, user.last_name]
    .map((part) => part.trim()[0])
    .filter((letter): letter is string => Boolean(letter));
  return (letters.length > 0 ? letters.join("") : user.email.slice(0, 2)).toUpperCase();
}

interface AssignPeopleDialogProps {
  territory: Territory;
  /** The app they are placed in. */
  app: TerritoryApp;
  /** The whole tree, for "Can see records of". */
  tree: Tree;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AssignPeopleDialog({
  territory,
  app,
  tree,
  open,
  onOpenChange,
}: AssignPeopleDialogProps) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className={dialog.overlay} />
        <Dialog.Content className={dialog.dialog} aria-describedby={undefined}>
          {/* Remounted on each open, so nobody ticked last time lingers. */}
          {open && (
            <AssignPeople
              territory={territory}
              app={app}
              tree={tree}
              onDone={() => onOpenChange(false)}
            />
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function AssignPeople({
  territory,
  app,
  tree,
  onDone,
}: {
  territory: Territory;
  app: TerritoryApp;
  tree: Tree;
  onDone: () => void;
}) {
  const [step, setStep] = useState<"people" | "sight">("people");
  const [canSee, setCanSee] = useState<string[]>([]);
  const { data: candidates = [], isPending: loading } = useTerritoryCandidates(
    territory.id,
    app.code,
  );
  const { mutateAsync: assign, isPending: saving } = useAssignPeople();
  const [chosen, setChosen] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  const needle = query.trim().toLowerCase();
  const shown = candidates.filter(
    (user) =>
      !needle ||
      displayName(user).toLowerCase().includes(needle) ||
      user.email.toLowerCase().includes(needle),
  );

  function whereNow(user: TerritoryPerson): string {
    const role = user.role?.name ?? "No role";
    return user.other_places.length > 0
      ? `${role} · at ${user.other_places.join(", ")}`
      : `${role} · not placed yet`;
  }

  async function onAssign() {
    setError(null);
    try {
      await assign({ territoryId: territory.id, app: app.code, users: chosen, canSee });
      onDone();
    } catch (failure) {
      setError(asProblem(failure).detail);
    }
  }

  const count = chosen.length;

  return (
    <>
      <div className={styles.header}>
        <div className={styles.heading}>
          <Dialog.Title className={dialog.title}>Assign users</Dialog.Title>
          <p className={dialog.description}>
            to {territory.name}, in {app.name}
          </p>
        </div>
        <Dialog.Close className={styles.iconButton} aria-label="Close">
          <XIcon size={18} aria-hidden="true" />
        </Dialog.Close>
      </div>

      <div className={dialog.body}>
        {error && <FormBanner>{error}</FormBanner>}

        {step === "sight" ? (
          <>
            <p className={styles.hint}>
              Can see records of: {territory.name} is where they will work, so it is always seen.
              Tick any other territory whose {app.name} records they should see — that territory
              only, not what is under it. Added to what each of them already sees.
            </p>
            <TerritoryTickList
              rows={sightRows(tree, app, [territory.id])}
              value={canSee}
              onChange={setCanSee}
              label="Can see records of"
            />
          </>
        ) : loading ? (
          <p className={styles.hint} role="status">
            Loading {app.name} users…
          </p>
        ) : candidates.length === 0 ? (
          <p className={styles.empty}>
            Everybody who holds {app.name} already works here, or nobody holds it yet. Give people
            {` ${app.name}`} in the Admin panel's Users.
          </p>
        ) : (
          <>
            <label className={styles.search}>
              <SearchIcon size={16} aria-hidden="true" />
              <span className={styles.visuallyHidden}>Search {app.name} users</span>
              <input
                type="search"
                placeholder={`Search ${app.name} users`}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>

            <ul
              className={styles.list}
              aria-label={`${app.name} users who can work at ${territory.name}`}
            >
              {shown.map((user) => {
                const ticked = chosen.includes(user.id);
                return (
                  <li key={user.id} className={styles.row} data-chosen={ticked ? "" : undefined}>
                    <label className={styles.rowLabel}>
                      <input
                        type="checkbox"
                        checked={ticked}
                        onChange={() =>
                          setChosen((current) =>
                            ticked ? current.filter((id) => id !== user.id) : [...current, user.id],
                          )
                        }
                      />
                      <span className={styles.badge} aria-hidden="true">
                        {initials(user)}
                      </span>
                      <span className={styles.rowText}>
                        <span className={styles.rowName}>{displayName(user)}</span>
                        <span className={styles.rowSub}>{whereNow(user)}</span>
                      </span>
                    </label>
                  </li>
                );
              })}
              {shown.length === 0 && (
                <li className={styles.hint}>Nobody matches “{query.trim()}”.</li>
              )}
            </ul>

            <p className={styles.hint}>
              People who hold {app.name} and do not work here yet. They keep their role;{" "}
              {territory.name} is added to where they work. To move somebody, use Move on the
              People tab.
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
        {step === "people" ? (
          <Button type="button" disabled={count === 0} onClick={() => setStep("sight")}>
            Next
          </Button>
        ) : (
          <>
            <Button type="button" variant="secondary" onClick={() => setStep("people")}>
              Back
            </Button>
            <Button
              type="button"
              isLoading={saving}
              disabled={saving}
              onClick={() => void onAssign()}
            >
              {saving ? "Assigning…" : `Assign (${String(count)})`}
            </Button>
          </>
        )}
      </div>
    </>
  );
}
