import { useState } from "react";
import { PackageIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { usePageSearch } from "../../../stores/pageSearchStore";
import type { PurchaseOrder, PurchaseOrderStatus } from "../../dms/purchase/api/types";
import { PurchaseOrderDocument } from "../../dms/purchase/components/PurchaseOrderDocument";
import { POStatusBadge, PurchaseOrderPanel } from "../../dms/purchase/components/PurchaseOrderPanel";
import { longDate, money } from "../../dms/purchase/components/purchaseWords";
import salesStyles from "../../dms/sales/screens/Sales.module.css";
import { useMyOrders } from "../hooks/useEcommerce";

type Filter = "all" | PurchaseOrderStatus;

const FILTERS = [
  { value: "all", label: "All orders" },
  { value: "DRAFT", label: "Draft" },
  { value: "SENT", label: "Sent" },
  { value: "CANCELLED", label: "Cancelled" },
] as const;

export function MyOrdersScreen() {
  const { data: orders, isPending, isError, error, refetch } = useMyOrders();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [viewing, setViewing] = useState<PurchaseOrder | null>(null);

  const q = query.trim().toLowerCase();
  const shown = orders?.filter((po) => {
    if (filter !== "all" && po.status !== filter) return false;
    if (!q) return true;
    return [po.po_no, po.vendor_name, po.reference_no, po.status].some((p) =>
      p?.toLowerCase().includes(q),
    );
  });

  const selected = selectedId ? orders?.find((o) => o.id === selectedId) : undefined;

  const menu = (po: PurchaseOrder) => (
    <RowMenu
      label={`More actions for ${po.po_no}`}
      items={[
        { label: "View document", onSelect: () => setViewing(po) },
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>My Orders</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="ecommerce-my-orders-filter"
          value={filter}
          options={FILTERS}
          onChange={setFilter}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 order" : `${String(shown.length)} orders`}
          </span>
        )}
        <span className={listStyles.spacer} />
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="orders" columns={[180, 200, 120, 110, 96, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Couldn't load orders"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && shown.length === 0 && (
            <div className={listStyles.empty}>
              <PackageIcon size={32} style={{ margin: "0 auto 8px", opacity: 0.45 }} />
              <h2>{query ? "No matching orders" : "No orders found."}</h2>
              <p>
                {query
                  ? `Nothing matched "${query}".`
                  : "Orders placed from Store Catalog will appear here."}
              </p>
            </div>
          )}

          {shown && shown.length > 0 && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <thead>
                  <tr>
                    <th scope="col">Order ID</th>
                    <th scope="col">Site / Customer</th>
                    <th scope="col">Date</th>
                    <th scope="col" className={salesStyles.numericHead}>
                      Total
                    </th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Action</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((po) => {
                    const isOpen = po.id === selected?.id;
                    return (
                      <tr
                        key={po.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => setSelectedId(isOpen ? null : po.id)}
                      >
                        <th scope="row">
                          <span className={`${listStyles.primary} ${salesStyles.nowrap}`}>
                            {po.po_no}
                          </span>
                        </th>
                        <td>{po.vendor_name || "Store Order"}</td>
                        <td className={salesStyles.nowrap}>{longDate(po.po_date)}</td>
                        <td className={`${salesStyles.numeric} ${salesStyles.nowrap}`}>
                          {money(po.total_amount)}
                        </td>
                        <td>
                          <POStatusBadge status={po.status} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(po)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <PurchaseOrderPanel
              key={selected.id}
              order={selected}
              menu={menu(selected)}
              onClose={() => setSelectedId(null)}
            />
          </div>
        )}
      </div>

      <PurchaseOrderDocument order={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}
