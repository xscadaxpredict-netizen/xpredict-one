/**
 * Inventory -> Logistics -> SHIPMENTS & DELIVERY (Step 3, 2026-12-23): every package that
 * is not void and where it is -- to ship, on its way, delivered. A shipment is a package's
 * dispatch record (transporter, vehicle, LR, e-way bill); the delivery challan prints it.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { longDate } from "../../dms/sales/components/salesWords";
import type { ShippablePackage } from "../api/movement";
import { DeliveryChallan } from "../components/DeliveryChallan";
import { DeliverDialog, ShipDialog } from "../components/ShipmentDialogs";
import { useCancelShipment, useShipments } from "../hooks/useMovement";
import styles from "../components/Inventory.module.css";

type State = "TO_SHIP" | "SHIPPED" | "DELIVERED";

const FILTERS = [
  { value: "all", label: "All packages" },
  { value: "TO_SHIP", label: "To ship" },
  { value: "SHIPPED", label: "On the way" },
  { value: "DELIVERED", label: "Delivered" },
] as const;

const STATE: Record<State, { label: string; tone: "good" | "warn" | undefined }> = {
  TO_SHIP: { label: "To ship", tone: undefined },
  SHIPPED: { label: "On the way", tone: "warn" },
  DELIVERED: { label: "Delivered", tone: "good" },
};

const stateOf = (pkg: ShippablePackage): State => pkg.shipment?.status ?? "TO_SHIP";

export function ShipmentsScreen() {
  const { membership } = useShellContext();
  const navigate = useNavigate();
  const { data, isPending, isError, error, refetch } = useShipments();
  const cancel = useCancelShipment();
  const query = usePageSearch((state) => state.query)
    .trim()
    .toLowerCase();
  const [filter, setFilter] = useState<"all" | State>("all");
  const [shipping, setShipping] = useState<ShippablePackage | null>(null);
  const [delivering, setDelivering] = useState<ShippablePackage | null>(null);
  const [printing, setPrinting] = useState<ShippablePackage | null>(null);
  const [cancelling, setCancelling] = useState<ShippablePackage | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const shown = data?.filter(
    (pkg) =>
      (filter === "all" || stateOf(pkg) === filter) &&
      [pkg.package_no, pkg.order_no, pkg.customer_name, pkg.shipment?.challan_no, pkg.shipment?.transporter, pkg.shipment?.lr_no]
        .join(" ")
        .toLowerCase()
        .includes(query),
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Shipments & Delivery</h1>
      </div>
      <div className={listStyles.toolbar}>
        <ListFilter id="shipment-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 package" : `${String(shown.length)} packages`}
          </span>
        )}
      </div>

      {isPending && (
        <TableSkeleton label="shipments" columns={[180, 150, 200, 180, 110, 110, 90, 56]} rows={5} />
      )}
      {isError && (
        <ErrorState
          title="Could not load shipments"
          code={asProblem(error).code}
          traceId={asProblem(error).trace_id}
          onRetry={() => void refetch()}
        />
      )}

      {shown && (
        <div className={listStyles.tableWrap}>
          <table className={listStyles.table}>
            <caption className={listStyles.visuallyHidden}>Packages and their shipments.</caption>
            <thead>
              <tr>
                <th scope="col">Package</th>
                <th scope="col">Challan</th>
                <th scope="col">Customer</th>
                <th scope="col">Transport</th>
                <th scope="col">Shipped</th>
                <th scope="col">Delivered</th>
                <th scope="col">Status</th>
                <th scope="col" className={listStyles.actions}>
                  <span className={listStyles.visuallyHidden}>Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((pkg) => {
                const { shipment } = pkg;
                const state = STATE[stateOf(pkg)];
                const transport = [shipment?.vehicle_no, shipment?.lr_no && `LR ${shipment.lr_no}`]
                  .filter(Boolean)
                  .join(" · ");
                return (
                  <tr key={pkg.id}>
                    <th scope="row">
                      <div className={listStyles.stack}>
                        <span className={`${listStyles.primary} ${styles.nowrap}`}>
                          {pkg.package_no}
                        </span>
                        <span className={`${listStyles.sub} ${styles.nowrap}`}>{pkg.order_no}</span>
                      </div>
                    </th>
                    <td>
                      <div className={listStyles.stack}>
                        {shipment?.challan_no ? (
                          <button
                            type="button"
                            className={`${styles.linkButton} ${styles.nowrap}`}
                            onClick={() => setPrinting(pkg)}
                          >
                            {shipment.challan_no}
                          </button>
                        ) : (
                          <span>—</span>
                        )}
                        {pkg.cancelled_challans.length > 0 && (
                          <span className={listStyles.sub}>
                            Cancelled: {pkg.cancelled_challans.join(", ")}
                          </span>
                        )}
                      </div>
                    </td>
                    <td>{pkg.customer_name}</td>
                    <td>
                      <div className={listStyles.stack}>
                        <span>{shipment?.transporter || "—"}</span>
                        {transport && <span className={listStyles.sub}>{transport}</span>}
                        {shipment?.eway_bill_needed && (
                          <span className={styles.out}>E-way bill needed (over ₹50,000)</span>
                        )}
                      </div>
                    </td>
                    <td className={styles.nowrap}>{shipment ? longDate(shipment.shipped_on) : "—"}</td>
                    <td>
                      <div className={listStyles.stack}>
                        <span className={styles.nowrap}>
                          {shipment?.delivered_on ? longDate(shipment.delivered_on) : "—"}
                        </span>
                        {shipment?.received_by && (
                          <span className={listStyles.sub}>{shipment.received_by}</span>
                        )}
                      </div>
                    </td>
                    <td>
                      <span className={styles.badge} data-tone={state.tone}>
                        {state.label}
                      </span>
                    </td>
                    <td className={listStyles.actions}>
                      <RowMenu
                        label={`More actions for ${pkg.package_no}`}
                        items={[
                          ...(!shipment
                            ? [{ label: "Ship", onSelect: () => setShipping(pkg) }]
                            : [{ label: "Delivery challan", onSelect: () => setPrinting(pkg) }]),
                          ...(shipment?.status === "SHIPPED"
                            ? [
                                { label: "Edit transport details", onSelect: () => setShipping(pkg) },
                                { label: "Mark delivered", onSelect: () => setDelivering(pkg) },
                              ]
                            : []),
                          {
                            label: "Open package",
                            onSelect: () =>
                              void navigate(
                                `/${membership.org_slug}/inventory/logistics/packages/${pkg.id}`,
                              ),
                          },
                          ...(shipment?.status === "SHIPPED"
                            ? [
                                {
                                  label: "Cancel shipment",
                                  danger: true,
                                  onSelect: () => setCancelling(pkg),
                                },
                              ]
                            : []),
                        ]}
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {shown.length === 0 && (
            <p className={listStyles.empty}>
              {data && data.length === 0
                ? "No packages yet. Pack a sales order on Packaging, then ship it here."
                : "No packages here."}
            </p>
          )}
        </div>
      )}

      {shipping && <ShipDialog key={shipping.id} pkg={shipping} onClose={() => setShipping(null)} />}
      {delivering && (
        <DeliverDialog key={delivering.id} pkg={delivering} onClose={() => setDelivering(null)} />
      )}
      <DeliveryChallan pkg={printing} onClose={() => setPrinting(null)} />
      <ConfirmDialog
        open={cancelling !== null}
        title="Cancel this shipment?"
        message={`${cancelling?.package_no ?? ""} goes back to "To ship". Challan ${cancelling?.shipment?.challan_no ?? ""} is cancelled and its number is not used again.`}
        confirmLabel="Cancel shipment"
        cancelLabel="Keep it"
        intent="danger"
        onConfirm={() => {
          if (cancelling?.shipment)
            cancel.mutate(cancelling.shipment.id, {
              onError: (e) => setFailure(apiErrorMessage(e, "The shipment was not cancelled.")),
            });
          setCancelling(null);
        }}
        onCancel={() => setCancelling(null)}
      />
      <ConfirmDialog
        open={failure !== null}
        title="Not changed"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </div>
  );
}
