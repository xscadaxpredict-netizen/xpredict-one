/**
 * A company, opened beside Sales -> Companies, in the shared side-panel shape:
 * header with the name, where it is filed and the row's own ⋮, a tab row that
 * stays put, and the tab's content scrolling. Six tabs (the owner, 2026-11-30):
 *
 *   Details       name, email, how many enquiries and sales orders
 *   Address       billing and shipping
 *   Contacts      the contacts attached to it (each opens on Sales -> Contacts)
 *   Enquiries     its enquiries
 *   Quotations    the quotes on those enquiries
 *   Sales Orders  the sales orders of those enquiries, any status
 *
 * The last three are worked out from the Enquiries and Sales Orders lists the
 * person may already read, so they show exactly what those pages would. A tab
 * the person may not read (no `dms.enquiry.view` / `dms.order.view`) says so
 * instead of loading anything.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, listPageStyles as listStyles, recordPanelStyles as panel } from "@xpredict/ui";

import type { CustomerRecord } from "../api/customers";
import { OverflowTabs, type TabSpec } from "./OverflowTabs";
import type { Enquiry, Quotation, SalesOrder } from "../api/types";
import { useEnquiries } from "../hooks/useEnquiries";
import { useSalesOrders } from "../hooks/useSalesOrders";
import { formatDate } from "../../shared/format/date";
import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import styles from "../screens/Sales.module.css";
import {
  ENQUIRY_STATUS_LABEL,
  ORDER_STATUS_LABEL,
  QUOTE_STATUS_LABEL,
  QUOTE_TYPE_LABEL,
  formatAddress,
  isLatestVersion,
  money,
} from "./salesWords";

type Tab = "details" | "address" | "contacts" | "enquiries" | "quotations" | "orders";

const TABS: TabSpec<Tab>[] = [
  { id: "details", label: "Details" },
  { id: "address", label: "Address" },
  { id: "contacts", label: "Contacts" },
  { id: "enquiries", label: "Enquiries" },
  { id: "quotations", label: "Quotations" },
  { id: "orders", label: "Sales Orders" },
];

interface CustomerPanelProps {
  customer: CustomerRecord;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function CustomerPanel({ customer, menu, onClose }: CustomerPanelProps) {
  const [tab, setTab] = useState<Tab>("details");

  return (
    <DetailPanel
      label={customer.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{customer.name}</h2>
            {customer.territory_name && (
              <p className={panel.description}>{customer.territory_name}</p>
            )}
          </div>
          {menu}
        </>
      }
    >
      {/* Six tabs are wider than the panel: what does not fit goes into a ⋮. */}
      <OverflowTabs
        tabs={TABS}
        current={tab}
        onSelect={setTab}
        label={`${customer.name} details`}
        idPrefix="company"
      />

      <div
        role="tabpanel"
        id={`company-panel-${tab}`}
        aria-labelledby={`company-tab-${tab}`}
        className={panel.panel}
      >
        {/* THE ONLY PART THAT SCROLLS: header and tabs stay where they are. */}
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab customer={customer} />}
          {tab === "address" && <AddressTab customer={customer} />}
          {tab === "contacts" && <ContactsTab customer={customer} />}
          {tab === "enquiries" && <EnquiriesTab customer={customer} />}
          {tab === "quotations" && <QuotationsTab customer={customer} />}
          {tab === "orders" && <OrdersTab customer={customer} />}
        </div>
      </div>
    </DetailPanel>
  );
}

// ---- Tabs -------------------------------------------------------------------

function DetailsTab({ customer }: { customer: CustomerRecord }) {
  return (
    <dl className={styles.details}>
      <Fact label="Company name" wide>
        {customer.name}
      </Fact>
      <Fact label="Email" wide>
        {customer.email}
      </Fact>
      <Fact label="Enquiries">{customer.enquiry_count}</Fact>
      <Fact label="Sales orders">{customer.order_count}</Fact>
      <Fact label="Territory">{customer.territory_name}</Fact>
      <Fact label="Added">{formatDate(customer.created_at)}</Fact>
    </dl>
  );
}

function AddressTab({ customer }: { customer: CustomerRecord }) {
  return (
    <dl className={styles.details}>
      <Fact label="Billing address" wide>
        {formatAddress(customer.billing_address)}
      </Fact>
      <Fact label="Shipping address" wide>
        {formatAddress(customer.shipping_address)}
      </Fact>
    </dl>
  );
}

function ContactsTab({ customer }: { customer: CustomerRecord }) {
  const { membership } = useShellContext();
  // Oldest first: the first is who enquiries show by default.
  if (customer.contacts.length === 0) {
    return (
      <p className={styles.nothing}>
        No contacts yet. Add one on Sales → Contacts and pick this company.
      </p>
    );
  }
  return (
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
  );
}

function EnquiriesTab({ customer }: { customer: CustomerRecord }) {
  const { membership } = useShellContext();
  const enquiries = useCompanyEnquiries(customer.id);
  if (enquiries.state !== "ready") return <Waiting state={enquiries.state} what="enquiries" />;
  if (enquiries.list.length === 0) {
    return <p className={styles.nothing}>No enquiries for this company yet.</p>;
  }
  return (
    <table className={styles.miniTable}>
      <caption className={listStyles.visuallyHidden}>Enquiries for {customer.name}</caption>
      <thead>
        <tr>
          <th scope="col">Enquiry</th>
          <th scope="col">Status</th>
          <th scope="col">Date</th>
        </tr>
      </thead>
      <tbody>
        {enquiries.list.map((enquiry) => (
          <tr key={enquiry.id}>
            <td className={styles.nowrap}>
              <Link to={`/${membership.org_slug}/dms/sales/enquiries/${enquiry.id}`}>
                {enquiry.enquiry_no}
              </Link>
            </td>
            <td>{ENQUIRY_STATUS_LABEL[enquiry.status]}</td>
            <td className={styles.nowrap}>{formatDate(enquiry.created_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function QuotationsTab({ customer }: { customer: CustomerRecord }) {
  const { membership } = useShellContext();
  const enquiries = useCompanyEnquiries(customer.id);
  if (enquiries.state !== "ready") return <Waiting state={enquiries.state} what="quotations" />;
  // Each quote once: its latest version (an earlier one was revised, 2026-11-30).
  const quotes: Quotation[] = enquiries.list
    .flatMap((enquiry) => enquiry.quotes)
    .filter(isLatestVersion);
  if (quotes.length === 0) {
    return <p className={styles.nothing}>No quotations for this company yet.</p>;
  }
  return (
    <table className={styles.miniTable}>
      <caption className={listStyles.visuallyHidden}>Quotations for {customer.name}</caption>
      <thead>
        <tr>
          <th scope="col">Quotation</th>
          <th scope="col">Type</th>
          <th scope="col">Status</th>
          <th scope="col">Amount</th>
        </tr>
      </thead>
      <tbody>
        {quotes.map((quote) => (
          <tr key={quote.id}>
            <td className={styles.nowrap}>
              <Link to={`/${membership.org_slug}/dms/sales/quotations/${quote.id}`}>
                {quote.quote_no}
              </Link>
            </td>
            <td>{QUOTE_TYPE_LABEL[quote.type]}</td>
            <td>{QUOTE_STATUS_LABEL[quote.status]}</td>
            <td className={styles.nowrap}>{money(quote.amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function OrdersTab({ customer }: { customer: CustomerRecord }) {
  const { membership } = useShellContext();
  const orders = useCompanyOrders(customer.id);
  if (orders.state !== "ready") return <Waiting state={orders.state} what="sales orders" />;
  if (orders.list.length === 0) {
    return <p className={styles.nothing}>No sales orders for this company yet.</p>;
  }
  return (
    <table className={styles.miniTable}>
      <caption className={listStyles.visuallyHidden}>Sales orders for {customer.name}</caption>
      <thead>
        <tr>
          <th scope="col">Sales order</th>
          <th scope="col">Status</th>
          <th scope="col">Date</th>
          <th scope="col">Amount</th>
        </tr>
      </thead>
      <tbody>
        {orders.list.map((order) => (
          <tr key={order.id}>
            <td className={styles.nowrap}>
              <Link to={`/${membership.org_slug}/dms/sales/orders/${order.id}`}>
                {order.order_no}
              </Link>
            </td>
            <td>{ORDER_STATUS_LABEL[order.status]}</td>
            <td className={styles.nowrap}>{formatDate(order.order_date)}</td>
            <td className={styles.nowrap}>{money(order.amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---- Data -------------------------------------------------------------------

type Loaded<T> =
  | { state: "forbidden" | "loading" | "error"; list?: undefined }
  | { state: "ready"; list: T[] };

/** The company's enquiries, from the Enquiries list the person may read. */
function useCompanyEnquiries(companyId: string): Loaded<Enquiry> {
  const allowed = useAccess().can("dms.enquiry.view");
  const query = useEnquiries({ enabled: allowed });
  if (!allowed) return { state: "forbidden" };
  if (query.isError) return { state: "error" };
  if (!query.data) return { state: "loading" };
  return { state: "ready", list: query.data.filter((e) => e.customer_id === companyId) };
}

/**
 * The company's sales orders: those whose enquiry is the company's. Needs both
 * lists, since an order names its enquiry, not its company.
 */
function useCompanyOrders(companyId: string): Loaded<SalesOrder> {
  const allowed = useAccess().can("dms.order.view");
  const enquiries = useCompanyEnquiries(companyId);
  const query = useSalesOrders({ enabled: allowed });
  if (!allowed) return { state: "forbidden" };
  if (enquiries.state !== "ready") return { state: enquiries.state };
  if (query.isError) return { state: "error" };
  if (!query.data) return { state: "loading" };
  const ids = new Set(enquiries.list.map((e) => e.id));
  return { state: "ready", list: query.data.filter((o) => ids.has(o.enquiry_id)) };
}

function Waiting({ state, what }: { state: "forbidden" | "loading" | "error"; what: string }) {
  const text =
    state === "forbidden"
      ? `You cannot see ${what}.`
      : state === "error"
        ? `Could not load ${what}.`
        : `Loading ${what}…`;
  return (
    <p className={styles.nothing} role={state === "loading" ? "status" : undefined}>
      {text}
    </p>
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
