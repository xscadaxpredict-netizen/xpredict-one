/**
 * An AMC plan, opened beside Services -> AMC Plans (the owner, 2026-12-04). The
 * shared side panel: header with the number, the customer and the row's own
 * ⋮, fixed tabs (those that do not fit go into a ⋮), the tab scrolling.
 *
 *   Details    the contract: status, type, period, how often, next visit, the
 *              services each visit does, notes
 *   Assets     the assets it covers
 *   Visits     every planned visit: number, due date, Planned / Done / Skipped
 *   History    made, cancelled, taken back: when, who, why
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { formatDate, formatDateTime } from "../../shared/format/date";
import { OverflowTabs, type TabSpec } from "../../sales/components/OverflowTabs";
import type { AmcPlan } from "./api/amcPlans";
import {
  AMC_FREQUENCY_LABEL,
  AMC_STATE_LABEL,
  AMC_TYPE_LABEL,
  AMC_VISIT_LABEL,
  tenureLabel,
} from "./amcPlanWords";
import styles from "../requests/Requests.module.css";

type Tab = "details" | "assets" | "visits" | "history";

interface AmcPlanPanelProps {
  plan: AmcPlan;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function AmcPlanPanel({ plan, menu, onClose }: AmcPlanPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const tabs: TabSpec<Tab>[] = [
    { id: "details", label: "Details" },
    { id: "assets", label: `Assets (${String(plan.assets.length)})` },
    { id: "visits", label: `Visits (${String(plan.visits.length)})` },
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
          ) : tab === "visits" ? (
            <VisitsTab plan={plan} />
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
        <Fact label="Service interval">{AMC_FREQUENCY_LABEL[plan.frequency]}</Fact>
        <Fact label="Next visit">{plan.next_visit ? formatDate(plan.next_visit) : null}</Fact>
        <Fact label="Visits done">
          {`${String(plan.visits_done)} of ${String(plan.visits.length)}`}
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

      <section aria-labelledby="amc-services-heading" className={styles.panelSection}>
        <h3 id="amc-services-heading" className={styles.panelHeading}>
          Each visit does
        </h3>
        {plan.items.length === 0 ? (
          <p className={styles.historyMeta}>No services named yet.</p>
        ) : (
          <table className={styles.lines}>
            <caption className={styles.visuallyHidden}>Services each visit does</caption>
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col">Qty</th>
              </tr>
            </thead>
            <tbody>
              {plan.items.map((line) => (
                <tr key={line.id}>
                  <td>
                    {line.item_name}
                    {line.description && (
                      <span className={styles.historyMeta}>{line.description}</span>
                    )}
                  </td>
                  <td>{line.quantity}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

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

function VisitsTab({ plan }: { plan: AmcPlan }) {
  if (plan.visits.length === 0) {
    return <p className={styles.historyMeta}>No visits planned.</p>;
  }
  return (
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>Planned visits</caption>
      <thead>
        <tr>
          <th scope="col">Visit</th>
          <th scope="col">Due</th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {plan.visits.map((visit) => (
          <tr key={visit.id}>
            <td>Visit {visit.visit_no}</td>
            <td className={styles.nowrap}>{formatDate(visit.due_date)}</td>
            <td>
              <span className={styles.status} data-status={visit.status}>
                {AMC_VISIT_LABEL[visit.status]}
              </span>
            </td>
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
