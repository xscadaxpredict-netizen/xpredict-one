/**
 * The scheduled maintenance of ONE AMC plan or ONE asset, as a short list for
 * their panels (2026-12-07): each schedule's number (a link), how often, its
 * next visit and its status. Asks the same list as the Scheduled Maintenance
 * page, and only for somebody who may see it -- for anybody else it draws
 * nothing, so a panel never shows a 403.
 */

import { Link } from "react-router-dom";

import { useShellContext } from "../../../../shell/context";
import { useServiceAccess } from "../../../../shared/appContext";
import { formatDate } from "../../../../shared/format/date";
import { AMC_FREQUENCY_LABEL } from "../amc-plans/amcPlanWords";
import { useMaintenanceSchedules } from "./hooks/useMaintenanceSchedules";
import { SHOWN_STATE_LABEL, maintenancePath, shownState } from "./maintenanceWords";
import styles from "../requests/Requests.module.css";

interface ScheduleSummaryListProps {
  /** Whose schedules: one plan's, or one asset's. */
  planId?: string;
  assetId?: string;
  /** What to say when there are none. */
  empty: string;
}

/** Whether the person may see Scheduled Maintenance at all (a panel hides its part otherwise). */
export function useMaySeeMaintenance(): boolean {
  return useServiceAccess().can("dms.maintenance_schedule.view");
}

export function ScheduleSummaryList({ planId, assetId, empty }: ScheduleSummaryListProps) {
  const { membership } = useShellContext();
  const maySee = useMaySeeMaintenance();
  const { data: schedules, isPending } = useMaintenanceSchedules({ enabled: maySee });
  if (!maySee) return null;
  if (isPending) return <p className={styles.historyMeta}>Loading scheduled maintenance…</p>;

  const mine = (schedules ?? []).filter(
    (s) => (planId === undefined || s.plan.id === planId) && (assetId === undefined || s.asset.id === assetId),
  );
  if (mine.length === 0) return <p className={styles.historyMeta}>{empty}</p>;

  const base = maintenancePath(membership.org_slug);
  return (
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>Scheduled maintenance</caption>
      <thead>
        <tr>
          <th scope="col">Schedule</th>
          <th scope="col">How often</th>
          <th scope="col">Next visit</th>
        </tr>
      </thead>
      <tbody>
        {mine.map((schedule) => {
          const state = shownState(schedule);
          return (
            <tr key={schedule.id}>
              <td>
                <Link to={`${base}/${schedule.id}`}>{schedule.sm_no}</Link>
                <span className={styles.historyMeta}>
                  {planId ? schedule.asset.name : schedule.summary}
                </span>
              </td>
              <td>{AMC_FREQUENCY_LABEL[schedule.frequency]}</td>
              <td className={styles.nowrap}>
                {state === "ACTIVE"
                  ? schedule.next_visit
                    ? formatDate(schedule.next_visit)
                    : "—"
                  : SHOWN_STATE_LABEL[state]}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
