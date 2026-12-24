/**
 * SMS DASHBOARD (the owner, 2026-12-24): the service desk's day -- what is open, who goes
 * where, what is late, and which contracts are running out. A tile opens the list it
 * counted, already filtered. The server leaves out what they may not open (null): no
 * tile, rather than a 0 about something they cannot look at.
 */

import { Link } from "react-router-dom";
import {
  CalendarCheckIcon,
  ClipboardListIcon,
  FileSignatureIcon,
  HardDriveIcon,
  InboxIcon,
  RefreshCwIcon,
  ShieldCheckIcon,
} from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import {
  CountBadge,
  DashboardPanel,
  DashboardPanels,
  DashboardTile,
  DashboardTiles,
  dashboardStyles,
} from "../../../shared/components/Dashboard";
import { formatDate } from "../../../shared/format/date";
import { useShellContext } from "../../../shell/context";
import { useSmsDashboard } from "../hooks/useSmsDashboard";
import { PRIORITY_LABEL } from "../services/requests/requestWords";

const days = (n: number) => `${String(n)} day${n === 1 ? "" : "s"}`;

export function SmsDashboardScreen() {
  const { membership } = useShellContext();
  const base = `/${membership.org_slug}/sms/services`;
  const { data, isPending, isError, error, refetch } = useSmsDashboard();

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>SMS Dashboard</h1>
      </div>

      {isPending && <TableSkeleton label="dashboard" columns={[160, 160, 160, 160]} rows={4} />}
      {isError && (
        <ErrorState
          title="Could not load the dashboard"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {data && (
        <div className={dashboardStyles.body}>
          <DashboardTiles>
            {data.requests && (
              <DashboardTile
                label="Open requests"
                value={String(data.requests.open)}
                footer={
                  <>
                    {data.requests.new} new
                    <CountBadge count={data.requests.overdue} word="overdue" tone="danger" />
                  </>
                }
                icon={<InboxIcon size={18} />}
                tone="blue"
                to={`${base}/requests?status=open`}
              />
            )}
            {data.work_orders && (
              <DashboardTile
                label="Open work orders"
                value={String(data.work_orders.open)}
                footer={
                  <>
                    {data.work_orders.in_progress} in progress
                    <CountBadge count={data.work_orders.overdue} word="overdue" tone="danger" />
                  </>
                }
                icon={<ClipboardListIcon size={18} />}
                tone="purple"
                to={`${base}/work-orders?status=open`}
              />
            )}
            {data.visits && (
              <DashboardTile
                label="Visits today"
                value={String(data.visits.today)}
                footer={
                  data.visits.unassigned || data.visits.overdue ? (
                    <>
                      <CountBadge count={data.visits.unassigned} word="with no technician" />
                      <CountBadge count={data.visits.overdue} word="overdue" tone="danger" />
                    </>
                  ) : (
                    "Every open visit has a technician"
                  )
                }
                icon={<CalendarCheckIcon size={18} />}
                tone="green"
                to={`${base}/appointments?status=today`}
              />
            )}
            {data.reports_to_sign !== null && (
              <DashboardTile
                label="Reports to sign"
                value={String(data.reports_to_sign)}
                footer="Service reports still in draft"
                icon={<FileSignatureIcon size={18} />}
                tone="amber"
                to={`${base}/service-reports?status=DRAFT`}
              />
            )}
            {data.amc && (
              <DashboardTile
                label="Active AMC plans"
                value={String(data.amc.active)}
                footer={
                  data.amc.ending ? (
                    <CountBadge count={data.amc.ending} word="ending in 30 days" />
                  ) : (
                    "None ending in 30 days"
                  )
                }
                icon={<ShieldCheckIcon size={18} />}
                tone="green"
                to={`${base}/amc-plans?status=ACTIVE`}
              />
            )}
            {data.maintenance && (
              <DashboardTile
                label="Maintenance due"
                value={String(data.maintenance.due)}
                footer={
                  <>
                    Next visit within 30 days
                    <CountBadge count={data.maintenance.missed} word="missed" tone="danger" />
                  </>
                }
                icon={<RefreshCwIcon size={18} />}
                tone="amber"
                to={`${base}/scheduled-maintenance?status=due`}
              />
            )}
            {data.assets && (
              <DashboardTile
                label="Active assets"
                value={String(data.assets.active)}
                footer={`${String(data.assets.under_amc)} under AMC`}
                icon={<HardDriveIcon size={18} />}
                tone="blue"
                to={`${base}/assets?status=active`}
              />
            )}
          </DashboardTiles>

          <DashboardPanels>
            {data.needs_action && (
              <DashboardPanel
                title="Overdue or critical"
                isEmpty={data.needs_action.length === 0}
                empty="Nothing is overdue or critical."
                head={
                  <>
                    <th scope="col">Job</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Why</th>
                  </>
                }
              >
                {data.needs_action.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <Link
                          to={`${base}/${row.kind === "request" ? "requests" : "work-orders"}/${row.id}`}
                          className={listStyles.primary}
                        >
                          {row.number}
                        </Link>
                        <span className={listStyles.sub}>{row.summary}</span>
                      </div>
                    </th>
                    <td>{row.customer}</td>
                    <td>
                      <div className={listStyles.stack}>
                        {row.days_late > 0 ? (
                          <span className={dashboardStyles.late}>{days(row.days_late)} late</span>
                        ) : (
                          <span>{row.due_date ? `Due ${formatDate(row.due_date)}` : "No due date"}</span>
                        )}
                        <span className={listStyles.sub}>{PRIORITY_LABEL[row.priority]} priority</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </DashboardPanel>
            )}

            {data.upcoming_visits && (
              <DashboardPanel
                title="Next visits"
                isEmpty={data.upcoming_visits.length === 0}
                empty="No visits are booked from today on."
                head={
                  <>
                    <th scope="col">Visit</th>
                    <th scope="col">When</th>
                    <th scope="col">Technician</th>
                  </>
                }
              >
                {data.upcoming_visits.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <Link to={`${base}/appointments/${row.id}`} className={listStyles.primary}>
                          {row.sa_no}
                        </Link>
                        <span className={listStyles.sub}>{row.customer}</span>
                      </div>
                    </th>
                    <td>
                      <div className={listStyles.stack}>
                        <span>{formatDate(row.date)}</span>
                        {row.start_time && (
                          <span className={listStyles.sub}>{row.start_time.slice(0, 5)}</span>
                        )}
                      </div>
                    </td>
                    <td>
                      {row.technician || <span className={dashboardStyles.late}>Not assigned</span>}
                    </td>
                  </tr>
                ))}
              </DashboardPanel>
            )}

            {data.amc_ending && (
              <DashboardPanel
                title="AMC plans ending in 30 days"
                isEmpty={data.amc_ending.length === 0}
                empty="No plan ends in the next 30 days."
                head={
                  <>
                    <th scope="col">Plan</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Ends</th>
                  </>
                }
              >
                {data.amc_ending.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <Link to={`${base}/amc-plans/${row.id}`} className={listStyles.primary}>
                          {row.amc_no}
                        </Link>
                        <span className={listStyles.sub}>{row.plan_type}</span>
                      </div>
                    </th>
                    <td>{row.customer}</td>
                    <td>
                      <div className={listStyles.stack}>
                        <span>{formatDate(row.end_date)}</span>
                        <span className={listStyles.sub}>
                          {row.days_left === 0 ? "today" : `in ${days(row.days_left)}`}
                        </span>
                      </div>
                    </td>
                  </tr>
                ))}
              </DashboardPanel>
            )}

            {data.missed_visits && (
              <DashboardPanel
                title="Missed maintenance visits"
                isEmpty={data.missed_visits.length === 0}
                empty="No planned visit was missed."
                head={
                  <>
                    <th scope="col">Schedule</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Was due</th>
                  </>
                }
              >
                {data.missed_visits.map((row) => (
                  <tr key={`${row.id}-${row.date}`}>
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <Link
                          to={`${base}/scheduled-maintenance/${row.id}`}
                          className={listStyles.primary}
                        >
                          {row.sm_no}
                        </Link>
                        <span className={listStyles.sub}>{row.asset}</span>
                      </div>
                    </th>
                    <td>{row.customer}</td>
                    <td>
                      <span className={dashboardStyles.late}>{formatDate(row.date)}</span>
                    </td>
                  </tr>
                ))}
              </DashboardPanel>
            )}
          </DashboardPanels>
        </div>
      )}
    </div>
  );
}
