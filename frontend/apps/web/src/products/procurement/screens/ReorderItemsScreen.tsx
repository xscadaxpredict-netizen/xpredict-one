/**
 * Procurement -> Buying -> ITEMS TO REORDER (the owner, 2026-12-24): what the store is
 * running out of, and a purchase order for it. Procurement's own page and endpoint: the
 * buyer needs no Inventory. How many to order, and from whom, is decided on the order.
 */

import { useNavigate } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import { dashboardStyles } from "../../../shared/components/Dashboard";
import { organisationHas } from "../../../shared/otherApp";
import { useShellContext } from "../../../shell/context";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { useReorderItems } from "../dashboard";
import styles from "./ReorderItems.module.css";

export function ReorderItemsScreen() {
  const { membership } = useShellContext();
  const buying = `/${membership.org_slug}/procurement/buying`;
  const navigate = useNavigate();
  const { data, isPending, isError, error, refetch } = useReorderItems();
  const query = usePageSearch((state) => state.query)
    .trim()
    .toLowerCase();
  const rows = data?.filter((r) => `${r.name} ${r.item_code}`.toLowerCase().includes(query));

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Items to Reorder</h1>
      </div>

      {isPending && (
        <TableSkeleton label="items to reorder" columns={[240, 90, 90, 90, 150]} rows={5} />
      )}
      {isError && (
        <ErrorState
          title="Could not load the items to reorder"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {rows && (
        <div className={listStyles.tableWrap}>
          <table className={`${listStyles.table} ${styles.table}`}>
            <caption className={listStyles.visuallyHidden}>
              Items at or below their reorder level.
            </caption>
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col" className={styles.numeric}>
                  In stock
                </th>
                <th scope="col" className={styles.numeric}>
                  Reorder at
                </th>
                <th scope="col" className={styles.numeric}>
                  On order
                </th>
                <th scope="col">
                  <span className={listStyles.visuallyHidden}>Order it</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.item_id}>
                  <th scope="row">
                    <div className={listStyles.stack}>
                      <span>{row.name}</span>
                      <span className={row.status === "OUT" ? dashboardStyles.late : listStyles.sub}>
                        {row.status === "OUT" ? "Out of stock" : "Low stock"}
                      </span>
                    </div>
                  </th>
                  <td className={styles.numeric}>
                    {row.on_hand} {row.unit}
                  </td>
                  <td className={styles.numeric}>{row.reorder_point ?? "—"}</td>
                  <td className={styles.numeric}>{row.incoming || "—"}</td>
                  <td className={styles.numeric}>
                    <button
                      type="button"
                      className={styles.order}
                      aria-label={`Create purchase order for ${row.name}`}
                      onClick={() =>
                        void navigate(
                          `${buying}/orders/new?item=${row.item_id}&back=${encodeURIComponent(`${buying}/reorder`)}`,
                        )
                      }
                    >
                      Create order
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && (
            <p className={listStyles.empty}>
              {query
                ? "No item matches."
                : organisationHas(membership, "inventory")
                  ? "Every tracked item has enough stock."
                  : "Your organisation does not have the Inventory app, so no stock is counted."}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
