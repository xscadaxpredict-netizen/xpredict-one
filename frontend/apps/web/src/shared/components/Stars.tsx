/**
 * STARS (the owner, 2026-12-19): a vendor's rating, shown, and the 1-5 picker
 * used to give one. Half stars when shown (4.5); whole stars when given.
 */

import { StarIcon } from "lucide-react";

const ON = "var(--color-warning-500, #f59e0b)";
const OFF = "var(--color-border-strong, #d1d5db)";

/** A rating shown: "★★★★☆ 4.3 (12)"; "No ratings yet" when there are none. */
export function Stars({
  value,
  count,
  size = 14,
  showCount = true,
}: {
  value: number | null | undefined;
  count?: number;
  size?: number;
  showCount?: boolean;
}) {
  if (!value || (count !== undefined && count === 0)) {
    return <span style={{ color: "var(--color-text-3)", fontSize: "var(--text-xs)" }}>No ratings yet</span>;
  }
  const rounded = Math.round(value * 2) / 2;
  return (
    <span
      style={{ display: "inline-flex", alignItems: "center", gap: 2, whiteSpace: "nowrap" }}
      aria-label={`Rated ${value.toFixed(1)} out of 5${count ? ` from ${String(count)} ratings` : ""}`}
    >
      {[1, 2, 3, 4, 5].map((n) => {
        const fill = rounded >= n ? 1 : rounded >= n - 0.5 ? 0.5 : 0;
        return (
          <span key={n} aria-hidden="true" style={{ position: "relative", width: size, height: size }}>
            <StarIcon size={size} color={OFF} style={{ position: "absolute", inset: 0 }} />
            {fill > 0 && (
              <span style={{ position: "absolute", inset: 0, width: `${String(fill * 100)}%`, overflow: "hidden" }}>
                <StarIcon size={size} color={ON} fill={ON} />
              </span>
            )}
          </span>
        );
      })}
      <span style={{ marginLeft: 4, fontSize: "var(--text-xs)", color: "var(--color-text-2)" }}>
        {value.toFixed(1)}
        {showCount && count ? ` (${String(count)})` : ""}
      </span>
    </span>
  );
}

/** The 1-5 picker used to give a rating. */
export function StarPicker({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (n: number) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} style={{ display: "inline-flex", gap: 2 }}>
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          aria-label={`${String(n)} star${n === 1 ? "" : "s"}`}
          onClick={() => onChange(n)}
          style={{ border: 0, background: "none", padding: 2, cursor: "pointer", lineHeight: 0 }}
        >
          <StarIcon size={22} color={value >= n ? ON : OFF} fill={value >= n ? ON : "none"} />
        </button>
      ))}
    </div>
  );
}
