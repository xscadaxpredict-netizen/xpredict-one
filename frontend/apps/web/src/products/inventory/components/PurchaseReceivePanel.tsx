/** A goods receive, opened beside the list (2026-12-23). */

import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import sales from "../../dms/sales/screens/Sales.module.css";
import type { GoodsReceive } from "../api/movement";
import { whole } from "./stockWords";
import styles from "./Inventory.module.css";

export function ReceiveStatusBadge({ receive }: { receive: GoodsReceive }) {
  const isVoid = receive.status === "VOID";
  return (
    <span className={styles.badge} data-tone={isVoid ? "bad" : "good"}>
      {isVoid ? "Void" : "Received"}
    </span>
  );
}

export function PurchaseReceivePanel({
  receive,
  menu,
  onClose,
}: {
  receive: GoodsReceive;
  menu: ReactNode;
  onClose: () => void;
}) {
  const { membership } = useShellContext();
  const org = `/${membership.org_slug}`;
  const untracked = receive.lines.some((line) => !line.tracked);
  return (
    <DetailPanel
      label={receive.receive_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{receive.receive_no}</h2>
            <p className={panel.description}>{receive.vendor_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.panel}>
        <div className={panel.scroll}>
          <dl className={sales.details}>
            <Fact label="Status">
              <ReceiveStatusBadge receive={receive} />
            </Fact>
            <Fact label="Received on">{longDate(receive.receive_date)}</Fact>
            <Fact label="Purchase order">{receive.po_no}</Fact>
            <Fact label="Vendor challan">{receive.challan_no}</Fact>
            {receive.bill_id && (
              <Fact label="Came in with bill">
                <Link to={`${org}/accounts/payables/bills/${receive.bill_id}`}>
                  {receive.bill_no}
                </Link>
              </Fact>
            )}
            {receive.void_reason && (
              <Fact label="Why it was voided" wide>
                {receive.void_reason}
              </Fact>
            )}
            {receive.notes && (
              <Fact label="Notes" wide>
                {receive.notes}
              </Fact>
            )}
            {receive.attachments.length > 0 && (
              <Fact label="Attachments" wide>
                {receive.attachments.map((file) => (
                  <div key={file.id}>
                    <a href={file.url} target="_blank" rel="noreferrer">
                      {file.file_name || "Attachment"}
                    </a>
                  </div>
                ))}
              </Fact>
            )}
          </dl>

          <table className={`${styles.miniTable} ${styles.sectionGap}`}>
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col" className={styles.numeric}>
                  Accepted
                </th>
                <th scope="col" className={styles.numeric}>
                  Rejected
                </th>
                <th scope="col" className={styles.numeric}>
                  Rate
                </th>
              </tr>
            </thead>
            <tbody>
              {receive.lines.map((line) => (
                <tr key={line.id}>
                  <td>
                    <Link to={`${org}/inventory/catalog/items/${line.item}`}>{line.item_name}</Link>
                    {!line.tracked && <div className={styles.muted}>Stock not tracked</div>}
                    {line.reject_reason && (
                      <div className={styles.muted}>Rejected: {line.reject_reason}</div>
                    )}
                  </td>
                  <td className={`${styles.numeric} ${styles.in}`}>
                    {whole(line.accepted)} {line.unit}
                  </td>
                  <td className={`${styles.numeric} ${line.rejected ? styles.out : ""}`}>
                    {line.rejected ? whole(line.rejected) : "—"}
                  </td>
                  <td className={styles.numeric}>{rupees(line.rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {untracked && (
            <p className={`${styles.muted} ${styles.sectionGap}`}>
              Items without Track inventory are recorded here but add no stock.
            </p>
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? sales.wide : undefined}>
      <dt>{label}</dt>
      <dd>{children || "—"}</dd>
    </div>
  );
}
