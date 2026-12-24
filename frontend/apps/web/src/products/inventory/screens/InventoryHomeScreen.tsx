/**
 * INVENTORY DASHBOARD (Step 4, 2026-12-23): what the stock is worth, what needs somebody
 * (low stock, goods to receive, packages to ship), and the last movements. Every tile opens the page behind its number.
 */

import { Link } from "react-router-dom";
import { BoxesIcon, PackageCheckIcon, PackageMinusIcon, TruckIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import {
  CountBadge,
  DashboardTile,
  DashboardTiles,
  dashboardStyles,
} from "../../../shared/components/Dashboard";
import { useShellContext } from "../../../shell/context";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import { STOCK_STATUS, documentNo, movementLink, signed, whole } from "../components/stockWords";
import { useInventoryDashboard } from "../hooks/useMovement";
import styles from "../components/Inventory.module.css";

export function InventoryHomeScreen() {
  const { membership } = useShellContext();
  const base = `/${membership.org_slug}/inventory`;
  const { data, isPending, isError, error, refetch } = useInventoryDashboard();

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Inventory Dashboard</h1>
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
              label="Stock value"
              value={rupees(data.stock_value)}
              footer={`${whole(data.items_tracked)} items tracked, at cost price`}
              icon={<BoxesIcon size={18} />}
              tone="purple"
              to={`${base}/reports/stock-summary`}
            />
            <DashboardTile
              label="Need stock"
              value={whole(data.low_stock + data.out_of_stock)}
              footer={
                <>
                  {whole(data.low_stock)} low
                  <CountBadge count={data.out_of_stock} word="out of stock" tone="danger" />
                </>
              }
              icon={<PackageMinusIcon size={18} />}
              tone="amber"
              to={`${base}/catalog/items`}
            />
            <DashboardTile
              label="To receive"
              value={whole(data.to_receive_units)}
              footer={`on ${whole(data.to_receive_orders)} purchase order${data.to_receive_orders === 1 ? "" : "s"}`}
              icon={<PackageCheckIcon size={18} />}
              tone="green"
              to={`${base}/inbound/receives`}
            />
            <DashboardTile
              label="To ship"
              value={whole(data.to_ship)}
              footer={`${whole(data.in_transit)} on the way`}
              icon={<TruckIcon size={18} />}
              tone="blue"
              to={`${base}/logistics/shipments`}
            />
          </DashboardTiles>

          <div className={dashboardStyles.panels}>
            <section className={dashboardStyles.panel} aria-labelledby="home-needs">
              <h2 id="home-needs" className={dashboardStyles.sectionTitle}>
                Low or out of stock
              </h2>
              <div className={listStyles.tableWrap}>
                <table className={listStyles.table}>
                  <thead>
                    <tr>
                      <th scope="col">Item</th>
                      <th scope="col" className={styles.numeric}>
                        On hand
                      </th>
                      <th scope="col" className={styles.numeric}>
                        Reorder at
                      </th>
                      <th scope="col" className={styles.numeric}>
                        Incoming
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.needs_stock.map((row) => (
                      <tr key={row.item_id}>
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link to={`${base}/catalog/items/${row.item_id}`} className={listStyles.primary}>
                              {row.name}
                            </Link>
                            <span className={styles.out}>{STOCK_STATUS[row.status].label}</span>
                          </div>
                        </th>
                        <td className={styles.numeric}>{whole(row.on_hand)}</td>
                        <td className={styles.numeric}>{whole(row.reorder_point)}</td>
                        <td className={styles.numeric}>{row.incoming ? whole(row.incoming) : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {data.needs_stock.length === 0 && (
                  <p className={listStyles.empty}>Every tracked item has enough stock.</p>
                )}
              </div>
            </section>

            <section className={dashboardStyles.panel} aria-labelledby="home-recent">
              <h2 id="home-recent" className={dashboardStyles.sectionTitle}>
                Latest movements
              </h2>
              <div className={listStyles.tableWrap}>
                <table className={listStyles.table}>
                  <thead>
                    <tr>
                      <th scope="col">Item</th>
                      <th scope="col">Document</th>
                      <th scope="col" className={styles.numeric}>
                        Change
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.recent.map((row) => {
                      const link = movementLink(membership.org_slug, row);
                      const number = documentNo(row);
                      const name = number || row.kind_label;
                      return (
                        <tr key={row.id}>
                          <th scope="row">
                            <div className={listStyles.stack}>
                              <Link to={`${base}/catalog/items/${row.item}`} className={listStyles.primary}>
                                {row.item_name}
                              </Link>
                              <span className={listStyles.sub}>{longDate(row.movement_date)}</span>
                            </div>
                          </th>
                          <td>
                            <div className={listStyles.stack}>
                              {link ? <Link to={link}>{name}</Link> : <span>{name}</span>}
                              {number && (
                                <span className={listStyles.sub}>{row.kind_label}</span>
                              )}
                            </div>
                          </td>
                          <td className={`${styles.numeric} ${row.quantity > 0 ? styles.in : styles.out}`}>
                            {signed(row.quantity)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {data.recent.length === 0 && (
                  <p className={listStyles.empty}>
                    No stock has moved yet. Tick Track inventory on an item to begin.
                  </p>
                )}
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
