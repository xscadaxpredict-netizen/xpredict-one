/**
 * An item's STOCK tab (Inventory -> Items -> the side panel, 2026-12-22): on hand,
 * reorder level, cost price, value, then the latest movements. The full history is
 * the Stock Ledger.
 */

import { Link } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import { useItemStock } from "../hooks/useStock";
import { STOCK_STATUS, documentNo, movementLink, signed, whole } from "./stockWords";
import styles from "./Inventory.module.css";

export function ItemStockTab({ itemId, unit }: { itemId: string; unit: string }) {
  const { membership } = useShellContext();
  const { data, isPending, isError, error, refetch } = useItemStock(itemId);

  if (isPending) return <TableSkeleton label="stock" columns={[80, 120, 80, 60, 60]} rows={3} />;
  if (isError)
    return (
      <ErrorState
        title="Could not load the stock"
        code={asProblem(error).code}
        traceId={asProblem(error).trace_id}
        onRetry={() => void refetch()}
      />
    );

  const status = STOCK_STATUS[data.status];
  const ledgerPath = `/${membership.org_slug}/inventory/stock/ledger?item=${itemId}`;
  return (
    <>
      <div className={styles.tiles}>
        <Tile label="On hand" value={`${whole(data.on_hand)} ${unit}`} />
        <Tile label="Reserved" value={whole(data.committed)} />
        <Tile label="Available" value={whole(data.available)} />
        <Tile label="Incoming" value={whole(data.incoming)} />
        <Tile label="Reorder level" value={whole(data.reorder_point)} />
        <Tile label="Cost price" value={rupees(data.cost_price)} />
        <Tile label="Stock value" value={rupees(data.value)} />
      </div>
      <p>
        <span className={styles.badge} data-tone={status.tone}>
          {status.label}
        </span>
      </p>
      <p className={styles.muted}>
        Reserved is on confirmed sales orders not invoiced yet. Incoming is ordered from
        vendors and not received yet.
      </p>

      <table className={`${styles.miniTable} ${styles.sectionGap}`}>
        <caption className={styles.muted} style={{ textAlign: "left", marginBottom: 8 }}>
          Latest movements
        </caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Document</th>
            <th scope="col">Type</th>
            <th scope="col" className={styles.numeric}>
              Change
            </th>
            <th scope="col" className={styles.numeric}>
              Balance
            </th>
          </tr>
        </thead>
        <tbody>
          {data.movements.map((movement) => {
            const link = movementLink(membership.org_slug, movement);
            return (
              <tr key={movement.id}>
                <td className={styles.nowrap}>{longDate(movement.movement_date)}</td>
                <td>
                  {link ? (
                    <Link to={link}>{documentNo(movement) || "—"}</Link>
                  ) : (
                    documentNo(movement) || movement.note || "—"
                  )}
                </td>
                <td>{movement.kind_label}</td>
                <td
                  className={`${styles.numeric} ${movement.quantity > 0 ? styles.in : styles.out}`}
                >
                  {signed(movement.quantity)}
                </td>
                <td className={styles.numeric}>{whole(movement.balance_after)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {data.movements.length === 0 && <p className={styles.muted}>No stock has moved yet.</p>}
      <p className={styles.sectionGap}>
        <Link to={ledgerPath}>Open the full stock ledger</Link>
      </p>
    </>
  );
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className={styles.tile}>
      <p className={styles.tileLabel}>{label}</p>
      <p className={styles.tileValue}>{value}</p>
    </div>
  );
}
