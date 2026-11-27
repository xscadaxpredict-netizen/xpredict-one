/**
 * A confirmed order, opened beside the Confirmed Orders list (the owner,
 * 2026-11-26). An order is a confirmed QUOTE: a standard order or an AMC
 * contract -- each with its own OC number.
 *
 *   Details      the OC, type, customer; the Reference is the confirmed
 *                quote's number, which opens the quote (2026-11-26)
 *   AMC          a machine order's AMC quotes and which is active, with
 *                Create AMC quote (machine orders only)
 *
 * No follow-ups: an order is not followed up (the owner, 2026-11-26).
 *
 * Every action is the screen's (props in): this panel draws.
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { Enquiry, Quotation } from "../api/types";
import { formatDate } from "../../shared/format/date";
import {
  QUOTE_STATUS_LABEL,
  QUOTE_TYPE_LABEL,
  money,
  quoteShownStatus,
  shownOcNumber,
} from "./salesWords";
import styles from "../screens/Sales.module.css";

type Tab = "details" | "amc";

export interface ConfirmedOrder {
  quote: Quotation;
  enquiry: Enquiry;
  /** The order's OC number: the enquiry's for a machine order, the AMC's own for a contract. */
  oc: string;
}

interface ConfirmedOrderPanelProps {
  order: ConfirmedOrder;
  menu: ReactNode;
  onClose: () => void;
  onCreateAmcQuote: () => void;
  onViewQuote: (quote: Quotation) => void;
  /** Why Create AMC quote is not offered, or null when it is. */
  amcBlocked: string | null;
}

export function ConfirmedOrderPanel(props: ConfirmedOrderPanelProps) {
  const { order, menu, onClose } = props;
  const [tab, setTab] = useState<Tab>("details");
  const isMachine = order.quote.type === "STANDARD";

  return (
    <DetailPanel
      label={order.oc}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{order.oc}</h2>
            <p className={panel.description}>
              {order.enquiry.customer_name} · {QUOTE_TYPE_LABEL[order.quote.type]}
            </p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${order.oc} details`}>
        <TabButton id="details" label="Details" current={tab} onSelect={setTab} />
        {isMachine && <TabButton id="amc" label="AMC" current={tab} onSelect={setTab} />}
      </div>

      <div
        role="tabpanel"
        id={`order-panel-${tab}`}
        aria-labelledby={`order-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab order={order} onViewQuote={props.onViewQuote} />}
          {tab === "amc" && <AmcTab {...props} />}
        </div>
      </div>
    </DetailPanel>
  );
}

function TabButton({
  id,
  label,
  current,
  onSelect,
}: {
  id: Tab;
  label: string;
  current: Tab;
  onSelect: (tab: Tab) => void;
}) {
  return (
    <button
      type="button"
      role="tab"
      id={`order-tab-${id}`}
      aria-selected={current === id}
      aria-controls={`order-panel-${id}`}
      className={panel.tab}
      onClick={() => onSelect(id)}
    >
      {label}
    </button>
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

function DetailsTab({ order, onViewQuote }: { order: ConfirmedOrder; onViewQuote: (q: Quotation) => void }) {
  const { quote, enquiry } = order;
  return (
    <dl className={styles.details}>
      <Fact label="OC number">{order.oc}</Fact>
      <Fact label="Type">{QUOTE_TYPE_LABEL[quote.type]}</Fact>
      <Fact label="Reference">
        {/* The quote this order confirmed; it opens the quote. */}
        <button type="button" className={styles.linkish} onClick={() => onViewQuote(quote)}>
          {quote.quote_no}
        </button>
      </Fact>
      <Fact label="Amount">
        <span className={styles.amount}>{money(quote.amount)}</span>
      </Fact>
      <Fact label="Customer">{enquiry.customer_name}</Fact>
      <Fact label="Contact">{[enquiry.customer.contact_person, enquiry.customer.phone].filter(Boolean).join(" · ")}</Fact>
      <Fact label="Address" wide>
        {[enquiry.customer.address, enquiry.customer.pincode].filter(Boolean).join(" - ")}
      </Fact>
      <Fact label="Quote title" wide>
        {quote.title}
      </Fact>
      {quote.type === "AMC" && <Fact label="AMC type">{quote.amc_type}</Fact>}
      {quote.type === "AMC" && <Fact label="Service interval">{quote.service_interval}</Fact>}
      {quote.agent_name && <Fact label="Agent">{quote.agent_name}</Fact>}
    </dl>
  );
}

function AmcTab({ order, onCreateAmcQuote, onViewQuote, amcBlocked }: ConfirmedOrderPanelProps) {
  const amcs = order.enquiry.quotes.filter((quote) => quote.type === "AMC");
  return (
    <>
      <div className={styles.tabToolbar}>
        <button
          type="button"
          className={styles.secondaryButton}
          aria-disabled={amcBlocked ? "true" : undefined}
          title={amcBlocked ?? undefined}
          onClick={() => !amcBlocked && onCreateAmcQuote()}
        >
          Create AMC quote
        </button>
      </div>
      {amcs.length === 0 ? (
        <p className={styles.nothing}>No AMC for this order yet.</p>
      ) : (
        <ul className={styles.items}>
          {amcs.map((quote) => {
            const status = quoteShownStatus(quote, order.enquiry);
            return (
              <li key={quote.id} className={styles.item}>
                <div className={styles.itemBody}>
                  <p className={styles.itemTitle}>
                    {quote.title}
                    <span className={styles.status} data-status={status}>
                      {quote.status === "CONFIRMED" ? "Active" : QUOTE_STATUS_LABEL[status]}
                    </span>
                  </p>
                  <p className={styles.itemMeta}>
                    {[shownOcNumber(quote), quote.quote_no, formatDate(quote.date)].filter(Boolean).join(" · ")}
                  </p>
                  <p className={`${styles.itemText} ${styles.amount}`}>{money(quote.amount)}</p>
                </div>
                <button type="button" className={styles.secondaryButton} onClick={() => onViewQuote(quote)}>
                  View
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
