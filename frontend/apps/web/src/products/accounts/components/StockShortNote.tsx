/**
 * NOT ENOUGH STOCK, SAID WHILE THE LINES ARE TYPED (2026-12-23) -- under a sales order's or
 * an invoice's items in Accounts.
 *
 *   order     may promise more than there is (it can be bought in time): only told so
 *   invoice   takes the stock out, so Create is refused: told before it happens
 */

import { useOrgQuery } from "@xpredict/api-client";

import { request } from "../../../shared/api/request";
import styles from "../../inventory/components/Inventory.module.css";

interface Sellable {
  item_id: string;
  on_hand: number;
  available: number;
}

export interface StockLine {
  product_id?: string | null;
  quantity: number;
  name: string;
}

export function StockShortNote({
  kind,
  lines,
  orderId,
}: {
  kind: "order" | "invoice";
  lines: StockLine[];
  /** An order being edited: its own quantities are not counted against it. */
  orderId?: string;
}) {
  const { data } = useOrgQuery({
    key: ["inventory", "sellable", orderId ?? ""],
    queryFn: (org) =>
      request<Sellable[]>(
        `/api/v1/orgs/${org}/accounts/stock/${orderId ? `?order=${orderId}` : ""}`,
      ),
    staleTime: 0,
  });
  const wanted = new Map<string, StockLine>();
  for (const line of lines) {
    if (!line.product_id) continue;
    const before = wanted.get(line.product_id)?.quantity ?? 0;
    wanted.set(line.product_id, { ...line, quantity: before + line.quantity });
  }
  const short = (data ?? []).flatMap((stock) => {
    const line = wanted.get(stock.item_id);
    const have = kind === "order" ? stock.available : stock.on_hand;
    return line && line.quantity > have ? [{ ...line, have: Math.max(have, 0) }] : [];
  });
  if (short.length === 0) return null;
  return (
    <div className={styles.shortNote} role="status">
      <strong>
        {kind === "order"
          ? "More than is available. You can still save the order."
          : "Not enough stock. The invoice cannot be created until it is received."}
      </strong>
      {short.map((line) => (
        <div key={line.product_id}>
          {line.name}: {line.quantity} needed, {line.have}{" "}
          {kind === "order" ? "available" : "in stock"}
        </div>
      ))}
    </div>
  );
}
