/**
 * Inventory -> Stock -> STOCK LEDGER (Step 1, 2026-12-22; all items since 2026-12-23).
 *
 *   no item picked   every item's movements, newest first (the owner: the page opened
 *                    empty until an item was chosen)
 *   an item picked   its passbook: opening balance, movements oldest first with the
 *                    running balance, closing balance
 *
 * Read-only: a mistake is fixed by a reverse entry, never an edit. The topbar's box
 * searches either by item, document or note.
 */

import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import { ErrorState, TableSkeleton, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import type { AllMovements, ItemMovement, Ledger, Movement } from "../api/stock";
import { documentNo, movementLink, signed, whole } from "../components/stockWords";
import { useLedger, useMovements, useStockOnHand } from "../hooks/useStock";
import styles from "../components/Inventory.module.css";

export function StockLedgerScreen() {
  const [params, setParams] = useSearchParams();
  const itemId = params.get("item") ?? "";
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  const query = usePageSearch((state) => state.query)
    .trim()
    .toLowerCase();
  const stock = useStockOnHand();
  const all = useMovements(from, to, !itemId);
  const ledger = useLedger(itemId, from, to);
  const current = itemId ? ledger : all;

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Stock Ledger</h1>
      </div>

      <div className={`${styles.ledgerHead} ${styles.sectionGap}`} style={{ marginBottom: 16 }}>
        <label className={styles.field}>
          Item
          <select
            className={styles.wide}
            value={itemId}
            onChange={(event) => setParam("item", event.target.value)}
          >
            <option value="">All items</option>
            {stock.data?.items.map((row) => (
              <option key={row.item_id} value={row.item_id}>
                {row.name}
                {row.item_code ? ` (${row.item_code})` : ""}
              </option>
            ))}
          </select>
        </label>
        <label className={styles.field}>
          From
          <input type="date" value={from} onChange={(e) => setParam("from", e.target.value)} />
        </label>
        <label className={styles.field}>
          To
          <input type="date" value={to} onChange={(e) => setParam("to", e.target.value)} />
        </label>
      </div>

      {current.isPending && (
        <TableSkeleton label="ledger" columns={[100, 160, 140, 110, 70, 70, 80, 90]} rows={6} />
      )}
      {current.isError && (
        <ErrorState
          title="Could not load the ledger"
          code={asProblem(current.error).code}
          traceId={asProblem(current.error).trace_id}
          onRetry={() => void current.refetch()}
        />
      )}

      {!itemId && all.data && (
        <EveryItem data={all.data} query={query} onPick={(id) => setParam("item", id)} />
      )}
      {itemId && ledger.data && <OneItem data={ledger.data} query={query} from={from} to={to} />}
    </div>
  );
}

function EveryItem({
  data,
  query,
  onPick,
}: {
  data: AllMovements;
  query: string;
  onPick: (itemId: string) => void;
}) {
  const rows = data.rows.filter((row) => matches(row, query, row.item_name, row.item_code));
  return (
    <div className={listStyles.tableWrap}>
      <table className={listStyles.table}>
        <caption className={listStyles.visuallyHidden}>
          Every item&apos;s stock movements, newest first. Select an item for its own ledger.
        </caption>
        <Head withItem />
        <tbody>
          {rows.map((row) => (
            <Row key={row.id} movement={row} balance={row.balance} item={itemButton(row, onPick)} />
          ))}
        </tbody>
      </table>
      {rows.length === 0 && (
        <p className={listStyles.empty}>
          {query
            ? "No movement matches."
            : data.rows.length === 0
              ? "No stock has moved in this period. Tick Track inventory on an item to begin."
              : ""}
        </p>
      )}
      {data.more && (
        <p className={styles.muted} style={{ padding: "8px 16px" }}>
          Showing the latest {whole(data.rows.length)} movements. Pick an item or dates for older
          ones.
        </p>
      )}
    </div>
  );
}

function itemButton(row: ItemMovement, onPick: (itemId: string) => void) {
  return (
    <button type="button" className={styles.linkButton} onClick={() => onPick(row.item)}>
      {row.item_name}
    </button>
  );
}

function OneItem({
  data,
  query,
  from,
  to,
}: {
  data: Ledger;
  query: string;
  from: string;
  to: string;
}) {
  const rows = data.rows.filter((row) => matches(row, query));
  return (
    <div className={listStyles.tableWrap}>
      <table className={listStyles.table}>
        <caption className={listStyles.visuallyHidden}>
          Stock ledger of {data.name}, valued at {rupees(data.cost_price)} per unit.
        </caption>
        <Head />
        <tbody>
          <tr>
            <th scope="row" colSpan={5} className={styles.strong}>
              Opening balance{from ? ` on ${longDate(from)}` : ""}
            </th>
            <td className={styles.numeric}>{whole(data.opening)}</td>
            <td className={styles.numeric}>{rupees(data.opening_value)}</td>
          </tr>
          {rows.map((row) => (
            <Row key={row.id} movement={row} balance={row.balance} />
          ))}
          <tr className={styles.totalRow}>
            <th scope="row" colSpan={5}>
              Closing balance{to ? ` on ${longDate(to)}` : ""}
            </th>
            <td className={styles.numeric}>{whole(data.closing)}</td>
            <td className={styles.numeric}>{rupees(data.closing_value)}</td>
          </tr>
        </tbody>
      </table>
      {rows.length === 0 && (
        <p className={listStyles.empty}>
          {query ? "No movement matches." : "No movements in this period."}
        </p>
      )}
      <p className={styles.muted} style={{ padding: "8px 16px" }}>
        {signed(data.closing - data.opening)} {data.unit} over the period. Valued at{" "}
        {rupees(data.cost_price)} per unit (the item&apos;s cost price).
      </p>
    </div>
  );
}

function Head({ withItem = false }: { withItem?: boolean }) {
  return (
    <thead>
      <tr>
        <th scope="col">Date</th>
        {withItem && <th scope="col">Item</th>}
        <th scope="col">Document</th>
        <th scope="col">Type</th>
        {["In", "Out", "Balance", "Value change"].map((name) => (
          <th key={name} scope="col" className={styles.numeric}>
            {name}
          </th>
        ))}
      </tr>
    </thead>
  );
}

function Row({
  movement,
  balance,
  item,
}: {
  movement: Movement;
  balance: number;
  /** Whose it is, when the list holds many items'. */
  item?: ReactNode;
}) {
  const { membership } = useShellContext();
  const link = movementLink(membership.org_slug, movement);
  const { quantity, note, kind_label: kind } = movement;
  const number = documentNo(movement);
  return (
    <tr>
      <td className={styles.nowrap}>{longDate(movement.movement_date)}</td>
      {item && <th scope="row">{item}</th>}
      <td>
        {link ? <Link to={link}>{number}</Link> : number || note || "—"}
        {note && number && note !== kind && <div className={styles.muted}>{note}</div>}
      </td>
      <td>{kind}</td>
      <td className={`${styles.numeric} ${styles.in}`}>{quantity > 0 ? whole(quantity) : ""}</td>
      <td className={`${styles.numeric} ${styles.out}`}>{quantity < 0 ? whole(-quantity) : ""}</td>
      <td className={styles.numeric}>{whole(balance)}</td>
      <td className={styles.numeric}>
        {Number(movement.value) >= 0 ? "+" : "−"}
        {rupees(Math.abs(Number(movement.value)))}
      </td>
    </tr>
  );
}

function matches(movement: Movement, query: string, ...more: string[]): boolean {
  return [documentNo(movement), movement.note, movement.kind_label, ...more]
    .join(" ")
    .toLowerCase()
    .includes(query);
}
