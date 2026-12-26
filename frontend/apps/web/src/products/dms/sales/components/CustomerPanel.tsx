/**
 * A customer, opened beside Sales -> Customers, in the shared side-panel shape:
 * header with the name, where it is filed and the row's own ⋮, a tab row that
 * stays put, and the tab's content scrolling. Six tabs (the owner, 2026-11-30):
 *
 *   Details       name, email, how many enquiries and sales orders
 *   Address       billing and shipping
 *   Contacts      its contact persons, the primary first (edited on the customer)
 *   Enquiries     its enquiries
 *   Quotations    the quotes on those enquiries, and its quotes with no enquiry
 *   Sales Orders  the sales orders of those enquiries, any status
 *
 * The last three are worked out from the Enquiries and Sales Orders lists the
 * person may already read, so they show exactly what those pages would. A tab
 * the person may not read (no `dms.enquiry.view` / `dms.order.view`) says so
 * instead of loading anything.
 *
 * ONLY WHAT THE OPEN APP KEEPS (the owner, 2026-12-24): enquiries and quotations
 * are DMS's; Accounts has its own Sales Orders; SMS has none of the three.
 */

import { isAccountsRoute, isSmsRoute, useServiceAccess } from "../../../../shared/appContext";
import { useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { DetailPanel, listPageStyles as listStyles, recordPanelStyles as panel } from "@xpredict/ui";

import type { CustomerRecord } from "../api/customers";
import { OverflowTabs, type TabSpec } from "../../../../shared/components/OverflowTabs";
import type { CustomerAddress, Enquiry, Quotation, SalesOrder } from "../api/types";
import { CUSTOMER_TYPE_LABEL, GST_TREATMENT_LABEL, PAYMENT_TERMS_LABEL } from "./customerWords";
import { useEnquiries, useQuotations } from "../hooks/useEnquiries";
import { useSalesOrders } from "../hooks/useSalesOrders";
import { formatDate } from "../../../../shared/format/date";
import { useShellContext } from "../../../../shell/context";
import { appName } from "../../../../shared/createdIn";
import styles from "../screens/Sales.module.css";
import {
  ENQUIRY_STATUS_LABEL,
  ORDER_STATUS_LABEL,
  QUOTE_TYPE_LABEL,
  formatAddress,
  isLatestVersion,
  money,
  quoteStatusLabel,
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

function tabsFor(pathname: string): TabSpec<Tab>[] {
  if (isSmsRoute(pathname)) return TABS.slice(0, 3);
  if (isAccountsRoute(pathname))
    return TABS.filter((tab) => tab.id !== "enquiries" && tab.id !== "quotations");
  return TABS;
}

interface CustomerPanelProps {
  customer: CustomerRecord;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function CustomerPanel({ customer, menu, onClose }: CustomerPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const { pathname } = useLocation();
  const tabs = tabsFor(pathname);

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
      {/* DMS's six tabs are wider than the panel: what does not fit goes into a ⋮. */}
      <OverflowTabs
        tabs={tabs}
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
          {tab === "details" && <DetailsTab customer={customer} tabs={tabs} />}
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

function DetailsTab({ customer, tabs }: { customer: CustomerRecord; tabs: TabSpec<Tab>[] }) {
  const keeps = (id: Tab) => tabs.some((tab) => tab.id === id);
  const access = useServiceAccess();
  return (
    <dl className={styles.details}>
      <Fact label="Display name" wide>
        {customer.name}
      </Fact>
      <Fact label="Customer type">{CUSTOMER_TYPE_LABEL[customer.customer_type]}</Fact>
      <Fact label="Owner">{customer.owner?.name}</Fact>
      <Fact label="Company name">{customer.company_name}</Fact>
      <Fact label="Email" wide>
        {customer.email}
      </Fact>
      <Fact label="Work phone">{customer.work_phone}</Fact>
      <Fact label="Mobile">{customer.mobile}</Fact>
      <Fact label="GST treatment">
        {customer.gst_treatment ? GST_TREATMENT_LABEL[customer.gst_treatment] : ""}
      </Fact>
      <Fact label="GSTIN">{customer.gstin}</Fact>
      <Fact label="Place of supply">{customer.place_of_supply}</Fact>
      <Fact label="PAN">{customer.pan}</Fact>
      <Fact label="Payment terms">
        {customer.payment_terms ? PAYMENT_TERMS_LABEL[customer.payment_terms] : ""}
      </Fact>
      <Fact label="Website">{customer.website}</Fact>
      {/* A 0 would read as "none" to somebody who just cannot see them. */}
      {keeps("enquiries") && access.can("dms.enquiry.view") && (
        <Fact label="Enquiries">{customer.enquiry_count}</Fact>
      )}
      {keeps("orders") && access.can("dms.order.view") && (
        <Fact label="Sales orders">{customer.order_count}</Fact>
      )}
      <Fact label="Territory">{customer.territory_name}</Fact>
      <Fact label="Created in">{appName(customer.source_app)}</Fact>
      <Fact label="Added">{formatDate(customer.created_at)}</Fact>
    </dl>
  );
}

function AddressTab({ customer }: { customer: CustomerRecord }) {
  return (
    <dl className={styles.details}>
      <Fact label="Billing address" wide>
        {addressLines(customer.billing_address)}
      </Fact>
      <Fact label="Shipping address" wide>
        {addressLines(customer.shipping_address)}
      </Fact>
    </dl>
  );
}

function ContactsTab({ customer }: { customer: CustomerRecord }) {
  // The primary first: who enquiries show when none is named.
  if (customer.contacts.length === 0) {
    return (
      <p className={styles.nothing}>
        No contact persons yet. Add them with Edit, on the Contact persons tab.
      </p>
    );
  }
  return (
    <ul className={styles.items}>
      {customer.contacts.map((contact) => (
        <li key={contact.id} className={styles.item}>
          <div className={styles.itemBody}>
            <p className={styles.itemTitle}>
              {contact.name}
              {contact.is_primary && " (primary)"}
            </p>
            <p className={styles.itemMeta}>
              {[contact.designation, contact.department].filter(Boolean).join(", ")}
            </p>
            <p className={styles.itemMeta}>
              {[contact.mobile, contact.work_phone, contact.email].filter(Boolean).join(" · ") ||
                "No phone or email"}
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
    return <p className={styles.nothing}>No enquiries for this customer yet.</p>;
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
  // The customer's quotes from the quote list (2026-12-09: with or without an
  // enquiry, and those the person sees as their owner); without the
  // permission to list quotes, those of the enquiries they see.
  const canSeeQuotes = useServiceAccess().can("dms.quotation.view");
  const quoteList = useQuotations({ enabled: canSeeQuotes });
  if (enquiries.state !== "ready") return <Waiting state={enquiries.state} what="quotations" />;
  if (canSeeQuotes && !quoteList.data && !quoteList.isError) return <Waiting state="loading" what="quotations" />;
  // Each quote once: its latest version (an earlier one was revised, 2026-11-30).
  const quotes: Quotation[] = (
    canSeeQuotes && quoteList.data
      ? quoteList.data.filter((quote) => quote.customer_id === customer.id)
      : enquiries.list.flatMap((enquiry) => enquiry.quotes)
  ).filter(isLatestVersion);
  if (quotes.length === 0) {
    return <p className={styles.nothing}>No quotations for this customer yet.</p>;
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
            <td>{quoteStatusLabel(quote)}</td>
            <td className={styles.nowrap}>{money(quote.amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function OrdersTab({ customer }: { customer: CustomerRecord }) {
  const { membership } = useShellContext();
  const { pathname } = useLocation();
  const app = isAccountsRoute(pathname) ? "accounts" : "dms";
  const orders = useCompanyOrders(customer.id);
  if (orders.state !== "ready") return <Waiting state={orders.state} what="sales orders" />;
  if (orders.list.length === 0) {
    return <p className={styles.nothing}>No sales orders for this customer yet.</p>;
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
              <Link to={`/${membership.org_slug}/${app}/sales/orders/${order.id}`}>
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

/** The customer's enquiries, from the Enquiries list the person may read. */
function useCompanyEnquiries(companyId: string): Loaded<Enquiry> {
  const allowed = useServiceAccess().can("dms.enquiry.view");
  const query = useEnquiries({ enabled: allowed });
  if (!allowed) return { state: "forbidden" };
  if (query.isError) return { state: "error" };
  if (!query.data) return { state: "loading" };
  return { state: "ready", list: query.data.filter((e) => e.customer_id === companyId) };
}

/** The customer's sales orders: every order names its customer (2026-12-02), enquiry or not. */
function useCompanyOrders(companyId: string): Loaded<SalesOrder> {
  const allowed = useServiceAccess().can("dms.order.view");
  const query = useSalesOrders({ enabled: allowed });
  if (!allowed) return { state: "forbidden" };
  if (query.isError) return { state: "error" };
  if (!query.data) return { state: "loading" };
  return { state: "ready", list: query.data.filter((o) => o.customer_id === companyId) };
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

/** A customer's address block on one line, attention first and phone last. */
function addressLines(address: CustomerAddress): string {
  return [address.attention, formatAddress(address), address.phone]
    .filter(Boolean)
    .join(" · ");
}
