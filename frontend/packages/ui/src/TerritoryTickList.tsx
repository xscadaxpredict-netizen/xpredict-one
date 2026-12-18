/**
 * "CAN SEE RECORDS OF" (T4b, the owner 2026-12-14): a tree of territories with
 * a tick box each -- what somebody sees in one app beside their place. Only
 * their own territory and what is under it is ever listed (2026-12-15,
 * `sightRows()`); somebody placed nowhere gets the `empty` line instead.
 *
 * - Their PLACE is ticked and LOCKED: always seen, by rule.
 * - A territory where the app does not run is GREYED, saying why: a tick is
 *   only ever where the app runs.
 * - A tick gives THAT TERRITORY ONLY. "and everything under it" ticks the
 *   territories under a row that exist NOW -- one added later is not.
 *
 * Two callers on arrival -- the Admin panel's territory People tab and DMS
 * settings -> Users -> Edit -- so it starts here (the rule of two). It knows
 * nothing of the API: the caller builds the rows (`sightRows()`).
 */

import styles from "./TerritoryTickList.module.css";

export interface TerritoryTickRow {
  id: string;
  label: string;
  depth: number;
  locked: boolean;
  blocked: string | null;
  below: string[];
}

export interface TerritoryTickListProps {
  rows: TerritoryTickRow[];
  /** The ticked territories (never their places). */
  value: string[];
  onChange: (value: string[]) => void;
  /** The list's accessible name: "Can see records of". */
  label: string;
  /** What to say when there are no rows -- somebody placed nowhere has nothing to tick. */
  empty?: string;
}

export function TerritoryTickList({
  rows,
  value,
  onChange,
  label,
  empty = "Place them at a territory first.",
}: TerritoryTickListProps) {
  const ticked = new Set(value);

  if (rows.length === 0) {
    return <p className={styles.empty}>{empty}</p>;
  }

  function toggle(id: string) {
    onChange(ticked.has(id) ? value.filter((one) => one !== id) : [...value, id]);
  }

  function tickWithEverythingUnder(row: TerritoryTickRow) {
    const next = new Set(value);
    if (!row.locked && !row.blocked) next.add(row.id);
    for (const id of row.below) next.add(id);
    onChange([...next]);
  }

  return (
    <ul className={styles.list} aria-label={label}>
      {rows.map((row) => {
        const disabled = row.locked || row.blocked !== null;
        return (
          <li
            key={row.id}
            className={styles.row}
            style={{ paddingLeft: `calc(var(--space-3) + ${String(row.depth)} * var(--space-4))` }}
          >
            <label className={styles.label} aria-disabled={disabled ? "true" : undefined}>
              <input
                type="checkbox"
                checked={row.locked || ticked.has(row.id)}
                disabled={disabled}
                onChange={() => toggle(row.id)}
              />
              <span className={styles.name}>{row.label}</span>
              {row.locked && <span className={styles.tag}>Their place</span>}
              {row.blocked && <span className={styles.note}>— {row.blocked}</span>}
            </label>
            {row.below.length > 0 && (
              <button
                type="button"
                className={styles.shortcut}
                onClick={() => tickWithEverythingUnder(row)}
                aria-label={`Tick ${row.label} and everything under it`}
              >
                and everything under it
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
