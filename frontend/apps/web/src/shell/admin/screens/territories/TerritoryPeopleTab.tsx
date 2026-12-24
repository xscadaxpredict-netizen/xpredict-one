/**
 * A territory's PEOPLE tab (the owner, 2026-11-24), PER APP since T3: an App
 * dropdown of the apps running here (the owner, 2026-12-14: a dropdown, not a
 * row of buttons), then who works AT this territory in that
 * app -- not under it -- with their role there, and where else they work in it.
 *
 *   + Assign users -- seats the chosen people here AND gives them apps, each
 *                    with its role and position (the owner, 2026-12-22: the
 *                    one door through which apps are given)
 *   each row's ⋮   -- Edit what they can see (T4b), Remove from territory
 *
 * NO MOVE (the owner, 2026-12-15): one territory per person; to go elsewhere
 * somebody is removed, then assigned at the other territory.
 *
 * Placing people gives them apps, so it needs both acts' permissions,
 * `admin.territory.assign_people` and `admin.user.assign_app` (Organisation
 * admin holds both); greyed without them. The Admin panel's own
 * people -- its admins, here or at the organisation (TB1: territory admins) --
 * are listed wherever it runs; their role is given on Admins and Roles, and
 * their row's ⋮ edits whose people they manage ("Can manage people of").
 *
 * REMOVE REACHES ONLY PEOPLE UNDER YOU (the owner, 2026-12-23), as the Users
 * page: it takes every app they hold, an Admin panel role included.
 */

import { useState } from "react";
import {
  asProblem,
  hasLocation,
  useTerritoryPeople,
  type TerritoryApp,
  type TerritoryPerson,
  type Tree,
  type TreeNode,
} from "@xpredict/api-client";
import { ErrorState, RowMenu } from "@xpredict/ui";
import { SearchIcon } from "lucide-react";

import { useAccess } from "../../../access";
import { useShellContext } from "../../../context";
import { whyNotActOn } from "../../administers";
import pickerStyles from "../../components/RolePicker.module.css";
import { AssignPeopleDialog } from "./AssignPeopleDialog";
import { CanSeeDialog } from "./CanSeeDialog";
import { personName, RemovePersonDialog } from "./PersonPlaceDialogs";
import styles from "./TerritoryPeople.module.css";

const ADMIN_PANEL = "admin";

interface TerritoryPeopleTabProps {
  node: TreeNode;
  tree: Tree;
}

/** The apps whose people this box can list: what runs here, the Admin panel included (TB1). */
function appsOf(node: TreeNode): TerritoryApp[] {
  return node.territory.apps;
}

export function TerritoryPeopleTab({ node, tree }: TerritoryPeopleTabProps) {
  const { territory } = node;
  const apps = appsOf(node);
  const [chosen, setChosen] = useState<string>(
    () => (apps.find((app) => app.code === "dms") ?? apps[0])?.code ?? "",
  );
  // A switched-off app's button goes; fall back to the first that is left.
  const app = apps.find((option) => option.code === chosen) ?? apps[0];

  if (!app) {
    return (
      <div className={styles.tab}>
        <p className={styles.empty}>
          No app runs at {territory.name} yet, so nobody can be placed here. Assign one in the
          Apps tab.
        </p>
      </div>
    );
  }

  return (
    <div className={styles.tab}>
      <div className={pickerStyles.field}>
        <label className={pickerStyles.label} htmlFor="territory-people-app">
          App
        </label>
        <select
          id="territory-people-app"
          className={pickerStyles.select}
          value={app.code}
          onChange={(event) => setChosen(event.target.value)}
        >
          {apps.map((option) => (
            <option key={option.code} value={option.code}>
              {option.name}
            </option>
          ))}
        </select>
      </div>
      {/* Remounted per app, so a search or an open dialog never carries over. */}
      <AppPeople key={app.code} node={node} tree={tree} app={app} />
    </div>
  );
}

function AppPeople({ node, tree, app }: { node: TreeNode; tree: Tree; app: TerritoryApp }) {
  const { territory } = node;
  const { data: people, isPending, isError, error, refetch } = useTerritoryPeople(
    territory.id,
    app.code,
  );
  const readOnly = app.code === ADMIN_PANEL;
  const access = useAccess();
  const mayAssign =
    access.can("admin.territory.assign_people") && access.can("admin.user.assign_app");
  const located = hasLocation(territory);
  const canPlace = mayAssign && !readOnly && located;
  const whyNot = readOnly
    ? "Admin panel roles are given on Admins and Roles"
    : !located
    ? `${territory.name} has no location yet. Assign it to one in Geography first`
    : "Your role does not let you place people and give them apps";
  const [assigning, setAssigning] = useState(false);
  const [query, setQuery] = useState("");

  const needle = query.trim().toLowerCase();
  const shown = people?.filter(
    (person) =>
      !needle ||
      personName(person).toLowerCase().includes(needle) ||
      person.email.toLowerCase().includes(needle),
  );

  return (
    <>
      <div className={styles.toolbar}>
        <label className={styles.search}>
          <SearchIcon size={16} aria-hidden="true" />
          <span className={styles.visuallyHidden}>Search people here</span>
          <input
            type="search"
            placeholder="Search people here"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <button
          type="button"
          className={styles.assign}
          aria-disabled={canPlace ? undefined : "true"}
          title={canPlace ? undefined : whyNot}
          onClick={() => canPlace && setAssigning(true)}
        >
          + Assign users
        </button>
      </div>

      <p className={styles.caption}>{captionFor(node, app)}</p>

      {isPending && <p className={styles.caption}>Loading people…</p>}
      {isError && (
        <ErrorState
          title="Could not load the people here"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {shown && people && (
        <>
          {people.length === 0 ? (
            <p className={styles.empty}>
              Nobody works at {territory.name} in {app.name} yet.
            </p>
          ) : shown.length === 0 ? (
            <p className={styles.empty}>Nobody here matches “{query.trim()}”.</p>
          ) : (
            <ul
              className={styles.list}
              aria-label={`People at ${territory.name} in ${app.name}`}
            >
              {shown.map((person) => (
                <PersonRow
                  key={person.id}
                  node={node}
                  tree={tree}
                  app={app}
                  person={person}
                  canPlace={canPlace}
                  canTick={mayAssign}
                  whyNot={whyNot}
                />
              ))}
            </ul>
          )}
        </>
      )}

      {assigning && (
        <AssignPeopleDialog
          territory={territory}
          app={app}
          tree={tree}
          open
          onOpenChange={(open) => !open && setAssigning(false)}
        />
      )}
    </>
  );
}

function captionFor(node: TreeNode, app: TerritoryApp): string {
  const { territory } = node;
  if (app.code === ADMIN_PANEL) {
    return territory.is_root
      ? "Admins at the organisation. Their roles are given on Admins and Roles."
      : `Territory admins at ${territory.name}: they manage its people and the territories ticked for them. Their roles are given on Admins and Roles.`;
  }
  // The apps whose records follow the place and ticks given here. The others
  // read DMS's until they have their own.
  if (app.code !== "dms" && app.code !== "sms") return `Placed at ${territory.name} in ${app.name}.`;
  // EXACT SIGHT (T4): their place, plus only what is ticked for them under it.
  return territory.is_root
    ? `Placed at the organisation in ${app.name}. They see its own records, and the territories ticked for them.`
    : `Placed at ${territory.name} in ${app.name}. They see its records${
        node.below > 0 ? ", and the territories ticked for them under it" : ""
      }.`;
}

interface PersonRowProps {
  node: TreeNode;
  tree: Tree;
  app: TerritoryApp;
  person: TerritoryPerson;
  canPlace: boolean;
  /** May edit "Can see records of" / "Can manage people of" at all. */
  canTick: boolean;
  whyNot: string;
}

function PersonRow({ node, tree, app, person, canPlace, canTick, whyNot }: PersonRowProps) {
  const [opened, setOpened] = useState<"see" | "remove" | null>(null);
  const { me, membership } = useShellContext();
  const { territory } = node;
  const name = personName(person);
  // AN ADMIN PANEL ROLE AT THE ORGANISATION stays there: unassign it first
  // (the server refuses a role for the whole organisation leaving it; TB1).
  const holdsAdminPanel = person.apps.includes("Admin panel") && territory.is_root;
  // THE ADMIN PANEL'S OWN TICKS (TB1): whose people a territory admin manages.
  const isAdminApp = app.code === ADMIN_PANEL;
  const tickLabel = isAdminApp ? "Edit whose people they manage" : "Edit what they can see";
  // A territory admin's own ticks are set from above; another admin at their
  // own territory is a peer, changed from above too (TB1). The server decides.
  const isSelf = person.email.toLowerCase() === me.email.toLowerCase();
  const isPeer =
    membership.territory_admin &&
    membership.territory?.id === territory.id &&
    person.apps.includes("Admin panel") &&
    !isSelf;
  const tickBlocked = !canTick
    ? `${whyNot}.`
    : membership.territory_admin && isSelf
      ? "Set by somebody above you."
      : isPeer
        ? "Only somebody above you can change another admin at your territory."
        : null;
  // Remove takes everything they hold, so only from people under you.
  const notUnder = whyNotActOn(person);

  return (
    <li className={styles.row}>
      <span className={styles.badge} aria-hidden="true">
        {initialsOf(person)}
      </span>
      <span className={styles.text}>
        <span className={styles.name}>{name}</span>
        <span className={styles.sub}>
          {person.email}
          {person.other_places.length > 0 && ` · also at ${person.other_places.join(", ")}`}
          {person.can_see.length > 0 &&
            ` · sees ${person.can_see.map((place) => place.name).join(", ")}`}
        </span>
      </span>
      {person.access_status === "disabled" && (
        <span className={styles.off}>{app.name} off</span>
      )}
      <span className={styles.role}>{person.role?.name ?? "—"}</span>
      <RowMenu
        label={`More actions for ${name}`}
        items={[
          {
            label: tickLabel,
            disabled: tickBlocked !== null,
            onSelect: () => setOpened("see"),
          },
          {
            label: "Remove from territory",
            danger: true,
            disabled: !canPlace || holdsAdminPanel || notUnder !== null,
            onSelect: () => setOpened("remove"),
          },
        ]}
        note={
          tickBlocked ??
          (!canPlace
            ? `${whyNot}.`
            : person.why_not === "self"
              ? "You cannot remove yourself. Ask somebody above you."
            : notUnder
              ? `You cannot remove them. ${notUnder}`
            : holdsAdminPanel
              ? "They hold an Admin panel role at the organisation — unassign it before removing them."
              : undefined)
        }
      />

      {opened === "see" && (
        <CanSeeDialog
          app={app}
          person={person}
          tree={tree}
          open
          onOpenChange={(open) => !open && setOpened(null)}
        />
      )}
      {opened === "remove" && (
        <RemovePersonDialog
          territory={territory}
          app={app}
          person={person}
          open
          onOpenChange={(open) => !open && setOpened(null)}
        />
      )}
    </li>
  );
}

function initialsOf(person: TerritoryPerson): string {
  const letters = [person.first_name, person.last_name]
    .map((part) => part.trim().charAt(0))
    .filter(Boolean);
  return (letters.length > 0 ? letters.join("") : person.email.slice(0, 2)).toUpperCase();
}
