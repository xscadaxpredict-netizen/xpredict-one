/**
 * The stock totals above Inventory -> Items (2026-12-22; the owner: no separate Stock On
 * Hand page): total stock value (the inventory asset), items tracked, low and out of stock.
 */

import { rupees } from "../../dms/sales/components/salesWords";
import { useStockOnHand } from "../hooks/useStock";
import { whole } from "./stockWords";
import styles from "./Inventory.module.css";

export function StockSummary() {
  const { data } = useStockOnHand();
  if (!data) return null;
  const low = data.items.filter((r) => r.status === "LOW").length;
  const out = data.items.filter((r) => r.status === "OUT").length;
  return (
    <div className={styles.tiles}>
      <Tile label="Total stock value" value={rupees(data.total_value)} />
      <Tile label="Items tracked" value={whole(data.items.length)} />
      <Tile label="Low stock" value={whole(low)} />
      <Tile label="Out of stock" value={whole(out)} />
    </div>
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
