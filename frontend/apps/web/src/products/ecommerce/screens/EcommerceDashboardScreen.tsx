/**
 * E-COMMERCE DASHBOARD (the owner, 2026-12-24): what the online store sold in the period,
 * what sells best, and the products a buyer cannot be served with today.
 */

import { Link } from "react-router-dom";
import { IndianRupeeIcon, PackageIcon, ShoppingCartIcon, StoreIcon } from "lucide-react";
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
import { formatDate } from "../../../shared/format/date";
import { useShellContext } from "../../../shell/context";
import { POStatusBadge } from "../../dms/purchase/components/PurchaseOrderPanel";
import { rupees } from "../../dms/sales/components/salesWords";
import { useEcommerceDashboard } from "../hooks/useEcommerce";

export function EcommerceDashboardScreen() {
  const { membership } = useShellContext();
  const base = `/${membership.org_slug}/ecommerce`;
  const orders = `${base}/orders/purchase-orders`;
  const period = usePeriodFilter({ period: "this_fy" });
  const { data, isPending, isError, error, refetch } = useEcommerceDashboard(period.range);

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>E-commerce Dashboard</h1>
      </div>

      <div className={listStyles.toolbar}>
        <PeriodFilter id="ecommerce-dashboard" state={period.state} onChange={period.setState} />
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
              label="Order value"
              value={rupees(data.value)}
              footer={`${rupees(data.average)} an order, with GST`}
              icon={<IndianRupeeIcon size={18} />}
              tone="green"
              to={`${orders}?status=ONLINE`}
            />
            <DashboardTile
              label="Online orders"
              value={String(data.orders)}
              footer={data.cancelled ? `${String(data.cancelled)} more cancelled` : "None cancelled"}
              icon={<ShoppingCartIcon size={18} />}
              tone="blue"
              to={`${orders}?status=ONLINE`}
            />
            <DashboardTile
              label="Units ordered"
              value={String(data.units)}
              footer="On these orders"
              icon={<PackageIcon size={18} />}
              tone="purple"
              to={`${orders}?status=ONLINE`}
            />
            <DashboardTile
              label="Products in store"
              value={String(data.products)}
              footer={
                <>
                  Today
                  <CountBadge count={data.out_of_stock} word="out of stock" tone="danger" />
                </>
              }
              icon={<StoreIcon size={18} />}
              tone="amber"
              to={`${base}/stores/catalog`}
            />
          </DashboardTiles>

          <DashboardPanels>
            <DashboardPanel
              title="Latest online orders"
              isEmpty={data.recent_orders.length === 0}
              empty="No online orders in this period."
              head={
                <>
                  <th scope="col">Order</th>
                  <th scope="col">Ordered by</th>
                  <th scope="col">Status</th>
                  <th scope="col" className={numericCell}>
                    Value
                  </th>
                </>
              }
            >
              {data.recent_orders.map((row) => (
                <tr key={row.id}>
                  <th scope="row">
                    <div className={listStyles.stack}>
                      <Link to={`${orders}?order=${row.id}`} className={listStyles.primary}>
                        {row.order_no}
                      </Link>
                      <span className={listStyles.sub}>{formatDate(row.date)}</span>
                    </div>
                  </th>
                  <td>{row.ordered_by || "—"}</td>
                  <td>
                    <POStatusBadge status={row.status} />
                  </td>
                  <td className={numericCell}>
                    <div className={listStyles.stack}>
                      <span>{rupees(row.value)}</span>
                      <span className={listStyles.sub}>
                        {row.units} unit{row.units === 1 ? "" : "s"}
                      </span>
                    </div>
                  </td>
                </tr>
              ))}
            </DashboardPanel>

            <DashboardPanel
              title="Best sellers"
              isEmpty={data.best_sellers.length === 0}
              empty="Nothing sold online in this period."
              head={
                <>
                  <th scope="col">Product</th>
                  <th scope="col" className={numericCell}>
                    Units
                  </th>
                  <th scope="col" className={numericCell}>
                    Value
                  </th>
                </>
              }
            >
              {data.best_sellers.map((row) => (
                <tr key={`${row.product_id ?? ""}-${row.item_name}`}>
                  <th scope="row">{row.item_name}</th>
                  <td className={numericCell}>{row.quantity}</td>
                  <td className={numericCell}>{rupees(row.value)}</td>
                </tr>
              ))}
            </DashboardPanel>

            <DashboardPanel
              title={
                data.to_fix > data.products_to_fix.length
                  ? `Products to fix (${String(data.products_to_fix.length)} of ${String(data.to_fix)})`
                  : "Products to fix"
              }
              isEmpty={data.products_to_fix.length === 0}
              empty="Every product has stock, a price and a photo."
              head={
                <>
                  <th scope="col">Product</th>
                  <th scope="col">What is missing</th>
                </>
              }
            >
              {data.products_to_fix.map((row) => (
                <tr key={row.id}>
                  <th scope="row">{row.name}</th>
                  <td>{row.problems.join(", ")}</td>
                </tr>
              ))}
            </DashboardPanel>
          </DashboardPanels>
        </div>
      )}
    </div>
  );
}
