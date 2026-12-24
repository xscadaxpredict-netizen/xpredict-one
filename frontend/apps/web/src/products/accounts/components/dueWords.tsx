/**
 * WHEN A BILL IS DUE (the owner, 2026-12-19): the date sums and the tag shown on
 * the Bills list, the bill panel and the Payment Planner -- red when overdue,
 * amber within a week, grey later.
 */

/** An ISO date plus some days. */
export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

/** Whole days from one ISO date to another. */
export function daysBetween(from: string, to: string): number {
  const a = new Date(`${from}T00:00:00`).getTime();
  const b = new Date(`${to}T00:00:00`).getTime();
  return Math.round((b - a) / 86_400_000);
}

export function dueText(daysLeft: number): string {
  if (daysLeft < 0) return `Overdue by ${String(-daysLeft)} day${daysLeft === -1 ? "" : "s"}`;
  if (daysLeft === 0) return "Due today";
  return `${String(daysLeft)} day${daysLeft === 1 ? "" : "s"} left`;
}

/** The days-left tag; nothing when nothing is owed. */
export function DueTag({ daysLeft }: { daysLeft: number | null | undefined }) {
  if (daysLeft === null || daysLeft === undefined) return null;
  const tone =
    daysLeft < 0
      ? { background: "var(--color-danger-50)", color: "var(--color-danger-700)" }
      : daysLeft <= 7
        ? { background: "var(--color-warning-50)", color: "var(--color-warning-700)" }
        : { background: "var(--color-surface-2)", color: "var(--color-text-2)" };
  return (
    <span
      style={{
        ...tone,
        display: "inline-block",
        padding: "1px var(--space-2)",
        borderRadius: "var(--radius-sm)",
        fontSize: "var(--text-xs)",
        whiteSpace: "nowrap",
      }}
    >
      {dueText(daysLeft)}
    </span>
  );
}
