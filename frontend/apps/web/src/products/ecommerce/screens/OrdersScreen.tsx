import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { dmsAccess } from "../../../shared/appContext";
import { useShellContext } from "../../../shell/context";
import { useListFilter } from "../../../shared/useListFilter";
import { usePageSearch } from "../../../stores/pageSearchStore";
import type { PurchaseOrder, PurchaseOrderStatus } from "../../dms/purchase/api/types";
import { CancelPODialog, SendPODialog } from "../../dms/purchase/components/PurchaseOrderDialogs";
import { PurchaseOrderDocument } from "../../dms/purchase/components/PurchaseOrderDocument";
import { POStatusBadge, PurchaseOrderPanel } from "../../dms/purchase/components/PurchaseOrderPanel";
import { longDate, money } from "../../dms/purchase/components/purchaseWords";
import { useDeletePurchaseOrder, usePurchaseOrders } from "../../dms/purchase/hooks/usePurchase";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import styles from "../../dms/sales/screens/Sales.module.css";

type Filter = "all" | "ONLINE" | PurchaseOrderStatus;

const FILTERS = [
  { value: "all", label: "All purchase orders" },
  { value: "ONLINE", label: "Online orders" },
  { value: "DRAFT", label: "Draft" },
  { value: "SENT", label: "Sent" },
  { value: "CANCELLED", label: "Cancelled" },
] as const;

/** What checkout writes on an online order (the server's `ECOMMERCE_ORDER_REF`). */
const ONLINE_REF = "ECOMMERCE";

function keeps(po: PurchaseOrder, filter: Filter): boolean {
  if (filter === "all") return true;
  if (filter === "ONLINE") return po.reference_no === ONLINE_REF;
  return po.status === filter;
}

function matches(po: PurchaseOrder, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return [po.po_no, po.vendor_name, po.reference_no, po.delivery_address].some((p) =>
    p.toLowerCase().includes(q),
  );
}

export function OrdersScreen() {
  const { membership } = useShellContext();
  // Open to everybody in E-commerce until it has its own permissions (the owner, 2026-12-16).
  const access = dmsAccess(membership);
  const { data: orders, isPending, isError, error, refetch } = usePurchaseOrders();
  const deletePO = useDeletePurchaseOrder();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useListFilter<Filter>(FILTERS, "all");
  // `?order=` opens one order: the Dashboard's links.
  const [search] = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(search.get("order"));

  const [viewing, setViewing] = useState<PurchaseOrder | null>(null);
  const [sending, setSending] = useState<PurchaseOrder | null>(null);
  const [cancelling, setCancelling] = useState<PurchaseOrder | null>(null);
  const [notice, setNotice] = useState<{
    title: string;
    message: string;
    onConfirm?: () => void;
  } | null>(null);

  const canSend = access.can("dms.order.approve");
  const canDelete = access.can("dms.order.update");

  const shown = orders?.filter(
    (po) => keeps(po, filter) && matches(po, query),
  );
  const selected = selectedId ? orders?.find((po) => po.id === selectedId) : undefined;

  const handleDelete = (po: PurchaseOrder) =>
    setNotice({
      title: "Delete draft purchase order",
      message: `Delete draft ${po.po_no}? This cannot be undone.`,
      onConfirm: () =>
        deletePO.mutate(po.id, {
          onSuccess: () => {
            if (po.id === selected?.id) setSelectedId(null);
          },
          onError: (err) =>
            setNotice({
              title: "Couldn't delete",
              message: apiErrorMessage(err, "Could not delete draft purchase order."),
            }),
        }),
    });

  const menu = (po: PurchaseOrder) => {
    const isDraft = po.status === "DRAFT";
    const isSent = po.status === "SENT";
    return (
      <RowMenu
        label={`More actions for ${po.po_no}`}
        items={[
          { label: "View document", onSelect: () => setViewing(po) },
          { label: "Send to vendor", disabled: !isDraft || !canSend, onSelect: () => setSending(po) },
          {
            label: "Cancel",
            danger: true,
            disabled: !(isDraft || isSent) || !canSend,
            onSelect: () => setCancelling(po),
          },
          {
            label: "Delete draft",
            danger: true,
            disabled: !isDraft || !canDelete,
            onSelect: () => handleDelete(po),
          },
        ]}
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Purchase Orders</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="ecommerce-po-filter"
          value={filter}
          options={FILTERS}
          onChange={setFilter}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 purchase order" : `${String(shown.length)} purchase orders`}
          </span>
        )}
        <span className={listStyles.spacer} />
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="purchase orders" columns={[180, 220, 120, 120, 96, 56]} rows={6} />
          )}

          {isError && (
            <ErrorState
              title="Couldn't load purchase orders"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && shown.length === 0 && (
            <div className={listStyles.empty}>
              <h2>{query ? "No matching purchase orders" : "No purchase orders yet"}</h2>
              <p>
                {query
                  ? `Nothing matched "${query}".`
                  : "Purchase orders raised from Store Catalog or DMS Purchase will appear here."}
              </p>
            </div>
          )}

          {shown && shown.length > 0 && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every purchase order. Select one to see its details, items and history.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Purchase Order</th>
                    <th scope="col">Vendor</th>
                    <th scope="col" className={styles.numericHead}>
                      Amount
                    </th>
                    <th scope="col">PO Date</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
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
                          <div className={listStyles.stack}>
                            <span className={`${listStyles.primary} ${styles.nowrap}`}>
                              {po.po_no}
                            </span>
                            {po.reference_no && (
                              <span className={`${listStyles.sub} ${styles.nowrap}`}>
                                Ref: {po.reference_no}
                              </span>
                            )}
                          </div>
                        </th>
                        <td>
                          <span className={styles.cellText}>{po.vendor_name || "Store Order"}</span>
                        </td>
                        <td className={`${styles.numeric} ${styles.nowrap}`}>
                          {money(po.total_amount)}
                        </td>
                        <td className={styles.nowrap}>{longDate(po.po_date)}</td>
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
      <SendPODialog order={sending} onClose={() => setSending(null)} />
      <CancelPODialog order={cancelling} onClose={() => setCancelling(null)} />

      <ConfirmDialog
        open={notice !== null}
        title={notice?.title ?? ""}
        message={notice?.message ?? ""}
        intent={notice?.onConfirm ? "danger" : undefined}
        confirmLabel={notice?.onConfirm ? "Delete" : "OK"}
        onConfirm={() => {
          notice?.onConfirm?.();
          setNotice(null);
        }}
        onCancel={() => setNotice(null)}
      />
    </div>
  );
}
