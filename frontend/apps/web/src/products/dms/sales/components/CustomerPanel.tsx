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
import { firstContact, formatAddress } from "./salesWords";
import { Link } from "react-router-dom";
import { useShellContext } from "../../../../shell/context";

interface CustomerPanelProps {
  customer: CustomerRecord;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function CustomerPanel({ customer, menu, onClose }: CustomerPanelProps) {
  const { membership } = useShellContext();
  return (
    <DetailPanel
      label={customer.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{customer.name}</h2>
            {firstContact(customer) && (
              <p className={panel.description}>{firstContact(customer)?.name}</p>
            )}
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
            <Fact label="Email" wide>
              {customer.email}
            </Fact>
            <Fact label="Billing address" wide>
              {formatAddress(customer.billing_address)}
            </Fact>
            <Fact label="Shipping address" wide>
              {formatAddress(customer.shipping_address)}
            </Fact>
            <Fact label="Enquiries">{customer.enquiry_count}</Fact>
            <Fact label="Orders">{customer.order_count}</Fact>
            <Fact label="Added">{formatDate(customer.created_at)}</Fact>
          </dl>

          {/* Its contacts (2026-11-30), oldest first: the first is who enquiries show by
              default. Attached on Sales -> Contacts, each opens there. */}
          <h3 className={styles.sectionHeading}>Contacts</h3>
          {customer.contacts.length === 0 ? (
            <p className={styles.nothing}>
              No contacts yet. Add one on Sales → Contacts and pick this company.
            </p>
          ) : (
            <ul className={styles.items}>
              {customer.contacts.map((contact) => (
                <li key={contact.id} className={styles.item}>
                  <div className={styles.itemBody}>
                    <p className={styles.itemTitle}>
                      <Link to={`/${membership.org_slug}/dms/sales/contacts/${contact.id}`}>
                        {contact.name}
                      </Link>
                    </p>
                    <p className={styles.itemMeta}>
                      {[contact.phone, contact.email].filter(Boolean).join(" · ") || "No phone or email"}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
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
