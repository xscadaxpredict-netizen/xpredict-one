/**
 * A VENDOR'S RATINGS TAB (the owner, 2026-12-19): its stars (average), each
 * rating with the bill it came from, and -- in Procurement -- Add rating and Edit.
 */

import { useState } from "react";

import { Stars } from "../../../shared/components/Stars";
import { RateVendorDialog } from "./RateVendorDialog";
import {
  SCORE_LABELS,
  ratingsEditable,
  useAddVendorRating,
  useUpdateVendorRating,
  useVendorRatings,
  type VendorRating,
} from "./ratings";

function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export function VendorRatingsTab({ vendorId, vendorName }: { vendorId: string; vendorName: string }) {
  const { data: ratings, isPending } = useVendorRatings(vendorId);
  const add = useAddVendorRating();
  const update = useUpdateVendorRating();
  const editable = ratingsEditable();
  const [editing, setEditing] = useState<VendorRating | null>(null);
  const [adding, setAdding] = useState(false);

  const list = ratings ?? [];
  const avg = list.length ? list.reduce((t, r) => t + Number(r.overall), 0) / list.length : 0;
  const avgOf = (key: (typeof SCORE_LABELS)[number]["key"]) =>
    list.length ? list.reduce((t, r) => t + r[key], 0) / list.length : 0;

  if (isPending) return <p>Loading ratings…</p>;

  return (
    <div style={{ display: "grid", gap: "var(--space-3)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)", flexWrap: "wrap" }}>
        {list.length > 0 && <Stars value={avg} count={list.length} size={18} />}
        {editable && (
          <button
            type="button"
            onClick={() => setAdding(true)}
            style={{
              marginLeft: "auto",
              border: "1px solid var(--color-border)",
              background: "var(--color-surface)",
              color: "inherit",
              borderRadius: "var(--radius-sm)",
              padding: "2px var(--space-2)",
              cursor: "pointer",
              fontSize: "var(--text-sm)",
            }}
          >
            Add rating
          </button>
        )}
      </div>

      {list.length > 0 && (
        <dl style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "4px var(--space-3)", margin: 0 }}>
          {SCORE_LABELS.map((s) => (
            <div key={s.key} style={{ display: "contents" }}>
              <dt style={{ color: "var(--color-text-2)", fontSize: "var(--text-sm)" }}>{s.label}</dt>
              <dd style={{ margin: 0 }}>
                <Stars value={avgOf(s.key)} showCount={false} size={12} />
              </dd>
            </div>
          ))}
        </dl>
      )}

      {list.length === 0 ? (
        <p style={{ color: "var(--color-text-3)" }}>
          No ratings yet.{" "}
          {editable ? "Add one here, or rate from a bill in Accounts." : "Rate the vendor from one of its bills."}
        </p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "var(--space-2)" }}>
          {list.map((r) => (
            <li
              key={r.id}
              style={{
                border: "1px solid var(--color-border)",
                borderRadius: "var(--radius-md, 8px)",
                padding: "var(--space-2) var(--space-3)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)", flexWrap: "wrap" }}>
                <Stars value={Number(r.overall)} showCount={false} size={14} />
                <span style={{ fontSize: "var(--text-xs)", color: "var(--color-text-3)" }}>
                  {r.bill_no ? `Bill ${r.bill_no}` : "No bill"}
                  {r.po_no ? ` · ${r.po_no}` : ""} · {shortDate(r.updated_at)}
                </span>
                {editable && (
                  <button
                    type="button"
                    onClick={() => setEditing(r)}
                    style={{
                      marginLeft: "auto",
                      border: 0,
                      background: "none",
                      color: "var(--color-primary-600)",
                      cursor: "pointer",
                      fontSize: "var(--text-sm)",
                    }}
                  >
                    Edit
                  </button>
                )}
              </div>
              <div style={{ fontSize: "var(--text-xs)", color: "var(--color-text-2)", marginTop: 2 }}>
                Quality {r.quality} · Delivery {r.delivery} · Price {r.price} · Service {r.service}
              </div>
              {r.comment && <p style={{ margin: "4px 0 0", fontSize: "var(--text-sm)" }}>{r.comment}</p>}
            </li>
          ))}
        </ul>
      )}

      <RateVendorDialog
        open={adding || editing !== null}
        vendorName={vendorName}
        about={editing?.bill_no ? `From bill ${editing.bill_no}` : undefined}
        existing={editing}
        pending={add.isPending || update.isPending}
        onClose={() => {
          setAdding(false);
          setEditing(null);
        }}
        onSave={(scores, done) => {
          if (editing) update.mutate({ ratingId: editing.id, scores }, done);
          else add.mutate({ vendorId, scores }, done);
        }}
      />
    </div>
  );
}
