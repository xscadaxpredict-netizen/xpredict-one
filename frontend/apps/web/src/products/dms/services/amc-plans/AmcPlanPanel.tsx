/**
 * An AMC plan -- the contract -- opened beside Services -> AMC Plans (the owner,
 * 2026-12-04; split 2026-12-07). The shared side panel: header with the
 * number, the customer and the row's own ⋮, fixed tabs (those that do not fit
 * go into a ⋮), the tab scrolling.
 *
 *   Details    the contract: status, type, tenure, period, notes
 *   Assets     the assets it covers
 *   Schedules  the scheduled maintenance under it: which asset, how often,
 *              the next visit (only for somebody who may see Scheduled
 *              Maintenance -- 2026-12-07)
 *   History    made, cancelled, taken back: when, who, why
 *
 * How often each asset is serviced and its visits are Scheduled Maintenance's.
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { formatDate, formatDateTime } from "../../shared/format/date";
import { OverflowTabs, type TabSpec } from "../../sales/components/OverflowTabs";
import { ScheduleSummaryList, useMaySeeMaintenance } from "../maintenance/ScheduleSummaryList";
import type { AmcPlan } from "./api/amcPlans";
import { AMC_STATE_LABEL, AMC_TYPE_LABEL, tenureLabel } from "./amcPlanWords";
import styles from "../requests/Requests.module.css";

type Tab = "details" | "assets" | "schedules" | "history";

interface AmcPlanPanelProps {
  plan: AmcPlan;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function AmcPlanPanel({ plan, menu, onClose }: AmcPlanPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const maySeeSchedules = useMaySeeMaintenance();
  const tabs: TabSpec<Tab>[] = [
    { id: "details", label: "Details" },
    { id: "assets", label: `Assets (${String(plan.assets.length)})` },
    ...(maySeeSchedules ? [{ id: "schedules" as const, label: "Schedules" }] : []),
    { id: "history", label: `History (${String(plan.history.length)})` },
  ];

  return (
    <DetailPanel
      label={plan.amc_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{plan.amc_no}</h2>
            <p className={panel.description}>{plan.customer.name}</p>
          </div>
          {menu}
        </>
      }
    >
      <OverflowTabs
        tabs={tabs}
        current={tab}
        onSelect={setTab}
        label={`${plan.amc_no} details`}
        idPrefix="amc"
      />

      <div
        role="tabpanel"
        id={`amc-panel-${tab}`}
        aria-labelledby={`amc-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" ? (
            <DetailsTab plan={plan} />
          ) : tab === "assets" ? (
            <AssetsTab plan={plan} />
          ) : tab === "schedules" ? (
            <ScheduleSummaryList
              planId={plan.id}
              empty="No scheduled maintenance under this plan yet."
            />
          ) : (
            <HistoryTab plan={plan} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function DetailsTab({ plan }: { plan: AmcPlan }) {
  return (
    <>
      <dl className={styles.details}>
        <Fact label="Status">
          <span className={styles.status} data-status={plan.state}>
            {AMC_STATE_LABEL[plan.state]}
          </span>
        </Fact>
        <Fact label="AMC type">{AMC_TYPE_LABEL[plan.amc_type]}</Fact>
        <Fact label="Tenure">{tenureLabel(plan.tenure_months)}</Fact>
        <Fact label="Period">
          {`${formatDate(plan.start_date)} – ${formatDate(plan.end_date)}`}
        </Fact>
        <Fact label="Made by">
          {[plan.created_by_name, formatDateTime(plan.created_at)].filter(Boolean).join(", ")}
        </Fact>
        {plan.status === "CANCELLED" && (
          <Fact label="Cancelled because" wide>
            {plan.cancel_reason}
          </Fact>
        )}
      </dl>

      <section aria-labelledby="amc-notes-heading" className={styles.panelSection}>
        <h3 id="amc-notes-heading" className={styles.panelHeading}>
          Notes
        </h3>
        <dl className={styles.details}>
          <Fact label="Notes" wide>
            {plan.notes}
          </Fact>
        </dl>
      </section>
    </>
  );
}

function AssetsTab({ plan }: { plan: AmcPlan }) {
  return (
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>Assets this AMC covers</caption>
      <thead>
        <tr>
          <th scope="col">Asset</th>
          <th scope="col">Item</th>
        </tr>
      </thead>
      <tbody>
        {plan.assets.map((asset) => (
          <tr key={asset.id}>
            <td>
              {asset.name}
              {asset.serial_number && (
                <span className={styles.historyMeta}>{asset.serial_number}</span>
              )}
            </td>
            <td>{asset.item_name}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function HistoryTab({ plan }: { plan: AmcPlan }) {
  const entries = [...plan.history].reverse();
  return (
    <ol className={styles.history} aria-label="History, newest first">
      {entries.map((entry, index) => (
        <li key={`${entry.at}-${String(index)}`}>
          {!entry.from ? "Made" : entry.to === "CANCELLED" ? "Cancelled" : "Taken back"}
          {entry.reason && `: ${entry.reason}`}
          <span className={styles.historyMeta}>
            {[entry.by_name, formatDateTime(entry.at)].filter(Boolean).join(", ")}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Fact({
  label,
  wide,
  children,
}: {
  label: string;
  wide?: boolean;
  children: ReactNode;
}) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}
