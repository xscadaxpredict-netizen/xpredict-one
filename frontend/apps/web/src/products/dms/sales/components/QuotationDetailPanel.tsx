/**
 * A quotation, opened beside the Quotations list (the owner, 2026-11-26: Sales
 * in the Admin panel / DMS settings list format). The same shape as every side
 * panel: header with the title, quote number and the row's own ⋮, a tab row
 * that stays put, and the tab's content scrolling.
 *
 *   Details           what the quote is, for whom, for what, when, how much
 *   Items             its lines
 *   Agent commission  only when an agent brought the deal: rate, paid, due,
 *                     the payouts so far, and Record payout
 *   Revisions         only once the quote has been revised (2026-11-30): every
 *                     version, original first -- number, status, date,
 *                     amount and why it was revised -- each opening here
 *
 * Tabs that do not fit go into a ⋮ (`OverflowTabs`).
 *
 * The printable quote itself is the ⋮'s View (the preview dialog, with
 * download and print), as before.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  DetailPanel,
  listPageStyles as listStyles,
  recordPanelStyles as panel,
} from "@xpredict/ui";

import type { Quotation, QuoteEnquiry } from "../api/types";
import { formatDate } from "../../shared/format/date";
import {
  QUOTE_TYPE_LABEL,
  VALIDITY_OPTIONS,
  money,
  quoteStatusKey,
  quoteStatusLabel,
} from "./salesWords";
import { OverflowTabs, type TabSpec } from "./OverflowTabs";
import styles from "../screens/Sales.module.css";

type Tab = "details" | "items" | "agent" | "revisions";

interface QuotationDetailPanelProps {
  quote: Quotation;
  /** The enquiry it was made from; null for a quote with no enquiry (2026-12-02). */
  enquiry: QuoteEnquiry | null;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  /** Every version of this quote, original first (`versionsOf`). */
  versions: Quotation[];
  /** Where a version opens: `<basePath>/<quote id>`. */
  basePath: string;
  onClose: () => void;
  onRecordPayout: () => void;
}

export function QuotationDetailPanel({
  quote,
  enquiry,
  menu,
  versions,
  basePath,
  onClose,
  onRecordPayout,
}: QuotationDetailPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const hasAgent = Boolean(quote.agent_name);
  const revised = versions.length > 1;
  const tabs: TabSpec<Tab>[] = [
    { id: "details", label: "Details" },
    { id: "items", label: `Items (${String(quote.items?.length ?? 0)})` },
    ...(hasAgent ? [{ id: "agent" as const, label: "Agent commission" }] : []),
    ...(revised ? [{ id: "revisions" as const, label: `Revisions (${String(versions.length)})` }] : []),
  ];

  return (
    <DetailPanel
      label={quote.title}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{quote.title}</h2>
            <p className={panel.description}>{quote.quote_no}</p>
          </div>
          {menu}
        </>
      }
    >
      <OverflowTabs
        tabs={tabs}
        current={tab}
        onSelect={setTab}
        label={`${quote.title} details`}
        idPrefix="quote"
      />

      <div
        role="tabpanel"
        id={`quote-panel-${tab}`}
        aria-labelledby={`quote-tab-${tab}`}
        className={panel.panel}
      >
        {/* THE ONLY PART THAT SCROLLS: header and tabs stay where they are. */}
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab quote={quote} enquiry={enquiry} />}
          {tab === "items" && <ItemsTab quote={quote} />}
          {tab === "agent" && hasAgent && <AgentTab quote={quote} onRecordPayout={onRecordPayout} />}
          {tab === "revisions" && revised && (
            <RevisionsTab quote={quote} versions={versions} basePath={basePath} />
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

// ---- Details ---------------------------------------------------------------

function DetailsTab({ quote, enquiry }: { quote: Quotation; enquiry: QuoteEnquiry | null }) {
  // What the quote is for: its enquiry -- or, made with no enquiry (2026-12-02),
  // whatever reference was typed on it.
  const customerName = quote.customer_name || enquiry?.customer_name || "";
  const reference = quote.reference_no ?? enquiry?.enquiry_no ?? "";
  const forWhat = enquiry
    ? `${reference} · ${customerName}`
    : [reference || "No enquiry", customerName].filter(Boolean).join(" · ");

  return (
    <dl className={styles.details}>
      <Fact label="Quote number">{quote.quote_no}</Fact>
      <Fact label="Status">
        <span className={styles.status} data-status={quoteStatusKey(quote)}>
          {quoteStatusLabel(quote)}
        </span>
      </Fact>
      <Fact label="Type">{QUOTE_TYPE_LABEL[quote.type]}</Fact>
      <Fact label="Owner">{quote.owner?.name}</Fact>
      {quote.status === "REVISED" && (
        <Fact label="Version" wide>
          An earlier version, replaced by a revision. Kept as the customer received it.
        </Fact>
      )}
      {(quote.revision_no ?? 0) > 0 && (
        <Fact label="Why it was revised" wide>
          {quote.revision_reason}
        </Fact>
      )}
      {quote.sales_order && <Fact label="Sales order">{quote.sales_order.order_no}</Fact>}
      <Fact label="Date">{formatDate(quote.date)}</Fact>
      {/* VALIDITY (2026-11-30): counted from the day it was sent. */}
      <Fact label="Validity">
        {VALIDITY_OPTIONS.find((o) => o.value === quote.validity_days)?.label ?? "Net 30"}
      </Fact>
      <Fact label="Valid until">
        {quote.valid_until
          ? [formatDate(quote.valid_until), daysLeftNote(quote)].filter(Boolean).join(" ")
          : `${String(quote.validity_days ?? 30)} days from the day it is sent`}
      </Fact>
      <Fact label="Amount">
        <span className={styles.amount}>{money(quote.amount)}</span>
      </Fact>
      {quote.type === "AMC" && <Fact label="AMC type">{quote.amc_type}</Fact>}
      {quote.type === "AMC" && <Fact label="Service interval">{quote.service_interval}</Fact>}
      <Fact label="Reference" wide>
        {forWhat}
      </Fact>
      <Fact label="Company / Contact">{customerName}</Fact>
      <Fact label="Contact">
        {enquiry
          ? [enquiry.contact?.name, enquiry.contact?.phone].filter(Boolean).join(" · ")
          : [quote.to_details.contact_person, quote.to_details.phone].filter(Boolean).join(" · ")}
      </Fact>
      {quote.terms && (
        <Fact label="Terms" wide>
          {quote.terms}
        </Fact>
      )}
    </dl>
  );
}

/** Beside the last valid day: "(12 days left)", "(last day)", "(Expired)"; nothing unless sent. */
function daysLeftNote(quote: Quotation): string {
  const left = quote.days_left;
  if (left === null || left === undefined) return "";
  if (left < 0) return "(Expired)";
  if (left === 0) return "(last day)";
  return left === 1 ? "(1 day left)" : `(${String(left)} days left)`;
}

// ---- Items -----------------------------------------------------------------

function ItemsTab({ quote }: { quote: Quotation }) {
  const items = quote.items ?? [];
  if (items.length === 0) return <p className={styles.nothing}>No items on this quote.</p>;

  return (
    <table className={styles.miniTable}>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col" className={styles.numeric}>
            Qty
          </th>
          <th scope="col" className={styles.numeric}>
            Price
          </th>
          <th scope="col" className={styles.numeric}>
            GST
          </th>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <tr key={item.id}>
            <td>
              {item.item_name || item.description}
              {item.item_name && item.description && (
                <div className={styles.itemMeta}>{item.description}</div>
              )}
              {item.hsn && <div className={styles.itemMeta}>HSN {item.hsn}</div>}
            </td>
            <td className={styles.numeric}>{item.quantity}</td>
            <td className={styles.numeric}>{money(item.base_price)}</td>
            <td className={styles.numeric}>{item.gst_rate}%</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---- Agent commission ------------------------------------------------------

function AgentTab({ quote, onRecordPayout }: { quote: Quotation; onRecordPayout: () => void }) {
  const total = Number(quote.commission_amount ?? 0);
  const paid = Number(quote.paid_amount ?? 0);
  const balance = quote.balance_amount !== undefined ? Number(quote.balance_amount) : Math.max(0, total - paid);
  const settled = quote.commission_status === "PAID";
  const payouts = quote.payouts ?? [];

  return (
    <>
      <div className={styles.tabToolbar}>
        <button type="button" className={listStyles.primaryButton} onClick={onRecordPayout}>
          {settled ? "View proofs & history" : "Record payout"}
        </button>
      </div>

      <dl className={styles.details}>
        <Fact label="Agent">{quote.agent_name}</Fact>
        <Fact label="Rate">
          {quote.commission_type === "PERCENTAGE"
            ? `${String(quote.commission_rate ?? 0)}%`
            : `Fixed ${money(quote.commission_rate)}`}
        </Fact>
        <Fact label="Total commission">{money(total)}</Fact>
        <Fact label="Paid so far">{money(paid)}</Fact>
        <Fact label="Balance due">{money(balance)}</Fact>
        <Fact label="Status">{settled ? "Paid" : paid > 0 ? "Partly paid" : "Payable"}</Fact>
      </dl>

      <h3 className={styles.sectionHeading}>
        Payouts
      </h3>
      {payouts.length === 0 ? (
        <p className={styles.nothing}>No payouts yet.</p>
      ) : (
        <table className={styles.miniTable}>
          <thead>
            <tr>
              <th scope="col">Paid on</th>
              <th scope="col">Reference</th>
              <th scope="col" className={styles.numeric}>
                Amount
              </th>
            </tr>
          </thead>
          <tbody>
            {payouts.map((payout) => (
              <tr key={payout.id}>
                <td>{payout.paid_at ? formatDate(payout.paid_at) : "—"}</td>
                <td>{payout.payment_ref || "—"}</td>
                <td className={styles.numeric}>{money(payout.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

// ---- Revisions -------------------------------------------------------------

function RevisionsTab({
  quote,
  versions,
  basePath,
}: {
  quote: Quotation;
  versions: Quotation[];
  basePath: string;
}) {
  return (
    <table className={styles.miniTable}>
      <caption className={styles.nothing}>
        Every version of this quote, the original first. Only the last is live.
      </caption>
      <thead>
        <tr>
          <th scope="col">Version</th>
          <th scope="col">Status</th>
          <th scope="col">Date</th>
          <th scope="col" className={styles.numeric}>
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {versions.map((version) => (
          <tr key={version.id}>
            <td>
              {version.id === quote.id ? (
                <strong aria-current="true">{version.quote_no}</strong>
              ) : (
                <Link to={`${basePath}/${version.id}`}>{version.quote_no}</Link>
              )}
              {version.revision_reason && (
                <div className={styles.itemMeta}>{version.revision_reason}</div>
              )}
            </td>
            <td>
              <span className={styles.status} data-status={quoteStatusKey(version)}>
                {quoteStatusLabel(version)}
              </span>
            </td>
            <td className={styles.nowrap}>{formatDate(version.date)}</td>
            <td className={styles.numeric}>{money(version.amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
