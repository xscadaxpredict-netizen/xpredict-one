/**
 * A customer, opened beside Sales -> Customers (the owner, 2026-11-26). The
 * same shape as every side panel: header with the name, contact person and the
 * row's own ⋮, a tab row that stays put, and the tab's content scrolling.
 *
 *   Details   contact person, phone, email, and how many enquiries and orders
 *
 * Only Details for now (the owner's choice).
 */

import type { ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { CustomerRecord } from "../api/customers";
import { formatDate } from "../../shared/format/date";
import styles from "../screens/Sales.module.css";

interface CustomerPanelProps {
  customer: CustomerRecord;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function CustomerPanel({ customer, menu, onClose }: CustomerPanelProps) {
  return (
    <DetailPanel
      label={customer.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{customer.name}</h2>
            {customer.contact_person && <p className={panel.description}>{customer.contact_person}</p>}
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${customer.name} details`}>
        <button
          type="button"
          role="tab"
          id="customer-tab-details"
          aria-selected="true"
          aria-controls="customer-panel-details"
          className={panel.tab}
        >
          Details
        </button>
      </div>

      <div
        role="tabpanel"
        id="customer-panel-details"
        aria-labelledby="customer-tab-details"
        className={panel.panel}
      >
        {/* THE ONLY PART THAT SCROLLS: header and tabs stay where they are. */}
        <div className={panel.scroll}>
          <dl className={styles.details}>
            <Fact label="Contact person">{customer.contact_person}</Fact>
            <Fact label="Phone">{customer.phone}</Fact>
            <Fact label="Email" wide>
              {customer.email}
            </Fact>
            <Fact label="Address" wide>
              {customer.address}
            </Fact>
            <Fact label="Pincode">{customer.pincode}</Fact>
            <Fact label="Enquiries">{customer.enquiry_count}</Fact>
            <Fact label="Orders">{customer.order_count}</Fact>
            <Fact label="Added">{formatDate(customer.created_at)}</Fact>
          </dl>
        </div>
      </div>
    </DetailPanel>
  );
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}
