/**
 * THE CREDIT PERIOD (the owner, 2026-12-19): any number of days -- 20, 25 -- with
 * quick picks for the usual ones. Empty = not set (due on receipt). Used on the
 * vendor form (the vendor's default) and the purchase-order form (this order's).
 */

import { formPageStyles as page } from "@xpredict/ui";

const QUICK = [0, 15, 30, 45, 60];

/** "Due on receipt", "20 days", or "" when not set. */
export function creditLabel(days: number | null | undefined): string {
  if (days === null || days === undefined) return "";
  return days === 0 ? "Due on receipt" : `${String(days)} days`;
}

export function CreditDaysField({
  id,
  value,
  onChange,
}: {
  id: string;
  value: number | null;
  onChange: (days: number | null) => void;
}) {
  return (
    <div>
      <input
        id={id}
        type="number"
        min={0}
        max={365}
        className={page.input}
        placeholder="Days, e.g. 20"
        value={value ?? ""}
        onChange={(e) => {
          const raw = e.target.value;
          if (raw === "") return onChange(null);
          const n = Math.max(0, Math.min(365, Math.floor(Number(raw))));
          onChange(Number.isFinite(n) ? n : null);
        }}
      />
      <div style={{ display: "flex", flexWrap: "wrap", gap: 4, marginTop: 4 }}>
        {QUICK.map((d) => (
          <button
            key={d}
            type="button"
            onClick={() => onChange(d)}
            aria-pressed={value === d}
            style={{
              border: "1px solid var(--color-border)",
              background: value === d ? "var(--color-primary-50, var(--color-surface-2))" : "var(--color-surface)",
              color: "var(--color-text-2)",
              borderRadius: "var(--radius-sm)",
              padding: "0 var(--space-2)",
              fontSize: "var(--text-xs)",
              cursor: "pointer",
            }}
          >
            {d === 0 ? "On receipt" : `${String(d)} days`}
          </button>
        ))}
      </div>
    </div>
  );
}

export const PRIORITY_LABEL: Record<string, string> = {
  HIGH: "High",
  NORMAL: "Normal",
  LOW: "Low",
};
