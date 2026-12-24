/**
 * PROCUREMENT DASHBOARD (the owner, 2026-12-24): goods on order and late, what the store is
 * running out of, and -- for the period picked -- what was ordered and from whom.
 */

import { Link } from "react-router-dom";
import {
  FilePenLineIcon,
  FileTextIcon,
  PackageCheckIcon,
  PackageMinusIcon,
  UsersIcon,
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
  numericCell,
} from "../../../shared/components/Dashboard";
import { PeriodFilter, usePeriodFilter } from "../../../shared/components/PeriodFilter";
import { Stars } from "../../../shared/components/Stars";
import { formatDate } from "../../../shared/format/date";
import { useShellContext } from "../../../shell/context";
import { rupees } from "../../dms/sales/components/salesWords";
import { receivesPath } from "../../inventory/receivesPath";
import { useProcurementDashboard } from "../dashboard";

export function ProcurementDashboardScreen() {
  const { membership } = useShellContext();
  const base = `/${membership.org_slug}/procurement`;
  // Stock is Inventory's: its items open only for somebody who can open that app.
  const items = receivesPath(membership) && `/${membership.org_slug}/inventory/catalog/items`;
  const period = usePeriodFilter({ period: "this_fy" });
  const { data, isPending, isError, error, refetch } = useProcurementDashboard(period.range);

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Procurement Dashboard</h1>
      </div>

      <div className={listStyles.toolbar}>
        <PeriodFilter id="procurement-dashboard" state={period.state} onChange={period.setState} />
        <span className={listStyles.spacer} />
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
            <DashboardTile
              label="Ordered"
              value={rupees(data.ordered_value)}
              footer={`${String(data.ordered)} order${data.ordered === 1 ? "" : "s"} sent in this period`}
              icon={<FileTextIcon size={18} />}
              tone="blue"
              to={`${base}/buying/orders?status=SENT`}
            />
            <DashboardTile
              label="Waiting for goods"
              value={String(data.waiting)}
              footer={
                <>
                  {data.waiting_units} unit{data.waiting_units === 1 ? "" : "s"} to come
                  <CountBadge count={data.late} word="late" tone="danger" />
                </>
              }
              icon={<PackageCheckIcon size={18} />}
              tone="green"
              to={`${base}/buying/orders?status=TO_RECEIVE`}
            />
            <DashboardTile
              label="Draft orders"
              value={String(data.drafts)}
              footer="Not sent to the vendor yet"
              icon={<FilePenLineIcon size={18} />}
              tone="amber"
              to={`${base}/buying/orders?status=DRAFT`}
            />
            <DashboardTile
              label="Items to reorder"
              value={String(data.to_reorder)}
              footer="Low or out of stock"
              icon={<PackageMinusIcon size={18} />}
              tone="amber"
              to={items}
            />
            <DashboardTile
              label="Active vendors"
              value={String(data.vendors)}
              footer="You can order from today"
              icon={<UsersIcon size={18} />}
              tone="purple"
              to={`${base}/suppliers/vendors`}
            />
          </DashboardTiles>

          <DashboardPanels>
            <DashboardPanel
              title="Waiting for goods"
              isEmpty={data.waiting_orders.length === 0}
              empty="Everything ordered has arrived."
              head={
                <>
                  <th scope="col">Purchase order</th>
                  <th scope="col">Expected</th>
                  <th scope="col" className={numericCell}>
                    Units to come
                  </th>
                </>
              }
            >
              {data.waiting_orders.map((row) => (
                <tr key={row.id}>
                  <th scope="row">
                    <div className={listStyles.stack}>
                      <Link to={`${base}/buying/orders/${row.id}`} className={listStyles.primary}>
                        {row.po_no}
                      </Link>
                      <span className={listStyles.sub}>{row.vendor}</span>
                    </div>
                  </th>
                  <td>
                    <div className={listStyles.stack}>
                      <span>{row.expected ? formatDate(row.expected) : "No date given"}</span>
                      {row.days_late > 0 ? (
                        <span className={dashboardStyles.late}>
                          {row.days_late} day{row.days_late === 1 ? "" : "s"} late
                        </span>
                      ) : (
                        <span className={listStyles.sub}>Ordered {formatDate(row.po_date)}</span>
                      )}
                    </div>
                  </td>
                  <td className={numericCell}>{row.units}</td>
                </tr>
              ))}
            </DashboardPanel>

            <DashboardPanel
              title="Items to reorder"
              isEmpty={data.items_to_reorder.length === 0}
              empty="Every tracked item has enough stock."
              head={
                <>
                  <th scope="col">Item</th>
                  <th scope="col" className={numericCell}>
                    In stock
                  </th>
                  <th scope="col" className={numericCell}>
                    Reorder at
                  </th>
                  <th scope="col" className={numericCell}>
                    On order
                  </th>
                </>
              }
            >
              {data.items_to_reorder.map((row) => (
                <tr key={row.item_id}>
                  <th scope="row">
                    <div className={listStyles.stack}>
                      {items ? (
                        <Link to={`${items}/${row.item_id}`} className={listStyles.primary}>
                          {row.name}
                        </Link>
                      ) : (
                        <span>{row.name}</span>
                      )}
                      <span className={row.status === "OUT" ? dashboardStyles.late : listStyles.sub}>
                        {row.status === "OUT" ? "Out of stock" : "Low stock"}
                      </span>
                    </div>
                  </th>
                  <td className={numericCell}>{row.on_hand}</td>
                  <td className={numericCell}>{row.reorder_point}</td>
                  <td className={numericCell}>{row.incoming || "—"}</td>
                </tr>
              ))}
            </DashboardPanel>

            <DashboardPanel
              title="Top vendors in this period"
              isEmpty={data.top_vendors.length === 0}
              empty="Nothing was ordered from a vendor in this period."
              head={
                <>
                  <th scope="col">Vendor</th>
                  <th scope="col">Rating</th>
                  <th scope="col" className={numericCell}>
                    Ordered
                  </th>
                </>
              }
            >
              {data.top_vendors.map((row) => (
                <tr key={row.id}>
                  <th scope="row">
                    <div className={listStyles.stack}>
                      <Link to={`${base}/suppliers/vendors/${row.id}`} className={listStyles.primary}>
                        {row.name}
                      </Link>
                      <span className={listStyles.sub}>
                        {row.orders} order{row.orders === 1 ? "" : "s"}
                      </span>
                    </div>
                  </th>
                  <td>
                    <Stars value={row.rating} count={row.rating_count} />
                  </td>
                  <td className={numericCell}>{rupees(row.value)}</td>
                </tr>
              ))}
            </DashboardPanel>
          </DashboardPanels>
        </div>
      )}
    </div>
  );
}
