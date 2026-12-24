import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { Vendor } from "../api/types";
import { useVendor } from "../hooks/usePurchase";
import { creditLabel, PRIORITY_LABEL } from "./CreditDaysField";
import { Stars } from "../../../../shared/components/Stars";
import { ratingsShown } from "../../../procurement/ratings/ratings";
import { VendorRatingsTab } from "../../../procurement/ratings/VendorRatingsTab";
import { PAYMENT_TERMS_LABEL, VENDOR_STATUS_LABEL, longDate, money } from "./purchaseWords";
import { appName } from "../../../../shared/createdIn";
import styles from "../../sales/screens/Sales.module.css";

type Tab = "details" | "contacts" | "orders" | "ratings";

interface VendorPanelProps {
  vendor: Vendor;
  menu: ReactNode;
  onClose: () => void;
  onOpenOrder?: (poId: string) => void;
}

export function VendorStatusBadge({ status }: { status: Vendor["status"] }) {
  return (
    <span className={styles.status} data-status={status}>
      {VENDOR_STATUS_LABEL[status]}
    </span>
  );
}

export function VendorPanel({ vendor, menu, onClose, onOpenOrder }: VendorPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const { data: detail } = useVendor(vendor.id);
  const full = detail ?? vendor;
  const orders = full.purchase_orders ?? [];

  return (
    <DetailPanel
      label={full.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{full.name}</h2>
            <p className={panel.description}>{full.company_name || full.email || "Vendor"}</p>
            {ratingsShown() && (
              <Stars value={full.rating ?? vendor.rating} count={full.rating_count ?? vendor.rating_count} />
            )}
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${full.name} details`}>
        <TabButton id="details" label="Details" current={tab} onSelect={setTab} />
        <TabButton
          id="contacts"
          label={`Contacts (${String(full.contacts.length)})`}
          current={tab}
          onSelect={setTab}
        />
        <TabButton
          id="orders"
          label={`Purchase Orders (${String(orders.length)})`}
          current={tab}
          onSelect={setTab}
        />
        {ratingsShown() && (
          <TabButton
            id="ratings"
            label={`Ratings (${String(full.rating_count ?? vendor.rating_count ?? 0)})`}
            current={tab}
            onSelect={setTab}
          />
        )}
      </div>

      <div
        role="tabpanel"
        id={`vendor-panel-${tab}`}
        aria-labelledby={`vendor-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab vendor={full} />}
          {tab === "contacts" && <ContactsTab vendor={full} />}
          {tab === "orders" && <OrdersTab orders={orders} onOpenOrder={onOpenOrder} />}
          {tab === "ratings" && <VendorRatingsTab vendorId={full.id} vendorName={full.name} />}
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
      id={`vendor-tab-${id}`}
      aria-selected={current === id}
      aria-controls={`vendor-panel-${id}`}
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

function DetailsTab({ vendor }: { vendor: Vendor }) {
  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <VendorStatusBadge status={vendor.status} />
      </Fact>
      <Fact label="Company name">{vendor.company_name}</Fact>
      <Fact label="Email">{vendor.email}</Fact>
      <Fact label="Mobile">{vendor.mobile}</Fact>
      <Fact label="Work phone">{vendor.work_phone}</Fact>
      <Fact label="Website">{vendor.website}</Fact>
      <Fact label="GST treatment">{vendor.gst_treatment}</Fact>
      <Fact label="GSTIN">{vendor.gstin}</Fact>
      <Fact label="PAN">{vendor.pan}</Fact>
      <Fact label="Source of supply">{vendor.source_of_supply}</Fact>
      <Fact label="Credit period">
        {creditLabel(vendor.credit_days) ||
          (vendor.payment_terms ? (PAYMENT_TERMS_LABEL[vendor.payment_terms] ?? vendor.payment_terms) : "")}
      </Fact>
      <Fact label="Payment priority">{PRIORITY_LABEL[vendor.payment_priority] ?? ""}</Fact>
      <Fact label="Created in">{appName(vendor.source_app)}</Fact>
      <Fact label="Billing address" wide>
        <span style={{ whiteSpace: "pre-line" }}>{vendor.billing_address || "—"}</span>
      </Fact>
      <Fact label="Shipping address" wide>
        <span style={{ whiteSpace: "pre-line" }}>{vendor.shipping_address || "—"}</span>
      </Fact>
      <Fact label="Bank name">{vendor.bank_name}</Fact>
      <Fact label="Account no">{vendor.bank_account_no}</Fact>
      <Fact label="IFSC">{vendor.bank_ifsc}</Fact>
      {vendor.notes && (
        <Fact label="Notes" wide>
          {vendor.notes}
        </Fact>
      )}
    </dl>
  );
}

function ContactsTab({ vendor }: { vendor: Vendor }) {
  if (vendor.contacts.length === 0) {
    return <p className={styles.empty}>No contact persons recorded.</p>;
  }
  return (
    <div className={styles.lines}>
      {vendor.contacts.map((c, idx) => (
        <div key={c.id ?? idx} className={styles.line}>
          <div className={styles.lineHead}>
            <strong>
              {c.name || `${c.salutation} ${c.first_name} ${c.last_name}`.trim()}
              {c.is_primary ? " (Primary)" : ""}
            </strong>
            <span>{c.designation || c.department}</span>
          </div>
          <div className={styles.lineMeta}>
            {[c.email, c.mobile || c.work_phone].filter(Boolean).join(" · ") || "—"}
          </div>
        </div>
      ))}
    </div>
  );
}

function OrdersTab({
  orders,
  onOpenOrder,
}: {
  orders: NonNullable<Vendor["purchase_orders"]>;
  onOpenOrder?: (poId: string) => void;
}) {
  if (orders.length === 0) {
    return <p className={styles.empty}>No purchase orders for this vendor yet.</p>;
  }
  return (
    <div className={styles.lines}>
      {orders.map((po) => (
        <div key={po.id} className={styles.line}>
          <div className={styles.lineHead}>
            {onOpenOrder ? (
              <button
                type="button"
                className={styles.inlineLink}
                onClick={() => onOpenOrder(po.id)}
              >
                {po.po_no}
              </button>
            ) : (
              <strong>{po.po_no}</strong>
            )}
            <strong>{money(po.total_amount)}</strong>
          </div>
          <div className={styles.lineMeta}>
            {longDate(po.po_date)} · {po.status}
          </div>
        </div>
      ))}
    </div>
  );
}
