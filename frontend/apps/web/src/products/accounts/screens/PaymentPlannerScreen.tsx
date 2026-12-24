/**
 * Accounts -> Payables -> PAYMENT PLANNER (the owner, 2026-12-19). Every bill
 * with money still owed, soonest due first, so the person can SEE who must be
 * paid first -- the vendor with 20 days' credit bought from last may be due
 * before the one with 45 days bought from first. It decides nothing: the person
 * ticks the bills, types what to pay against each, and records the payments
 * (one per vendor, `RecordPaymentsDialog`). No "cash available" (the owner).
 */

import { Fragment, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangleIcon,
  CalendarClockIcon,
  CalendarIcon,
  WalletIcon,
} from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, ListFilter, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { Stars } from "../../../shared/components/Stars";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import kpi from "../../dms/sales/screens/SalesDashboardScreen.module.css";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { PaymentMade, PlannerBill } from "../api/types";
import { DueTag } from "../components/dueWords";
import { RecordPaymentsDialog, type ChosenPayment } from "../components/RecordPaymentsDialog";
import { usePaymentPlanner } from "../hooks/useAccounts";
import own from "./AccountsDashboard.module.css";

type Bucket = "all" | "overdue" | "week" | "month" | "later";
type Sort = "due" | "bought" | "amount" | "priority" | "rating";

const BUCKETS = [
  { value: "all", label: "Everything owed" },
  { value: "overdue", label: "Overdue" },
  { value: "week", label: "Due in 7 days" },
  { value: "month", label: "Due in 8–30 days" },
  { value: "later", label: "Due later" },
] as const;

const SORTS: { value: Sort; label: string }[] = [
  { value: "due", label: "Due date — soonest first" },
  { value: "bought", label: "Bill date — oldest first" },
  { value: "amount", label: "Balance due — largest first" },
  { value: "priority", label: "Vendor priority, then due date" },
  { value: "rating", label: "Vendor rating, then due date" },
];

const PRIORITY_RANK = { HIGH: 0, NORMAL: 1, LOW: 2 } as const;

function bucketOf(days: number): Exclude<Bucket, "all"> {
  if (days < 0) return "overdue";
  if (days <= 7) return "week";
  if (days <= 30) return "month";
  return "later";
}

function sortBills(rows: PlannerBill[], sort: Sort): PlannerBill[] {
  const byDue = (a: PlannerBill, b: PlannerBill) =>
    a.due_date.localeCompare(b.due_date) || a.bill_date.localeCompare(b.bill_date);
  const list = [...rows];
  if (sort === "bought") list.sort((a, b) => a.bill_date.localeCompare(b.bill_date) || byDue(a, b));
  else if (sort === "amount") list.sort((a, b) => Number(b.balance_due) - Number(a.balance_due));
  else if (sort === "priority")
    list.sort((a, b) => PRIORITY_RANK[a.payment_priority] - PRIORITY_RANK[b.payment_priority] || byDue(a, b));
  else if (sort === "rating")
    list.sort((a, b) => (b.vendor_rating ?? 0) - (a.vendor_rating ?? 0) || byDue(a, b));
  else list.sort(byDue);
  return list;
}

function matches(row: PlannerBill, rawQuery: string): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  return [row.vendor_name, row.bill_no, row.vendor_bill_no, row.po_no].some((v) =>
    v.toLowerCase().includes(q),
  );
}

const sum = (rows: PlannerBill[]) => rows.reduce((t, r) => t + Number(r.balance_due), 0);

function Tile({
  label,
  rows,
  icon,
  tone,
  active,
  onPick,
}: {
  label: string;
  rows: PlannerBill[];
  icon: React.ReactNode;
  tone: "iconBlue" | "iconGreen" | "iconAmber" | "iconPurple";
  active: boolean;
  onPick: () => void;
}) {
  return (
    <button
      type="button"
      className={own.tileLink}
      onClick={onPick}
      aria-pressed={active}
      style={{ border: 0, padding: 0, background: "none", textAlign: "left", cursor: "pointer" }}
    >
      <div
        className={kpi.kpiCard}
        style={active ? { outline: "2px solid var(--color-primary-500)", outlineOffset: -2 } : undefined}
      >
        <div className={kpi.kpiHeader}>
          <span className={kpi.kpiLabel}>{label}</span>
          <div className={`${kpi.kpiIconWrapper} ${kpi[tone]}`}>{icon}</div>
        </div>
        <div className={own.kpiValueSmall}>{rupees(sum(rows))}</div>
        <div className={kpi.kpiFooter}>{rows.length === 1 ? "1 bill" : `${String(rows.length)} bills`}</div>
      </div>
    </button>
  );
}

const PRIORITY_TAG: Record<PlannerBill["payment_priority"], string> = {
  HIGH: "High priority",
  NORMAL: "",
  LOW: "Low priority",
};

export function PaymentPlannerScreen() {
  const { membership } = useShellContext();
  const base = `/${membership.org_slug}/accounts/payables`;
  const { data: bills, isPending, isError, error, refetch } = usePaymentPlanner();
  const query = usePageSearch((state) => state.query);
  const [bucket, setBucket] = useState<Bucket>("all");
  const [sort, setSort] = useState<Sort>("due");
  const [vendor, setVendor] = useState("");
  const [grouped, setGrouped] = useState(false);
  // What the person chose: bill id -> amount typed (text, checked on Record).
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [recording, setRecording] = useState(false);
  const [done, setDone] = useState<PaymentMade[] | null>(null);
  const [problem, setProblem] = useState("");

  const all = bills ?? [];
  const vendors = useMemo(() => {
    const seen = new Map<string, string>();
    for (const b of all) seen.set(b.vendor_id ?? `name:${b.vendor_name}`, b.vendor_name);
    return [...seen.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [all]);
  const inVendor = all.filter((b) => !vendor || (b.vendor_id ?? `name:${b.vendor_name}`) === vendor);
  const byBucket = (k: Exclude<Bucket, "all">) => inVendor.filter((b) => bucketOf(b.days_left) === k);
  const shown = sortBills(
    inVendor.filter((b) => (bucket === "all" || bucketOf(b.days_left) === bucket) && matches(b, query)),
    sort,
  );

  // Vendor groups, in the order their first bill appears.
  const groups = useMemo(() => {
    const map = new Map<string, PlannerBill[]>();
    for (const b of shown) {
      const key = b.vendor_id ?? `name:${b.vendor_name}`;
      map.set(key, [...(map.get(key) ?? []), b]);
    }
    return [...map.entries()];
  }, [shown]);

  const chosen: ChosenPayment[] = all
    .filter((b) => picked[b.bill_id] !== undefined)
    .map((b) => ({ bill: b, amount: Number(picked[b.bill_id]) || 0 }));
  const chosenTotal = chosen.reduce((t, c) => t + c.amount, 0);

  const toggle = (bill: PlannerBill, on: boolean) => {
    setDone(null);
    setProblem("");
    setPicked((prev) => {
      const next = { ...prev };
      if (on) next[bill.bill_id] = Number(bill.balance_due).toFixed(2);
      else delete next[bill.bill_id];
      return next;
    });
  };

  const openRecord = () => {
    for (const c of chosen) {
      if (!(c.amount > 0)) return setProblem(`Type an amount for ${c.bill.bill_no}.`);
      if (c.amount > Number(c.bill.balance_due) + 0.001) {
        return setProblem(
          `${rupees(c.amount)} is more than ${c.bill.bill_no}'s balance due (${rupees(c.bill.balance_due)}).`,
        );
      }
    }
    setProblem("");
    setRecording(true);
  };

  const row = (bill: PlannerBill) => {
    const on = picked[bill.bill_id] !== undefined;
    return (
      <tr key={bill.bill_id} className={listStyles.row} data-open={on || undefined}>
        <td style={{ width: 36 }}>
          <input
            type="checkbox"
            aria-label={`Pay ${bill.bill_no}`}
            checked={on}
            onChange={(e) => toggle(bill, e.target.checked)}
          />
        </td>
        <th scope="row">
          <div className={listStyles.stack}>
            <span className={listStyles.primary}>{bill.vendor_name}</span>
            <span className={listStyles.sub}>
              <Stars value={bill.vendor_rating} count={bill.vendor_rating_count} size={12} />
            </span>
            {PRIORITY_TAG[bill.payment_priority] && (
              <span
                className={`${kpi.kpiBadge} ${bill.payment_priority === "HIGH" ? kpi.badgeLost : kpi.badgePending}`}
                style={{ alignSelf: "flex-start", marginLeft: 0 }}
              >
                {PRIORITY_TAG[bill.payment_priority]}
              </span>
            )}
          </div>
        </th>
        <td>
          <div className={listStyles.stack}>
            <Link to={`${base}/bills/${bill.bill_id}`} className={`${listStyles.primary} ${styles.nowrap}`}>
              {bill.bill_no}
            </Link>
            <span className={`${listStyles.sub} ${styles.nowrap}`}>
              Vendor&apos;s {bill.vendor_bill_no}
              {bill.po_no ? ` · ${bill.po_no}` : ""}
            </span>
          </div>
        </td>
        <td className={styles.nowrap}>{longDate(bill.bill_date)}</td>
        <td className={styles.nowrap}>
          {bill.credit_days === 0 ? "On receipt" : `${String(bill.credit_days)} days`}
        </td>
        <td className={styles.nowrap}>
          {longDate(bill.due_date)}
          <div>
            <DueTag daysLeft={bill.days_left} />
          </div>
        </td>
        <td className={styles.numericCell}>
          <span className={styles.amount}>{rupees(bill.balance_due)}</span>
          {Number(bill.amount_paid) > 0 && (
            <div className={listStyles.sub}>of {rupees(bill.total)}</div>
          )}
        </td>
        <td className={styles.numericCell} style={{ width: 140 }}>
          {on ? (
            <input
              type="number"
              min={0}
              step="0.01"
              aria-label={`Amount to pay on ${bill.bill_no}`}
              value={picked[bill.bill_id]}
              onChange={(e) => setPicked((prev) => ({ ...prev, [bill.bill_id]: e.target.value }))}
              style={{
                width: 120,
                textAlign: "right",
                padding: "4px 6px",
                border: "1px solid var(--color-border)",
                borderRadius: "var(--radius-sm)",
                background: "var(--color-surface)",
                color: "inherit",
              }}
            />
          ) : (
            <span style={{ color: "var(--color-text-3)" }}>—</span>
          )}
        </td>
      </tr>
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Payment Planner</h1>
      </div>
      <p style={{ margin: "0 0 var(--space-3)", color: "var(--color-text-2)", fontSize: "var(--text-sm)" }}>
        Everything you owe vendors, soonest due first. Tick the bills you decide to pay, set how much,
        then record the payments.
      </p>

      {bills && (
        <div className={kpi.kpiGrid} style={{ marginBottom: "var(--space-4)" }}>
          <Tile
            label="Overdue"
            rows={byBucket("overdue")}
            icon={<AlertTriangleIcon size={18} />}
            tone="iconPurple"
            active={bucket === "overdue"}
            onPick={() => setBucket(bucket === "overdue" ? "all" : "overdue")}
          />
          <Tile
            label="Due in 7 days"
            rows={byBucket("week")}
            icon={<CalendarClockIcon size={18} />}
            tone="iconAmber"
            active={bucket === "week"}
            onPick={() => setBucket(bucket === "week" ? "all" : "week")}
          />
          <Tile
            label="Due in 8–30 days"
            rows={byBucket("month")}
            icon={<CalendarIcon size={18} />}
            tone="iconBlue"
            active={bucket === "month"}
            onPick={() => setBucket(bucket === "month" ? "all" : "month")}
          />
          <Tile
            label="Total owed"
            rows={inVendor}
            icon={<WalletIcon size={18} />}
            tone="iconGreen"
            active={bucket === "all"}
            onPick={() => setBucket("all")}
          />
        </div>
      )}

      <div className={listStyles.toolbar}>
        <ListFilter id="planner-bucket" value={bucket} options={BUCKETS} onChange={setBucket} />
        <select
          aria-label="Sort by"
          value={sort}
          onChange={(e) => setSort(e.target.value as Sort)}
          className={listStyles.select}
        >
          {SORTS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
        <select
          aria-label="Vendor"
          value={vendor}
          onChange={(e) => setVendor(e.target.value)}
          className={listStyles.select}
        >
          <option value="">All vendors</option>
          {vendors.map(([key, name]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: "var(--text-sm)" }}>
          <input type="checkbox" checked={grouped} onChange={(e) => setGrouped(e.target.checked)} />
          Group by vendor
        </label>
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          disabled={chosen.length === 0}
          onClick={openRecord}
        >
          {chosen.length === 0
            ? "Record payments"
            : `Record payments · ${String(chosen.length)} bill${chosen.length === 1 ? "" : "s"} · ${rupees(chosenTotal)}`}
        </button>
      </div>

      {problem && (
        <p role="alert" style={{ color: "var(--color-danger-700)", margin: "0 0 var(--space-2)" }}>
          {problem}
        </p>
      )}
      {done && (
        <p role="status" style={{ margin: "0 0 var(--space-2)", color: "var(--color-success-700)" }}>
          Recorded {done.length === 1 ? "1 payment" : `${String(done.length)} payments`}:{" "}
          {done.map((p, i) => (
            <Fragment key={p.id}>
              {i > 0 && ", "}
              <Link to={`${base}/payments/${p.id}`}>
                {p.payment_no} ({p.vendor_name}, {rupees(p.amount)})
              </Link>
            </Fragment>
          ))}
        </p>
      )}

      {isPending && <TableSkeleton label="bills" columns={[36, 200, 160, 110, 90, 130, 120, 140]} rows={5} />}
      {isError && (
        <ErrorState
          title="Could not load the bills to pay"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}
      {bills && shown.length === 0 && (
        <p style={{ color: "var(--color-text-2)" }}>
          {all.length === 0 ? "Nothing is owed to any vendor." : "No bills match."}
        </p>
      )}
      {bills && shown.length > 0 && (
        <div className={listStyles.tableWrap}>
          <table className={listStyles.table}>
            <caption className={listStyles.visuallyHidden}>
              Bills with money still owed. Tick a bill to pay it and set the amount.
            </caption>
            <thead>
              <tr>
                <th scope="col">
                  <span className={listStyles.visuallyHidden}>Pay</span>
                </th>
                <th scope="col">Vendor</th>
                <th scope="col">Bill</th>
                <th scope="col">Bill date</th>
                <th scope="col">Credit</th>
                <th scope="col">Due</th>
                <th scope="col" className={styles.numericHead}>
                  Balance due
                </th>
                <th scope="col" className={styles.numericHead}>
                  Amount to pay
                </th>
              </tr>
            </thead>
            <tbody>
              {grouped
                ? groups.map(([key, rows]) => {
                    const allOn = rows.every((r) => picked[r.bill_id] !== undefined);
                    return (
                      <Fragment key={key}>
                        <tr style={{ background: "var(--color-surface-2)" }}>
                          <td>
                            <input
                              type="checkbox"
                              aria-label={`Pay every bill of ${rows[0]?.vendor_name ?? ""}`}
                              checked={allOn}
                              onChange={(e) => rows.forEach((r) => toggle(r, e.target.checked))}
                            />
                          </td>
                          <th scope="rowgroup" colSpan={5} style={{ textAlign: "left" }}>
                            {rows[0]?.vendor_name} ·{" "}
                            {rows.length === 1 ? "1 bill" : `${String(rows.length)} bills`}
                          </th>
                          <td className={styles.numericCell}>
                            <strong>{rupees(sum(rows))}</strong>
                          </td>
                          <td />
                        </tr>
                        {rows.map(row)}
                      </Fragment>
                    );
                  })
                : shown.map(row)}
            </tbody>
          </table>
        </div>
      )}

      <RecordPaymentsDialog
        chosen={chosen}
        open={recording}
        onClose={() => setRecording(false)}
        onDone={(payments) => {
          setRecording(false);
          setPicked({});
          setDone(payments);
        }}
      />
    </div>
  );
}
