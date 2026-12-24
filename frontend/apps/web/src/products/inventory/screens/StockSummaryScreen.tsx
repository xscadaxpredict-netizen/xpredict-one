/**
 * Inventory -> Reports -> STOCK SUMMARY (Step 4, 2026-12-23): each item's opening, in, out
 * and closing stock for a period, and its value. The total is the inventory asset as on
 * the last day of the period.
 */

import { Link } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { PeriodFilter, usePeriodFilter } from "../../../shared/components/PeriodFilter";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import { whole } from "../components/stockWords";
import { useStockSummary } from "../hooks/useMovement";
import styles from "../components/Inventory.module.css";

export function StockSummaryScreen() {
  const { membership } = useShellContext();
  const period = usePeriodFilter({ period: "this_month" });
  const { from = "", to = "" } = period.range;
  const { data, isPending, isError, error, refetch } = useStockSummary(from, to);
  const query = usePageSearch((state) => state.query)
    .trim()
    .toLowerCase();
  const rows = data?.rows.filter((r) => `${r.name} ${r.item_code}`.toLowerCase().includes(query));
  const range = new URLSearchParams({ ...(from && { from }), ...(to && { to }) });

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Stock Summary</h1>
      </div>
      <div className={listStyles.toolbar}>
        <PeriodFilter id="stock-summary" state={period.state} onChange={period.setState} />
      </div>

      {isPending && (
        <TableSkeleton label="stock summary" columns={[220, 80, 80, 80, 80, 110, 120]} rows={6} />
      )}
      {isError && (
        <ErrorState
          title="Could not load the stock summary"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {rows && (
        <>
          <div className={listStyles.tableWrap}>
            <table className={listStyles.table}>
              <caption className={listStyles.visuallyHidden}>Stock of each item in the period.</caption>
              <thead>
                <tr>
                  <th scope="col">Item</th>
                  {["Opening", "In", "Out", "Closing", "Cost price", "Value"].map((name) => (
                    <th key={name} scope="col" className={styles.numeric}>
                      {name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.item_id}>
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <Link
                          to={`/${membership.org_slug}/inventory/stock/ledger?item=${row.item_id}&${range.toString()}`}
                          className={listStyles.primary}
                        >
                          {row.name}
                        </Link>
                        <span className={listStyles.sub}>
                          {[row.item_code, row.unit].filter(Boolean).join(" · ")}
                        </span>
                      </div>
                    </th>
                    <td className={styles.numeric}>{whole(row.opening)}</td>
                    <td className={`${styles.numeric} ${styles.in}`}>{whole(row.quantity_in)}</td>
                    <td className={`${styles.numeric} ${styles.out}`}>{whole(row.quantity_out)}</td>
                    <td className={styles.numeric}>
                      <strong>{whole(row.closing)}</strong>
                    </td>
                    <td className={styles.numeric}>{rupees(row.cost_price)}</td>
                    <td className={styles.numeric}>{rupees(row.value)}</td>
                  </tr>
                ))}
                {rows.length > 0 && (
                  <tr className={styles.totalRow}>
                    <th scope="row">Total stock value</th>
                    <td colSpan={5} />
                    <td className={styles.numeric}>
                      {rupees(rows.reduce((sum, row) => sum + Number(row.value), 0))}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            {rows.length === 0 && (
              <p className={listStyles.empty}>
                {query ? "No item matches." : "No item tracks stock yet."}
              </p>
            )}
          </div>
          <p className={`${styles.muted} ${styles.sectionGap}`}>
            Closing stock {to ? `as on ${longDate(to)}` : "as of today"}, valued at each item&apos;s
            cost price. Select an item for its ledger.
          </p>
        </>
      )}
    </div>
  );
}
