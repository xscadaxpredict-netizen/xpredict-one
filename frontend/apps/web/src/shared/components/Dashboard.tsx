/**
 * AN APP'S DASHBOARD (2026-12-24): what every app's Dashboard is built from -- tiles
 * (a number that opens the list behind it), panels (a short table), and a badge for the
 * part of a number that needs somebody.
 */

import { useId, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { listPageStyles as listStyles } from "@xpredict/ui";

import styles from "./Dashboard.module.css";

export { styles as dashboardStyles };

export function DashboardTiles({ children }: { children: ReactNode }) {
  return <div className={styles.tiles}>{children}</div>;
}

export function DashboardTile({
  label,
  value,
  footer,
  icon,
  tone,
  to,
}: {
  label: string;
  value: string;
  footer: ReactNode;
  icon: ReactNode;
  tone: "blue" | "green" | "amber" | "purple";
  /** The list behind the number; none when the person cannot open it. */
  to?: string;
}) {
  const footerId = useId();
  const inside = (
    <>
      <div className={styles.tileHead}>
        <span className={styles.tileLabel}>{label}</span>
        <span className={styles.tileIcon} data-tone={tone} aria-hidden="true">
          {icon}
        </span>
      </div>
      <div className={styles.tileValue}>{value}</div>
      <div className={styles.tileFooter} id={footerId}>
        {footer}
      </div>
    </>
  );
  if (!to) return <div className={styles.tile}>{inside}</div>;
  return (
    <Link
      to={to}
      className={styles.tile}
      aria-label={`${label}: ${value}`}
      aria-describedby={footerId}
    >
      {inside}
    </Link>
  );
}

/** "2 overdue" -- nothing at all when the count is 0. */
export function CountBadge({
  count,
  word,
  tone = "warning",
}: {
  count: number;
  word: string;
  tone?: "warning" | "danger";
}) {
  if (!count) return null;
  return (
    <span className={styles.badge} data-tone={tone}>
      {count} {word}
    </span>
  );
}

export function DashboardPanels({ children }: { children: ReactNode }) {
  return <div className={styles.panels}>{children}</div>;
}

/** A titled short table; `empty` replaces it when there are no rows. */
export function DashboardPanel({
  title,
  head,
  isEmpty,
  empty,
  children,
}: {
  title: string;
  head: ReactNode;
  isEmpty: boolean;
  empty: string;
  /** The body's rows. */
  children: ReactNode;
}) {
  const titleId = useId();
  return (
    <section className={styles.panel} aria-labelledby={titleId}>
      <h2 id={titleId} className={styles.sectionTitle}>
        {title}
      </h2>
      <div className={listStyles.tableWrap}>
        {isEmpty ? (
          <p className={listStyles.empty}>{empty}</p>
        ) : (
          <table className={listStyles.table} aria-labelledby={titleId}>
            <thead>
              <tr>{head}</tr>
            </thead>
            <tbody>{children}</tbody>
          </table>
        )}
      </div>
    </section>
  );
}

/** A right-aligned number column's class, for a panel's `th` and `td`. */
export const numericCell = styles.numeric;
