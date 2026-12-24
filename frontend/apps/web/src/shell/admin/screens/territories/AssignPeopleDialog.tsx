/**
 * A territory's Assign users -- THE ONE DOOR THROUGH WHICH APPS ARE GIVEN (the
 * owner, 2026-12-22: "when we place a user in a territory it will ask for the
 * app to choose"). Each person chosen is seated here AND given the apps
 * chosen, each with its role and position, in one request, all or nothing.
 * Admin panel -> Users -> Assign applications and the Applications page's
 * Assign users are gone, so nobody can hold an app their territory does not
 * run.
 *
 * THREE STEPS:
 *   1. WHO -- everybody who has joined but the owner. Greyed, saying why:
 *      somebody working at another territory (remove them there first -- one
 *      territory per person) and somebody holding an app this territory does
 *      not run. Somebody already here may be chosen to be given more apps.
 *   2. WHICH APPS -- this territory's (never the Admin panel: Assign Admin's),
 *      the Zoho way: ticking an app opens its role and position
 *      (`AppDetailsStep`), › reopens them. An app somebody chosen already
 *      holds is greyed. Roles offered fit THIS territory (R2): built-in,
 *      shared and its own.
 *   3. CAN SEE RECORDS OF (T4b), per app: this territory is seen by rule, and
 *      only what is under it is offered. Skipping it ticks nothing.
 *
 * Somebody holding apps but seated nowhere (older data) keeps them; with no
 * app chosen they are seated with what they hold. NONE OF THIS IS SECURITY:
 * the server applies every rule again.
 */

import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import {
  asProblem,
  sightRows,
  useAssignPeople,
  useTerritoryCandidates,
  type PlacedApp,
  type Territory,
  type TerritoryApp,
  type TerritoryPerson,
  type Tree,
} from "@xpredict/api-client";
import { TerritoryTickList } from "@xpredict/ui";
import { ChevronRightIcon, SearchIcon, XIcon } from "lucide-react";

import { Button } from "../../../components/Button";
import { FormBanner } from "../../../components/FormBanner";
import { useShellContext } from "../../../context";
import { findApp } from "../../../navigation";
import { rolesFor } from "../../api/roles";
import { AppDetailsStep, type AppDetails, type DetailsApp } from "../../components/AppDetailsStep";
import { takesPosition } from "../../components/PositionPicker";
import { applicationKeys } from "../../hooks/useApplications";
import { useRoles } from "../../hooks/useRoles";
import { PEOPLE_CHANGED } from "../../hooks/useUsers";
import dialog from "../../components/InviteUserDialog.module.css";
import styles from "../../components/AssignAppsDialog.module.css";

const ADMIN_PANEL = "admin";

function displayName(user: Pick<TerritoryPerson, "first_name" | "last_name" | "email">): string {
  return `${user.first_name} ${user.last_name}`.trim() || user.email;
}

function initials(user: Pick<TerritoryPerson, "first_name" | "last_name" | "email">): string {
  const letters = [user.first_name, user.last_name]
    .map((part) => part.trim()[0])
    .filter((letter): letter is string => Boolean(letter));
  return (letters.length > 0 ? letters.join("") : user.email.slice(0, 2)).toUpperCase();
}

/** An app of this territory as the dialog badges it. */
function detailsApp(app: TerritoryApp): DetailsApp {
  return {
    key: app.code,
    name: app.name,
    initials: findApp(app.code)?.initials ?? app.name.slice(0, 2).toUpperCase(),
  };
}

interface AssignPeopleDialogProps {
  territory: Territory;
  /** The People tab's app: the list the server answers with. */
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
              tabApp={app}
              tree={tree}
              onDone={() => onOpenChange(false)}
            />
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

type Step = "people" | "apps" | "sight";

function AssignPeople({
  territory,
  tabApp,
  tree,
  onDone,
}: {
  territory: Territory;
  tabApp: TerritoryApp;
  tree: Tree;
  onDone: () => void;
}) {
  const [step, setStep] = useState<Step>("people");
  const { data: candidates = [], isPending: loading } = useTerritoryCandidates(territory.id);
  const { data: roles = [] } = useRoles();
  const { mutateAsync: assign, isPending: saving } = useAssignPeople([
    // Who holds which app changes too: the Users and Applications lists.
    ...PEOPLE_CHANGED,
    applicationKeys.all(),
  ]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [apps, setApps] = useState<Record<string, AppDetails>>({});
  const [canSee, setCanSee] = useState<Record<string, string[]>>({});
  const [detailsFor, setDetailsFor] = useState<TerritoryApp | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  const givable = territory.apps.filter((option) => option.code !== ADMIN_PANEL);
  const people = candidates.filter((user) => chosen.includes(user.id));
  const chosenApps = givable.filter((option) => option.code in apps);
  // Older data: everybody chosen already holds an app and works nowhere yet,
  // so they may be seated with what they hold.
  const mayGoWithoutApps =
    people.length > 0 &&
    people.every((user) => user.held_apps.length > 0 && user.places.length === 0);
  const sight = chosenApps
    .map((option) => ({
      app: option,
      rows: sightRows(tree, option, [territory.id]),
    }))
    .filter(({ rows }) => rows.some((row) => !row.locked && !row.blocked));

  const subtitle = `to ${territory.name}`;
  const roleOptions = (appKey: string) => rolesFor(roles, appKey, false, territory.id);

  async function onAssign() {
    setError(null);
    const body: PlacedApp[] = chosenApps.map((option) => ({
      app: option.code,
      role: apps[option.code]?.role ?? "",
      position: takesPosition(option.code) ? (apps[option.code]?.position ?? null) : null,
      can_see: canSee[option.code] ?? [],
    }));
    try {
      await assign({
        territoryId: territory.id,
        app: tabApp.code,
        users: chosen,
        apps: body,
      });
      onDone();
    } catch (failure) {
      setError(asProblem(failure).detail);
    }
  }

  if (detailsFor) {
    return (
      <AppDetailsStep
        app={detailsApp(detailsFor)}
        title="Assign users"
        subtitle={subtitle}
        options={roleOptions(detailsFor.code)}
        roleNote={`Roles offered: built-in, shared, and ${territory.name}'s own.`}
        initial={apps[detailsFor.code]}
        onBack={() => setDetailsFor(null)}
        onDone={(details) => {
          setApps((current) => ({ ...current, [detailsFor.code]: details }));
          setDetailsFor(null);
        }}
      />
    );
  }

  const header = (
    <div className={styles.header}>
      <div className={styles.heading}>
        <Dialog.Title className={dialog.title}>Assign users</Dialog.Title>
        <p className={dialog.description}>{subtitle}</p>
      </div>
      <Dialog.Close className={styles.iconButton} aria-label="Close">
        <XIcon size={18} aria-hidden="true" />
      </Dialog.Close>
    </div>
  );

  const cancel = (
    <Dialog.Close asChild>
      <Button type="button" variant="secondary">
        Cancel
      </Button>
    </Dialog.Close>
  );

  const assignButton = (
    <Button type="button" isLoading={saving} disabled={saving} onClick={() => void onAssign()}>
      {saving ? "Assigning…" : `Assign (${String(chosen.length)})`}
    </Button>
  );

  if (step === "people") {
    return (
      <>
        {header}
        <div className={dialog.body}>
          <PeopleStep
            territory={territory}
            candidates={candidates}
            loading={loading}
            chosen={chosen}
            setChosen={setChosen}
            query={query}
            setQuery={setQuery}
          />
        </div>
        <div className={dialog.actions}>
          {cancel}
          <Button type="button" disabled={chosen.length === 0} onClick={() => setStep("apps")}>
            Next
          </Button>
        </div>
      </>
    );
  }

  if (step === "apps") {
    const heldBy = (code: string) => people.find((user) => user.held_apps.includes(code));
    return (
      <>
        {header}
        <div className={dialog.body}>
          {error && <FormBanner>{error}</FormBanner>}
          {givable.length === 0 ? (
            <p className={styles.empty}>
              No app runs at {territory.name} yet. Assign one in the Apps tab first.
            </p>
          ) : (
            <ul className={styles.list} aria-label={`Apps of ${territory.name}`}>
              {givable.map((option) => {
                const details = apps[option.code];
                const holder = heldBy(option.code);
                const roleName = roleOptions(option.code).find(
                  (r) => r.code === details?.role,
                )?.name;
                const badge = detailsApp(option);
                return (
                  <li
                    key={option.code}
                    className={styles.row}
                    data-chosen={details ? "" : undefined}
                  >
                    <label className={styles.rowLabel} aria-disabled={holder ? "true" : undefined}>
                      <input
                        type="checkbox"
                        checked={Boolean(details)}
                        disabled={Boolean(holder)}
                        onChange={() => {
                          if (details) {
                            setApps((current) =>
                              Object.fromEntries(
                                Object.entries(current).filter(([code]) => code !== option.code),
                              ),
                            );
                          } else {
                            // Ticking opens the details: nothing is ticked without them.
                            setDetailsFor(option);
                          }
                        }}
                      />
                      <span className={styles.badge} aria-hidden="true">
                        {badge.initials}
                      </span>
                      <span className={styles.rowText}>
                        <span className={styles.rowName}>{option.name}</span>
                        <span className={styles.rowSub}>
                          {holder
                            ? `${displayName(holder)} already holds it`
                            : details
                              ? `Role: ${roleName ?? details.role}`
                              : "Not chosen"}
                        </span>
                      </span>
                    </label>
                    <button
                      type="button"
                      className={styles.iconButton}
                      aria-label={`${option.name} details`}
                      disabled={Boolean(holder)}
                      onClick={() => setDetailsFor(option)}
                    >
                      <ChevronRightIcon size={16} aria-hidden="true" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          <p className={styles.hint}>
            {mayGoWithoutApps
              ? `They already hold apps. Choose more, or assign them to ${territory.name} with what they hold.`
              : `Only the apps ${territory.name} runs. Ticking an app opens its role and position.`}
          </p>
        </div>
        <div className={dialog.actions}>
          <Button type="button" variant="secondary" onClick={() => setStep("people")}>
            Back
          </Button>
          {sight.length > 0 ? (
            <Button type="button" onClick={() => setStep("sight")}>
              Next
            </Button>
          ) : (
            <Button
              type="button"
              isLoading={saving}
              disabled={saving || (chosenApps.length === 0 && !mayGoWithoutApps)}
              onClick={() => void onAssign()}
            >
              {saving ? "Assigning…" : `Assign (${String(chosen.length)})`}
            </Button>
          )}
        </div>
      </>
    );
  }

  return (
    <>
      {header}
      <div className={dialog.body}>
        {error && <FormBanner>{error}</FormBanner>}
        <p className={styles.hint}>
          Can see records of: {territory.name} is where they will work, so it is always seen. Tick
          any territory under it whose records they should see — that territory only, not what is
          under it.
        </p>
        {sight.map(({ app: option, rows }) => (
          <TerritoryTickList
            key={option.code}
            rows={rows}
            value={canSee[option.code] ?? []}
            onChange={(ids) => setCanSee((current) => ({ ...current, [option.code]: ids }))}
            label={`Can see ${option.name} records of`}
          />
        ))}
      </div>
      <div className={dialog.actions}>
        <Button type="button" variant="secondary" onClick={() => setStep("apps")}>
          Back
        </Button>
        {assignButton}
      </div>
    </>
  );
}

function PeopleStep({
  territory,
  candidates,
  loading,
  chosen,
  setChosen,
  query,
  setQuery,
}: {
  territory: Territory;
  candidates: TerritoryPerson[];
  loading: boolean;
  chosen: string[];
  setChosen: (update: (current: string[]) => string[]) => void;
  query: string;
  setQuery: (query: string) => void;
}) {
  const { me } = useShellContext();
  if (loading) {
    return (
      <p className={styles.hint} role="status">
        Loading people…
      </p>
    );
  }
  if (candidates.length === 0) {
    return (
      <p className={styles.empty}>
        Nobody to assign: everybody who has joined already works here with every app it runs. Invite
        people from Users first.
      </p>
    );
  }

  const needle = query.trim().toLowerCase();
  const shown = candidates.filter(
    (user) =>
      !needle ||
      displayName(user).toLowerCase().includes(needle) ||
      user.email.toLowerCase().includes(needle),
  );

  // Any role, to OTHER people (the owner, 2026-12-23): never yourself.
  const isSelf = (user: TerritoryPerson) => user.email.toLowerCase() === me.email.toLowerCase();

  function whereNow(user: TerritoryPerson): string {
    if (isSelf(user)) return "This is you — somebody else gives you apps";
    if (user.other_places.length > 0) {
      return `Works at ${user.other_places.join(", ")} — remove them there first`;
    }
    if (user.apps_not_run_here.length > 0) {
      const held = user.apps_not_run_here.join(", ");
      return `Holds ${held}, which ${user.apps_not_run_here.length === 1 ? "doesn't" : "don't"} run here`;
    }
    if (user.places.some((place) => place.id === territory.id)) {
      return `Works here · holds ${user.apps.join(", ")}`;
    }
    return user.apps.length > 0 ? `Holds ${user.apps.join(", ")} · not placed yet` : "No apps yet";
  }

  return (
    <>
      <label className={styles.search}>
        <SearchIcon size={16} aria-hidden="true" />
        <span className={styles.visuallyHidden}>Search people</span>
        <input
          type="search"
          placeholder="Search people"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>

      <ul className={styles.list} aria-label={`People who can work at ${territory.name}`}>
        {shown.map((user) => {
          const ticked = chosen.includes(user.id);
          // One territory per person, holding only apps it runs.
          const blocked =
            isSelf(user) || user.other_places.length > 0 || user.apps_not_run_here.length > 0;
          return (
            <li key={user.id} className={styles.row} data-chosen={ticked ? "" : undefined}>
              <label className={styles.rowLabel} aria-disabled={blocked ? "true" : undefined}>
                <input
                  type="checkbox"
                  checked={ticked}
                  disabled={blocked}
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
        {shown.length === 0 && <li className={styles.hint}>Nobody matches “{query.trim()}”.</li>}
      </ul>

      <p className={styles.hint}>
        Next, choose the apps they get here. A person works at one territory only: somebody working
        elsewhere is removed there first.
      </p>
    </>
  );
}
