/**
 * "CAN SEE RECORDS OF" (T4b, the owner 2026-12-14): territories with a tick box
 * each -- what somebody sees in one app beside their place. Only their own
 * territory and what is under it is ever listed (2026-12-15, `sightRows()`);
 * somebody placed nowhere gets the `empty` line instead.
 *
 * - Their PLACE is ticked and LOCKED: always seen, by rule.
 * - A territory where the app does not run is GREYED, saying why: a tick is
 *   only ever where the app runs.
 * - A tick gives THAT TERRITORY ONLY. "and everything under it" ticks the
 *   territories under a row that exist NOW -- one added later is not.
 *
 * SECTIONED BY LOCATION (the geography tree, the owner 2026-12-22) when the
 * rows carry one: a heading per location -- in the order the rows first meet
 * it, territories with none last -- with a tick that ticks every territory
 * there that may be ticked, AS THEY ARE NOW (a territory put there later is
 * not seen until ticked: the ticks stay exact). Filtering stays by territory;
 * the location only helps to pick.
 *
 * It knows nothing of the API: the caller builds the rows (`sightRows()`).
 */

import { useEffect, useRef } from "react";

import styles from "./TerritoryTickList.module.css";

export interface TerritoryTickRow {
  id: string;
  label: string;
  depth: number;
  locked: boolean;
  blocked: string | null;
  below: string[];
  /** Where it is on the map; given, the list is sectioned by location. Null: none yet. */
  location?: { id: string; name: string } | null;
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

interface Section {
  key: string;
  name: string;
  rows: TerritoryTickRow[];
}

const NO_LOCATION = "No location";

/** Rows grouped by location, in the order first met; those with none last. */
function sectionsOf(rows: TerritoryTickRow[]): Section[] {
  const sections = new Map<string, Section>();
  for (const row of rows) {
    const key = row.location?.id ?? "";
    const section = sections.get(key) ?? {
      key,
      name: row.location?.name ?? NO_LOCATION,
      rows: [],
    };
    section.rows.push(row);
    sections.set(key, section);
  }
  const all = [...sections.values()];
  return [...all.filter((s) => s.key !== ""), ...all.filter((s) => s.key === "")];
}

const tickable = (row: TerritoryTickRow) => !row.locked && row.blocked === null;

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
    if (tickable(row)) next.add(row.id);
    for (const id of row.below) next.add(id);
    onChange([...next]);
  }

  /** Every territory in the section that may be ticked: all on, or all off. */
  function toggleSection(section: Section) {
    const ids = section.rows.filter(tickable).map((row) => row.id);
    const allOn = ids.every((id) => ticked.has(id));
    onChange(
      allOn ? value.filter((id) => !ids.includes(id)) : [...new Set([...value, ...ids])],
    );
  }

  const sectioned = rows.some((row) => row.location !== undefined);

  const rowItem = (row: TerritoryTickRow, indent: boolean) => {
    const disabled = !tickable(row);
    return (
      <li
        key={row.id}
        className={styles.row}
        style={{
          paddingLeft: `calc(var(--space-3) + ${String(indent ? row.depth : 0)} * var(--space-4))`,
        }}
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
  };

  if (!sectioned) {
    return (
      <ul className={styles.list} aria-label={label}>
        {rows.map((row) => rowItem(row, true))}
      </ul>
    );
  }

  return (
    <div className={styles.list} role="group" aria-label={label}>
      {sectionsOf(rows).map((section) => (
        <section key={section.key} className={styles.section} aria-label={section.name}>
          <SectionHead
            section={section}
            ticked={ticked}
            onToggle={() => toggleSection(section)}
          />
          <ul className={styles.sectionRows} aria-label={`Territories in ${section.name}`}>
            {section.rows.map((row) => rowItem(row, false))}
          </ul>
        </section>
      ))}
    </div>
  );
}

/** A location's heading: its name, and a tick for everything there that may be ticked. */
function SectionHead({
  section,
  ticked,
  onToggle,
}: {
  section: Section;
  ticked: Set<string>;
  onToggle: () => void;
}) {
  const ids = section.rows.filter(tickable).map((row) => row.id);
  const on = ids.filter((id) => ticked.has(id)).length;
  const box = useRef<HTMLInputElement>(null);
  const some = on > 0 && on < ids.length;

  // "Some of them" is a state a checkbox can only show from script.
  useEffect(() => {
    if (box.current) box.current.indeterminate = some;
  }, [some]);

  return (
    <label className={styles.sectionHead} aria-disabled={ids.length === 0 ? "true" : undefined}>
      <input
        ref={box}
        type="checkbox"
        checked={ids.length > 0 && on === ids.length}
        disabled={ids.length === 0}
        onChange={onToggle}
        aria-label={`Tick everything in ${section.name}`}
      />
      <span className={styles.sectionName}>{section.name}</span>
      <span className={styles.note}>
        {ids.length === 0 ? "nothing to tick" : `${String(on)} of ${String(ids.length)}`}
      </span>
    </label>
  );
}
