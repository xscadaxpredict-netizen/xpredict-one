import { useState } from "react";
import { dmsAccess } from "../../../../shared/appContext";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useListFilter } from "../../../../shared/useListFilter";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { PurchaseOrder, PurchaseOrderStatus } from "../api/types";
import { useDeletePurchaseOrder, usePurchaseOrders } from "../hooks/usePurchase";
import { POStatusCell, PurchaseOrderPanel } from "../components/PurchaseOrderPanel";
import { PurchaseOrderDocument } from "../components/PurchaseOrderDocument";
import { CancelPODialog, SendPODialog } from "../components/PurchaseOrderDialogs";
import { longDate, money } from "../components/purchaseWords";
import { MADE_BY, appName, listsEveryAppsOrders, useCreatedIn } from "../../../../shared/createdIn";
import styles from "../../sales/screens/Sales.module.css";

type Filter = "all" | "TO_RECEIVE" | PurchaseOrderStatus;

const FILTERS = [
  { value: "all", label: "All purchase orders" },
  { value: "DRAFT", label: "Draft" },
  { value: "SENT", label: "Sent" },
  { value: "TO_RECEIVE", label: "Waiting for goods" },
  { value: "CANCELLED", label: "Cancelled" },
] as const;

function keeps(po: PurchaseOrder, filter: Filter): boolean {
  if (filter === "all") return true;
  if (filter === "TO_RECEIVE") {
    return po.receive_status === "NOT_RECEIVED" || po.receive_status === "PARTIALLY_RECEIVED";
  }
  return po.status === filter;
}

export function PurchaseOrdersScreen({
  basePath: customBasePath,
  billsPath,
  receivesPath,
}: {
  basePath?: string;
  /** Accounts (2026-12-15): where its bills live -- turns on Create bill / Open bill. */
  billsPath?: string;
  /** Where Inventory receives goods (2026-12-23) -- turns on Receive goods. */
  receivesPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const access = dmsAccess(membership);
  const { data: orders, isPending, isError, error, refetch } = usePurchaseOrders();
  const deletePO = useDeletePurchaseOrder();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useListFilter<Filter>(FILTERS, "all");

  const { poId } = useParams<{ poId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = customBasePath ?? `/${membership.org_slug}/dms/purchase/orders`;
  const canCreate = access.can("dms.purchase_order.create");

  const [viewing, setViewing] = useState<PurchaseOrder | null>(null);
  const [sending, setSending] = useState<PurchaseOrder | null>(null);
  const [cancelling, setCancelling] = useState<PurchaseOrder | null>(null);
  const [notice, setNotice] = useState<{
    title: string;
    message: string;
    onConfirm?: () => void;
  } | null>(null);

  const createdIn = useCreatedIn(orders, MADE_BY.purchaseOrders, {
    everyApps: listsEveryAppsOrders(),
  });
  const shown = orders?.filter(
    (po) => keeps(po, filter) && matches(po, query) && createdIn.matches(po),
  );
  const selected = poId ? orders?.find((po) => po.id === poId) : undefined;

  const handleDelete = (po: PurchaseOrder) =>
    setNotice({
      title: "Delete draft purchase order",
      message: `Delete draft ${po.po_no}? This cannot be undone.`,
      onConfirm: () =>
        deletePO.mutate(po.id, {
          onSuccess: () => {
            if (po.id === selected?.id) void navigate(basePath);
          },
          onError: (err) =>
            setNotice({ title: "Not deleted", message: apiErrorMessage(err, "Failed to delete.") }),
        }),
    });

  const menu = (po: PurchaseOrder) => (
    <RowMenu
      label={`More actions for ${po.po_no}`}
      items={[
        { label: "View / Print PO", onSelect: () => setViewing(po) },
        ...(po.status === "DRAFT"
          ? [
              {
                label: "Edit",
                disabled: !access.can("dms.purchase_order.update"),
                onSelect: () =>
                  void navigate(`${basePath}/${po.id}/edit?back=${encodeURIComponent(pathname)}`),
              },
              {
                label: "Mark as Sent",
                disabled: !access.can("dms.purchase_order.send"),
                onSelect: () => setSending(po),
              },
              {
                label: "Delete",
                danger: true,
                disabled: !access.can("dms.purchase_order.delete"),
                onSelect: () => handleDelete(po),
              },
            ]
          : []),
        ...(receivesPath &&
        (po.receive_status === "NOT_RECEIVED" || po.receive_status === "PARTIALLY_RECEIVED")
          ? [
              {
                label: "Receive goods",
                onSelect: () =>
                  void navigate(
                    `${receivesPath}/new?po=${po.id}&back=${encodeURIComponent(pathname)}`,
                  ),
              },
            ]
          : []),
        ...(billsPath && po.bill
          ? [
              {
                label: "Open bill",
                onSelect: () => void navigate(`${billsPath}/${po.bill?.id ?? ""}`),
              },
            ]
          : []),
        ...(billsPath && po.status === "SENT" && !po.bill
          ? [
              {
                label: "Create bill",
                onSelect: () =>
                  void navigate(
                    `${billsPath}/new?po=${po.id}&back=${encodeURIComponent(pathname)}`,
                  ),
              },
            ]
          : []),
        ...(po.status === "SENT"
          ? [
              {
                label: "Cancel PO",
                danger: true,
                // A billed order stays: void its bill first (Accounts, 2026-12-15).
                disabled:
                  !access.can("dms.purchase_order.cancel") ||
                  Boolean(po.bill) ||
                  // Nor one whose goods arrived: void the receive first (2026-12-23).
                  Boolean(po.received?.some((r) => r.accepted + r.rejected > 0)),
                onSelect: () => setCancelling(po),
              },
            ]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Purchase Orders</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="po-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {createdIn.filter}
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 purchase order" : `${String(shown.length)} purchase orders`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          onClick={() => {
            if (canCreate) void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`);
          }}
        >
          <PlusIcon />
          New Purchase Order
        </button>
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
                  : "Create a purchase order for a vendor to generate a printable PO."}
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
                    {createdIn.shown && <th scope="col">Created in</th>}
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
                        onClick={() => void navigate(`${basePath}/${po.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${po.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {po.po_no}
                            </Link>
                            {po.reference_no && (
                              <span className={`${listStyles.sub} ${styles.nowrap}`}>
                                Ref: {po.reference_no}
                              </span>
                            )}
                          </div>
                        </th>
                        <td>{po.vendor_name}</td>
                        <td className={styles.numericCell}>
                          <span className={styles.amount}>{money(po.total_amount)}</span>
                        </td>
                        <td className={styles.nowrap}>{longDate(po.po_date)}</td>
                        {createdIn.shown && (
                          <td className={styles.nowrap}>{appName(po.source_app)}</td>
                        )}
                        <td>
                          <POStatusCell order={po} />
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
              onClose={() => void navigate(basePath)}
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
        intent={notice?.onConfirm ? "danger" : "primary"}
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

function matches(po: PurchaseOrder, rawQuery: string): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  return [po.po_no, po.vendor_name, po.reference_no].some((part) =>
    part?.toLowerCase().includes(q),
  );
}
