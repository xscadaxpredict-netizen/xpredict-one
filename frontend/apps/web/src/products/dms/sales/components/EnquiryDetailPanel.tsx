/**
 * An enquiry, opened beside the Enquiries list (the owner, 2026-11-26: Sales in
 * the Admin panel / DMS settings list format). The same shape as every side
 * panel (`recordPanelStyles`): header with the customer, the enquiry number and
 * the row's own ⋮, a tab row that stays put, and the tab's content scrolling.
 *
 *   Details      the enquiry itself: contact, address, remarks, agent
 *   Follow-ups   newest first; add, edit, delete
 *   Quotations   view, edit, confirm order, delete; create a quote
 *
 * What the old expanding row showed, moved here. Every action is the screen's
 * (props in): this panel draws, the screen decides and asks the server.
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, RowMenu, recordPanelStyles as panel } from "@xpredict/ui";
import { useAccess } from "../../../../shell/access";

import type { Enquiry, Followup, Quotation } from "../api/types";
import { formatDate, formatDateTime } from "../../shared/format/date";
import { ENQUIRY_STATUS_LABEL, canConfirmQuote, money } from "./salesWords";
import styles from "../screens/Sales.module.css";

type Tab = "details" | "followups" | "quotations";

interface EnquiryDetailPanelProps {
  enquiry: Enquiry;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
  onAddFollowup: () => void;
  onEditFollowup: (followup: Followup) => void;
  onDeleteFollowup: (followupId: string) => void;
  onCreateQuote: () => void;
  onViewQuote: (quoteId: string) => void;
  onEditQuote: (quoteId: string) => void;
  onConfirmOrder: (quoteId: string) => void;
  onDeleteQuote: (quoteId: string) => void;
}

export function EnquiryDetailPanel(props: EnquiryDetailPanelProps) {
  const { enquiry, menu, onClose } = props;
  const [tab, setTab] = useState<Tab>("details");

  return (
    <DetailPanel
      label={enquiry.customer_name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{enquiry.customer_name}</h2>
            <p className={panel.description}>{enquiry.enquiry_no}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${enquiry.customer_name} details`}>
        <TabButton id="details" label="Details" current={tab} onSelect={setTab} />
        <TabButton
          id="followups"
          label={`Follow-ups (${String(enquiry.followups.length)})`}
          current={tab}
          onSelect={setTab}
        />
        <TabButton
          id="quotations"
          label={`Quotations (${String(enquiry.quotes.length)})`}
          current={tab}
          onSelect={setTab}
        />
      </div>

      <div
        role="tabpanel"
        id={`enquiry-panel-${tab}`}
        aria-labelledby={`enquiry-tab-${tab}`}
        className={panel.panel}
      >
        {/* THE ONLY PART THAT SCROLLS: header and tabs stay where they are. */}
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab enquiry={enquiry} />}
          {tab === "followups" && <FollowupsTab {...props} />}
          {tab === "quotations" && <QuotationsTab {...props} />}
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
      id={`enquiry-tab-${id}`}
      aria-selected={current === id}
      aria-controls={`enquiry-panel-${id}`}
      className={panel.tab}
      onClick={() => onSelect(id)}
    >
      {label}
    </button>
  );
}

// ---- Details ---------------------------------------------------------------

function DetailsTab({ enquiry }: { enquiry: Enquiry }) {
  const address = [enquiry.customer.address, enquiry.customer.pincode].filter(Boolean).join(" - ");
  const leadFee = Number(enquiry.lead_fee ?? 0);

  return (
    <dl className={styles.details}>
      <Fact label="Enquiry number">{enquiry.enquiry_no}</Fact>
      <Fact label="Status">
        <span className={styles.status} data-status={enquiry.status}>
          {ENQUIRY_STATUS_LABEL[enquiry.status]}
        </span>
      </Fact>
      <Fact label="Contact person">{enquiry.customer.contact_person}</Fact>
      <Fact label="Phone">{enquiry.customer.phone}</Fact>
      <Fact label="Address" wide>
        {address}
      </Fact>
      {enquiry.oc_number && <Fact label="Order confirmation">{enquiry.oc_number}</Fact>}
      {enquiry.source && <Fact label="Source">{enquiry.source}</Fact>}
      {enquiry.agent_name && (
        <Fact label="Agent / referrer" wide>
          {enquiry.agent_name}
          {leadFee > 0 &&
            ` -- lead sourcing fee ${money(leadFee)}${enquiry.lead_fee_status ? ` (${enquiry.lead_fee_status.toLowerCase()})` : ""}`}
        </Fact>
      )}
      <Fact label="Remarks" wide>
        {enquiry.remarks}
      </Fact>
      <Fact label="Created">{formatDateTime(enquiry.created_at)}</Fact>
      <Fact label="Last changed">{formatDateTime(enquiry.updated_at)}</Fact>
    </dl>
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

// ---- Follow-ups ------------------------------------------------------------

function FollowupsTab({ enquiry, onAddFollowup, onEditFollowup, onDeleteFollowup }: EnquiryDetailPanelProps) {
  // Each follow-up action has its own permission (`permissions/0029`).
  const access = useAccess();
  const canAdd = access.can("dms.enquiry.add_followup");
  return (
    <>
      <div className={styles.tabToolbar}>
        <button
          type="button"
          className={styles.secondaryButton}
          aria-disabled={canAdd ? undefined : "true"}
          title={canAdd ? undefined : "You cannot add follow-ups."}
          onClick={() => canAdd && onAddFollowup()}
        >
          Add follow-up
        </button>
      </div>

      {enquiry.followups.length === 0 ? (
        <p className={styles.nothing}>No follow-ups yet.</p>
      ) : (
        <ul className={styles.items}>
          {/* Newest first, as the server sends them. */}
          {enquiry.followups.map((followup, index) => (
            <li key={followup.id} className={styles.item}>
              <div className={styles.itemBody}>
                <p className={styles.itemTitle}>
                  {followup.next_followup_date
                    ? `Next follow-up ${formatDate(followup.next_followup_date)}`
                    : "No next date set"}
                  {index === 0 && <span className={styles.pill}>Latest</span>}
                </p>
                <p className={styles.itemMeta}>Added {formatDateTime(followup.entered_date)}</p>
                {followup.remarks && <p className={styles.itemText}>{followup.remarks}</p>}
              </div>
              <RowMenu
                label="More actions for this follow-up"
                items={[
                  {
                    label: "Edit",
                    disabled: !access.can("dms.enquiry.edit_followup"),
                    onSelect: () => onEditFollowup(followup),
                  },
                  {
                    label: "Delete",
                    danger: true,
                    disabled: !access.can("dms.enquiry.delete_followup"),
                    onSelect: () => onDeleteFollowup(followup.id),
                  },
                ]}
              />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

// ---- Quotations ------------------------------------------------------------

function QuotationsTab({
  enquiry,
  onCreateQuote,
  onViewQuote,
  onEditQuote,
  onConfirmOrder,
  onDeleteQuote,
}: EnquiryDetailPanelProps) {
  const won = enquiry.status === "CONFIRMED";
  const canCreate = useAccess().can("dms.quotation.create");

  return (
    <>
      <div className={styles.tabToolbar}>
        {/* A won enquiry takes no new sales quote: a new sale is a new enquiry. */}
        <button
          type="button"
          className={styles.secondaryButton}
          aria-disabled={won || !canCreate ? "true" : undefined}
          title={
            won
              ? "This enquiry is already won: a new sale is a new enquiry"
              : canCreate
                ? undefined
                : "You cannot create quotes."
          }
          onClick={() => !won && canCreate && onCreateQuote()}
        >
          Create quote
        </button>
      </div>

      {enquiry.quotes.length === 0 ? (
        <p className={styles.nothing}>No quotations yet.</p>
      ) : (
        <ul className={styles.items}>
          {enquiry.quotes.map((quote) => (
            <QuoteItem
              key={quote.id}
              quote={quote}
              isTheOrder={won && enquiry.confirmed_quote_id === quote.id}
              canConfirm={canConfirmQuote(quote, enquiry)}
              onView={() => onViewQuote(quote.id)}
              onEdit={() => onEditQuote(quote.id)}
              onConfirm={() => onConfirmOrder(quote.id)}
              onDelete={() => onDeleteQuote(quote.id)}
            />
          ))}
        </ul>
      )}
    </>
  );
}

function QuoteItem({
  quote,
  isTheOrder,
  canConfirm,
  onView,
  onEdit,
  onConfirm,
  onDelete,
}: {
  quote: Quotation;
  isTheOrder: boolean;
  canConfirm: boolean;
  onView: () => void;
  onEdit: () => void;
  onConfirm: () => void;
  onDelete: () => void;
}) {
  const access = useAccess();
  return (
    <li className={styles.item}>
      <div className={styles.itemBody}>
        <p className={styles.itemTitle}>
          {quote.title}
          {quote.status === "DRAFT" && (
            <span className={styles.pill} data-look="draft">
              Draft
            </span>
          )}
          {isTheOrder && (
            <span className={styles.pill} data-look="won">
              Order confirmed
            </span>
          )}
        </p>
        <p className={styles.itemMeta}>
          {quote.quote_no} · {formatDate(quote.date)}
        </p>
        <p className={`${styles.itemText} ${styles.amount}`}>{money(quote.amount)}</p>
      </div>
      <RowMenu
        label={`More actions for ${quote.title}`}
        items={[
          { label: "View", onSelect: onView },
          { label: "Edit", disabled: !access.can("dms.quotation.update"), onSelect: onEdit },
          ...(canConfirm
            ? [{ label: "Confirm", disabled: !access.can("dms.order.confirm"), onSelect: onConfirm }]
            : []),
          {
            label: "Delete",
            danger: true,
            disabled: !access.can("dms.quotation.delete"),
            onSelect: onDelete,
          },
        ]}
      />
    </li>
  );
}
