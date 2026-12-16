/**
 * THE ROLE BUILDER'S GRID (C72 piece 5): one card per module, one row per page
 * or tab, columns Full / View / Create / Edit / Delete / Others; "More
 * Permissions" opens a row's special actions underneath. A dash: the page has
 * no such action.
 *
 * Born in the Admin panel's New Role; moved here when DMS settings -> Roles
 * became its second user (2026-11-28, the rule of two), so both apps draw the
 * same grid with the same rules.
 *
 * THE RULES, AS YOU CLICK (C79 rule 5): ticking anything ticks the row's
 * View; unticking View clears the row; Full ticks or clears the whole row.
 * The server checks all of them again.
 *
 * THE GRID IS THE SERVER'S SECTION TREE (`role-builder/`), never a list typed
 * in a screen: a new page or action appears with its migration.
 */

import { useState } from "react";

import styles from "./RolePermissionGrid.module.css";

/** One thing a page lets you do -- the server's `_BuilderActionSerializer`. */
export interface RoleGridAction {
  /** "view", "create", "update", "delete", or a special one: "assign_app". */
  code: string;
  /** What the grid shows: "View", "Edit", "Assign app". */
  name: string;
  /** "basic": the fixed columns. "special": More Permissions. */
  kind: "basic" | "special";
  /** The permission it grants: "dms.enquiry.view". */
  permission: string;
  /**
   * Only for the whole organisation (2026-12-16): a role holding it is never
   * given below the organisation. The row says so under its name.
   */
  organisation_only?: boolean;
}

/** One row: a page or a tab. */
export interface RoleGridRow {
  code: string;
  name: string;
  actions: RoleGridAction[];
}

/** One card: a module of the app. */
export interface RoleGridModule {
  code: string;
  name: string;
  rows: RoleGridRow[];
}

/** The fixed columns, in order. "update" is shown as Edit, as Zoho does. */
const COLUMNS = [
  { code: "view", label: "View" },
  { code: "create", label: "Create" },
  { code: "update", label: "Edit" },
  { code: "delete", label: "Delete" },
] as const;

function permissionsOf(row: RoleGridRow): string[] {
  return row.actions.map((action) => action.permission);
}

function viewOf(row: RoleGridRow): string | undefined {
  return row.actions.find((action) => action.code === "view")?.permission;
}

/** How many permissions the grid offers in all: "3 of 57 selected". */
export function rolePermissionCount(modules: RoleGridModule[]): number {
  return modules.reduce(
    (sum, module) => sum + module.rows.reduce((n, row) => n + row.actions.length, 0),
    0,
  );
}

interface RolePermissionGridProps {
  modules: RoleGridModule[];
  /** The permission codes ticked. */
  held: Set<string>;
  onChange: (next: Set<string>) => void;
}

export function RolePermissionGrid({ modules, held, onChange }: RolePermissionGridProps) {
  const [open, setOpen] = useState<Record<string, boolean>>({});

  /** Rule 5: ticking anything ticks View; unticking View clears the row. */
  function toggle(row: RoleGridRow, action: RoleGridAction) {
    const next = new Set(held);
    if (next.has(action.permission)) {
      if (action.code === "view") {
        permissionsOf(row).forEach((code) => next.delete(code));
      } else {
        next.delete(action.permission);
      }
    } else {
      next.add(action.permission);
      const view = viewOf(row);
      if (view) next.add(view);
    }
    onChange(next);
  }

  /** Full: the whole row on, or off if it is all on already. */
  function toggleFull(row: RoleGridRow) {
    const next = new Set(held);
    const all = permissionsOf(row);
    const allOn = all.every((code) => next.has(code));
    all.forEach((code) => (allOn ? next.delete(code) : next.add(code)));
    onChange(next);
  }

  return (
    <>
      {modules.map((module) => (
        <section key={module.code} aria-label={module.name} className={styles.moduleCard}>
          <h3 className={styles.moduleTitle}>{module.name}</h3>
          <div className={styles.tableScroll}>
            <table className={styles.grid}>
              <thead>
                <tr>
                  <th scope="col" className={styles.particulars}>
                    Particulars
                  </th>
                  <th scope="col" className={styles.tick}>
                    Full
                  </th>
                  {COLUMNS.map((column) => (
                    <th key={column.code} scope="col" className={styles.tick}>
                      {column.label}
                    </th>
                  ))}
                  <th scope="col" className={styles.others}>
                    Others
                  </th>
                </tr>
              </thead>
              {module.rows.map((row) => (
                <GridRow
                  key={row.code}
                  row={row}
                  held={held}
                  open={!!open[row.code]}
                  onToggle={(action) => toggle(row, action)}
                  onFull={() => toggleFull(row)}
                  onOpen={() =>
                    setOpen((current) => ({ ...current, [row.code]: !current[row.code] }))
                  }
                />
              ))}
            </table>
          </div>
        </section>
      ))}
    </>
  );
}

interface GridRowProps {
  row: RoleGridRow;
  held: Set<string>;
  open: boolean;
  onToggle: (action: RoleGridAction) => void;
  onFull: () => void;
  onOpen: () => void;
}

/** One page or tab: its ticks, and its special actions when opened. */
function GridRow({ row, held, open, onToggle, onFull, onOpen }: GridRowProps) {
  const all = permissionsOf(row);
  const specials = row.actions.filter((action) => action.kind === "special");
  const specialsHeld = specials.filter((action) => held.has(action.permission)).length;
  const panelId = `more-${row.code}`;
  // Which of its actions only the whole organisation may hold (2026-12-16).
  const orgOnly = row.actions
    .filter((action) => action.organisation_only)
    .map((action) => COLUMNS.find((column) => column.code === action.code)?.label ?? action.name);

  return (
    <tbody className={styles.rowGroup}>
      <tr>
        <th scope="row" className={styles.particulars}>
          {row.name}
          {orgOnly.length > 0 && (
            <span className={styles.orgOnly}>
              Organisation only: {orgOnly.join(", ")}
            </span>
          )}
        </th>
        <td className={styles.tick}>
          <input
            type="checkbox"
            checked={all.every((code) => held.has(code))}
            onChange={onFull}
            aria-label={`Full access to ${row.name}`}
          />
        </td>
        {COLUMNS.map((column) => {
          const action = row.actions.find((a) => a.kind === "basic" && a.code === column.code);
          return (
            <td key={column.code} className={styles.tick}>
              {action ? (
                <input
                  type="checkbox"
                  checked={held.has(action.permission)}
                  onChange={() => onToggle(action)}
                  aria-label={`${column.label} ${row.name}`}
                />
              ) : (
                <span className={styles.none} title="This page has no such action">
                  <span aria-hidden="true">—</span>
                  <span className={styles.visuallyHidden}>Not available</span>
                </span>
              )}
            </td>
          );
        })}
        <td className={styles.others}>
          {specials.length > 0 ? (
            <button
              type="button"
              className={styles.more}
              aria-expanded={open}
              aria-controls={panelId}
              onClick={onOpen}
            >
              More Permissions{specialsHeld > 0 ? ` (${String(specialsHeld)})` : ""}
              <svg
                width="14"
                height="14"
                viewBox="0 0 24 24"
                aria-hidden="true"
                focusable="false"
                className={styles.chevron}
                data-open={open || undefined}
              >
                <path
                  d="M6 9l6 6 6-6"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
          ) : (
            <span className={styles.none} aria-hidden="true">
              —
            </span>
          )}
        </td>
      </tr>
      {open && specials.length > 0 && (
        <tr id={panelId}>
          <td colSpan={7} className={styles.specialsCell}>
            <div
              className={styles.specials}
              role="group"
              aria-label={`More permissions for ${row.name}`}
            >
              {specials.map((action) => (
                <label key={action.code} className={styles.special}>
                  <input
                    type="checkbox"
                    checked={held.has(action.permission)}
                    onChange={() => onToggle(action)}
                  />
                  {action.name}
                </label>
              ))}
            </div>
          </td>
        </tr>
      )}
    </tbody>
  );
}
