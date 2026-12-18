/**
 * A RECORD'S HISTORY AS A PASSBOOK (the owner, 2026-12-16: "how history is shown
 * in credit notes, same for payments received and payments made"). A summary of
 * the figures that matter, the actions that use what is left, then every entry
 * oldest first with its + / − amount and the balance after it. A list, not a
 * table: it has to read in a side panel.
 */

import type { ReactNode } from "react";

import styles from "./Passbook.module.css";

export interface PassbookStat {
  label: string;
  value: string;
  /** The figure to look at first (what is left). */
  highlight?: boolean;
}

export interface PassbookEntry {
  key: string;
  title: ReactNode;
  /** Date and how, on one line. */
  sub?: ReactNode;
  note?: ReactNode;
  /** Already formatted, e.g. "₹1,180.00". Leave out for a line that moves nothing. */
  amount?: string;
  /** + (in, green) or − (out, red); leave out for a plain amount with no sign. */
  direction?: "in" | "out";
  /** Already formatted, after this line. */
  balance?: string;
}

export function Passbook({
  label,
  summary,
  actions,
  entries,
  empty,
}: {
  label: string;
  summary: PassbookStat[];
  actions?: ReactNode;
  entries: PassbookEntry[];
  empty?: ReactNode;
}) {
  return (
    <div>
      <dl className={styles.summary} aria-label={`${label} summary`}>
        {summary.map((stat) => (
          <div key={stat.label} className={`${styles.stat} ${stat.highlight ? styles.left : ""}`}>
            <dt>{stat.label}</dt>
            <dd>{stat.value}</dd>
          </div>
        ))}
      </dl>

      {actions && <div className={styles.actions}>{actions}</div>}

      <ol className={styles.list} aria-label={`${label} history`}>
        {entries.map((entry) => (
          <li key={entry.key} className={styles.entry}>
            <div className={styles.what}>
              <div className={styles.title}>{entry.title}</div>
              {entry.sub && <div className={styles.sub}>{entry.sub}</div>}
              {entry.note && <div className={styles.sub}>{entry.note}</div>}
            </div>
            {(entry.amount || entry.balance) && (
              <div className={styles.money}>
                {entry.amount && (
                  <div
                    className={
                      entry.direction === "out"
                        ? styles.minus
                        : entry.direction === "in"
                          ? styles.plus
                          : styles.plain
                    }
                  >
                    {entry.direction === "out" ? "− " : entry.direction === "in" ? "+ " : ""}
                    {entry.amount}
                  </div>
                )}
                {entry.balance && <div className={styles.balance}>Balance {entry.balance}</div>}
              </div>
            )}
          </li>
        ))}
      </ol>
      {empty && <p className={styles.empty}>{empty}</p>}
    </div>
  );
}

/** A button in the passbook's actions row; `primary` for the main one. */
export function PassbookAction({
  primary,
  onClick,
  children,
}: {
  primary?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      className={`${styles.action} ${primary ? styles.primary : ""}`}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
