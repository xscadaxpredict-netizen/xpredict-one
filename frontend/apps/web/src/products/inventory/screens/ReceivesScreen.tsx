/**
 * Inventory -> Inbound -> PURCHASE RECEIVES (Step 2, 2026-12-23): goods coming in.
 *
 *   To receive   sent purchase orders with goods still to arrive, each with Receive
 *   Received     every receive (GRN), opening beside the list; Void takes it back
 *
 * Goods billed before anybody received them came in with the bill and show here too.
 */

import { useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { VoidReasonDialog } from "../../accounts/components/VoidReasonDialog";
import { longDate } from "../../dms/sales/components/salesWords";
import type { GoodsReceive } from "../api/movement";
import { PurchaseReceivePanel, ReceiveStatusBadge } from "../components/PurchaseReceivePanel";
import { today, whole } from "../components/stockWords";
import { useReceivableOrders, useReceives, useVoidReceive } from "../hooks/useMovement";
import styles from "../components/Inventory.module.css";

type Tab = "pending" | "received";

const total = <T,>(rows: T[], pick: (row: T) => number) =>
  rows.reduce((sum, row) => sum + pick(row), 0);

export function ReceivesScreen() {
  const { membership } = useShellContext();
  const { receiveId } = useParams<{ receiveId: string }>();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const basePath = `/${membership.org_slug}/inventory/inbound/receives`;
  const orders = useReceivableOrders();
  const receives = useReceives();
  const voidIt = useVoidReceive();
  const [voiding, setVoiding] = useState<GoodsReceive | null>(null);
  const query = usePageSearch((state) => state.query)
    .trim()
    .toLowerCase();

  // A receive opened by its link is on the Received tab, whatever the address says.
  const tab: Tab = receiveId || params.get("tab") === "received" ? "received" : "pending";
  const current = tab === "pending" ? orders : receives;
  const has = (...words: string[]) => words.join(" ").toLowerCase().includes(query);
  const pending = orders.data?.filter((po) =>
    has(po.po_no, po.vendor_name, ...po.lines.map((l) => l.item_name)),
  );
  const done = receives.data?.filter((r) =>
    has(r.receive_no, r.po_no, r.vendor_name, r.challan_no, r.bill_no),
  );
  const selected = receiveId ? receives.data?.find((r) => r.id === receiveId) : undefined;

  const pick = (next: Tab) => {
    if (receiveId) void navigate(next === "received" ? `${basePath}?tab=received` : basePath);
    else setParams(next === "received" ? { tab: "received" } : {}, { replace: true });
  };
  const receivePath = (poId: string) =>
    `${basePath}/new?po=${poId}&back=${encodeURIComponent(pathname + search)}`;

  const menu = (receive: GoodsReceive) => (
    <RowMenu
      label={`More actions for ${receive.receive_no}`}
      items={[
        { label: "View details", onSelect: () => void navigate(`${basePath}/${receive.id}`) },
        ...(receive.status === "RECEIVED" && !receive.bill_id
          ? [{ label: "Void", danger: true, onSelect: () => setVoiding(receive) }]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Purchase Receives</h1>
      </div>

      <div className={listStyles.tabs} role="tablist" aria-label="Purchase receives">
        {(
          [
            ["pending", `To receive${orders.data ? ` (${String(orders.data.length)})` : ""}`],
            ["received", "Received"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={listStyles.tab}
            onClick={() => pick(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {current.isPending && (
            <TableSkeleton label="receives" columns={[180, 200, 90, 90, 90, 110]} rows={5} />
          )}
          {current.isError && (
            <ErrorState
              title="Could not load purchase receives"
              code={asProblem(current.error).code}
              traceId={asProblem(current.error).trace_id}
              onRetry={() => void current.refetch()}
            />
          )}

          {tab === "pending" && pending && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Purchase orders whose goods have not all arrived.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Purchase order</th>
                    <th scope="col">Vendor</th>
                    <th scope="col">Expected</th>
                    <th scope="col" className={styles.numeric}>
                      Ordered
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Received
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Still to come
                    </th>
                    <th scope="col">
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {pending.map((po) => {
                    const late =
                      po.expected_delivery_date !== null && po.expected_delivery_date < today();
                    const names = po.lines.filter((l) => l.pending > 0).map((l) => l.item_name);
                    return (
                      <tr key={po.id}>
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <span className={`${listStyles.primary} ${styles.nowrap}`}>
                              {po.po_no}
                            </span>
                            <span className={listStyles.sub}>
                              {names.slice(0, 2).join(", ")}
                              {names.length > 2 ? ` and ${String(names.length - 2)} more` : ""}
                            </span>
                          </div>
                        </th>
                        <td>{po.vendor_name}</td>
                        <td className={styles.nowrap}>
                          {po.expected_delivery_date ? longDate(po.expected_delivery_date) : "—"}
                          {late && <div className={styles.out}>Late</div>}
                        </td>
                        <td className={styles.numeric}>{whole(total(po.lines, (l) => l.ordered))}</td>
                        <td className={styles.numeric}>
                          {whole(total(po.lines, (l) => l.accepted))}
                        </td>
                        <td className={styles.numeric}>
                          <strong>{whole(total(po.lines, (l) => l.pending))}</strong>
                        </td>
                        <td className={styles.nowrap}>
                          <Link to={receivePath(po.id)} className={styles.rowButton}>
                            Receive goods
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {pending.length === 0 && (
                <p className={listStyles.empty}>
                  {query
                    ? "No purchase order waiting for goods matches."
                    : "Nothing to receive. A purchase order shows here once it is sent, with items picked from Items."}
                </p>
              )}
            </div>
          )}

          {tab === "received" && done && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every goods receive. Select one to see its items.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Receive</th>
                    <th scope="col">Vendor</th>
                    <th scope="col">Date</th>
                    <th scope="col" className={styles.numeric}>
                      Accepted
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Rejected
                    </th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {done.map((receive) => {
                    const isOpen = receive.id === selected?.id;
                    const rejected = total(receive.lines, (l) => l.rejected);
                    return (
                      <tr
                        key={receive.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${receive.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${receive.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {receive.receive_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {[receive.po_no, receive.bill_no && `with ${receive.bill_no}`]
                                .filter(Boolean)
                                .join(" · ")}
                            </span>
                          </div>
                        </th>
                        <td>{receive.vendor_name}</td>
                        <td className={styles.nowrap}>{longDate(receive.receive_date)}</td>
                        <td className={styles.numeric}>
                          {whole(total(receive.lines, (l) => l.accepted))}
                        </td>
                        <td className={`${styles.numeric} ${rejected ? styles.out : ""}`}>
                          {rejected ? whole(rejected) : "—"}
                        </td>
                        <td>
                          <ReceiveStatusBadge receive={receive} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(receive)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {done.length === 0 && (
                <p className={listStyles.empty}>
                  {query ? "No receive matches." : "Nothing received yet."}
                </p>
              )}
            </div>
          )}

          {receiveId && receives.data && !selected && (
            <p className={listStyles.missing} role="status">
              That receive no longer exists.{" "}
              <Link to={`${basePath}?tab=received`} className={listStyles.linkButton}>
                Back to all receives
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <PurchaseReceivePanel
              key={selected.id}
              receive={selected}
              menu={menu(selected)}
              onClose={() => void navigate(`${basePath}?tab=received`)}
            />
          </div>
        )}
      </div>

      <VoidReasonDialog
        recordNo={voiding?.receive_no ?? null}
        noun="receive"
        description="Its goods leave stock again and the purchase order goes back to waiting for them. Refused if some are already sold, or once the order is billed."
        pending={voidIt.isPending}
        onVoid={(reason, callbacks) =>
          voiding && voidIt.mutate({ id: voiding.id, reason }, callbacks)
        }
        onClose={() => setVoiding(null)}
      />
    </div>
  );
}
