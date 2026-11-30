/**
 * A side panel's tab row that never scrolls sideways (the owner, 2026-11-30):
 * the tabs that fit are shown, and the rest go into a ⋮ menu at the end of the
 * row. The open tab is always shown -- picked from the menu, it takes the last
 * place in the row -- so nobody loses track of where they are.
 *
 * How it measures: every tab is also drawn, invisibly, in one unbroken row;
 * where each one's right edge falls says how many fit in the row's width (a
 * ResizeObserver keeps that width current). Where nothing is laid out -- jsdom,
 * or before the first paint -- every tab is shown.
 *
 * One caller today (the company panel); it moves to `packages/ui` when a second
 * panel needs it.
 */

import { useLayoutEffect, useRef, useState } from "react";
import { RowMenu, recordPanelStyles as panel } from "@xpredict/ui";

import styles from "../screens/Sales.module.css";

export interface TabSpec<T extends string> {
  id: T;
  label: string;
}

/** Room kept for the ⋮ button once something overflows (its 32px and a gap). */
const MENU_ROOM = 40;

interface OverflowTabsProps<T extends string> {
  tabs: TabSpec<T>[];
  current: T;
  onSelect: (id: T) => void;
  /** Names the tab list: "Acme Foods details". */
  label: string;
  /** Prefix for the tab and tab-panel ids: `company` -> `company-tab-details`. */
  idPrefix: string;
}

export function OverflowTabs<T extends string>({
  tabs,
  current,
  onSelect,
  label,
  idPrefix,
}: OverflowTabsProps<T>) {
  const stripRef = useRef<HTMLDivElement>(null);
  const measureRef = useRef<HTMLDivElement>(null);
  const [rightEdges, setRightEdges] = useState<number[]>([]);
  const [width, setWidth] = useState(0);

  useLayoutEffect(() => {
    const strip = stripRef.current;
    const measure = measureRef.current;
    if (!strip || !measure) return;
    const read = () => {
      setWidth(strip.clientWidth);
      setRightEdges(
        Array.from(measure.children, (child) => {
          const el = child as HTMLElement;
          return el.offsetLeft + el.offsetWidth;
        }),
      );
    };
    read();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(read);
    observer.observe(strip);
    return () => observer.disconnect();
  }, [tabs]);

  const { shown, hidden } = fitTabs(tabs, current, rightEdges, width);

  return (
    <div ref={stripRef} className={styles.tabStrip}>
      <div
        className={`${panel.tabs} ${styles.tabStripList}`}
        role="tablist"
        aria-label={label}
      >
        {shown.map(({ id, label: text }) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`${idPrefix}-tab-${id}`}
            aria-selected={current === id}
            aria-controls={`${idPrefix}-panel-${id}`}
            className={panel.tab}
            onClick={() => onSelect(id)}
          >
            {text}
          </button>
        ))}
      </div>

      {hidden.length > 0 && (
        <div className={styles.tabStripMenu}>
          <RowMenu
            label="More tabs"
            items={hidden.map(({ id, label: text }) => ({ label: text, onSelect: () => onSelect(id) }))}
          />
        </div>
      )}

      {/* Every tab in one row, never seen or read out: only measured. */}
      <div ref={measureRef} className={styles.tabStripMeasure} aria-hidden="true">
        {tabs.map(({ id, label: text }) => (
          <span key={id} className={panel.tab}>
            {text}
          </span>
        ))}
      </div>
    </div>
  );
}

/**
 * Which tabs show and which go into the ⋮ menu, from where each tab's right
 * edge falls in one unbroken row and how wide the row is.
 *
 * - Nothing measured (width 0, or no edges yet): every tab shows.
 * - Everything fits: every tab shows, no menu.
 * - Otherwise: as many as fit beside the menu, in order; if the open tab is not
 *   among them it takes the last place. The rest, in order, go into the menu.
 */
export function fitTabs<T extends { id: string }>(
  tabs: T[],
  current: string,
  rightEdges: number[],
  width: number,
): { shown: T[]; hidden: T[] } {
  const last = rightEdges[tabs.length - 1];
  if (width <= 0 || last === undefined || last === 0 || last <= width) {
    return { shown: tabs, hidden: [] };
  }

  const room = width - MENU_ROOM;
  // Each tab's own width, its gap included: the distance between right edges.
  const widths = rightEdges.map((edge, i) => edge - (i === 0 ? 0 : (rightEdges[i - 1] ?? 0)));
  const openIndex = tabs.findIndex((tab) => tab.id === current);

  let fit = rightEdges.filter((edge) => edge <= room).length;
  let shown = tabs.slice(0, Math.max(1, fit));
  if (openIndex >= fit) {
    // The open tab is in the menu: it takes the last place, giving up as many
    // tabs before it as its own width needs (never fewer than none).
    const openWidth = widths[openIndex] ?? 0;
    while (fit > 0 && (rightEdges[fit - 1] ?? 0) + openWidth > room) fit -= 1;
    shown = [...tabs.slice(0, fit), tabs[openIndex]!];
  }
  const hidden = tabs.filter((tab) => !shown.includes(tab));
  return { shown, hidden };
}
