import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import type { PackageRecord } from "../api/types";
import { PACKAGE_STATUS_LABEL, longDate } from "./salesWords";
import styles from "../screens/Sales.module.css";

type Tab = "details" | "items" | "history";

interface PackagePanelProps {
  pkg: PackageRecord;
  menu: ReactNode;
  onClose: () => void;
}

export function PackageStatusBadge({ pkg }: { pkg: PackageRecord }) {
  return (
    <span className={styles.status} data-status={pkg.status}>
      {PACKAGE_STATUS_LABEL[pkg.status]}
    </span>
  );
}

export function PackagePanel({ pkg, menu, onClose }: PackagePanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const label = pkg.package_no;

  return (
    <DetailPanel
      label={label}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{label}</h2>
            <p className={panel.description}>{pkg.customer_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${label} details`}>
        {(["details", "items", "history"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`package-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`package-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details"
              ? "Details"
              : id === "items"
                ? `Items (${String(pkg.items.length)})`
                : "History"}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`package-panel-${tab}`}
        aria-labelledby={`package-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab pkg={pkg} />}
          {tab === "items" && <ItemsTab pkg={pkg} />}
          {tab === "history" && <HistoryTab pkg={pkg} />}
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

function DetailsTab({ pkg }: { pkg: PackageRecord }) {
  const { membership } = useShellContext();
  const ordersBase = `/${membership.org_slug}/dms/sales/orders`;
  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <PackageStatusBadge pkg={pkg} />
      </Fact>
      <Fact label="Package date">{longDate(pkg.package_date)}</Fact>
      <Fact label="Sales order">
        <Link to={`${ordersBase}/${pkg.sales_order_id}`}>{pkg.order_no}</Link>
      </Fact>
      <Fact label="Total qty packed">{pkg.total_quantity}</Fact>
      <Fact label="Ship to" wide>
        {pkg.shipping_address}
      </Fact>
      {pkg.notes && (
        <Fact label="Notes" wide>
          {pkg.notes}
        </Fact>
      )}
    </dl>
  );
}

function ItemsTab({ pkg }: { pkg: PackageRecord }) {
  return (
    <div style={{ display: "grid", gap: 8 }}>
      {pkg.items.map((item) => (
        <div
          key={item.id}
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            padding: "10px 12px",
            border: "1px solid var(--color-border)",
            borderRadius: 8,
          }}
        >
          <div>
            <div style={{ fontWeight: 600 }}>{item.description}</div>
            <div style={{ fontSize: 12, color: "var(--color-text-2)" }}>
              {item.hsn_code ? `HSN ${item.hsn_code} · ` : ""}
              {item.unit || "units"}
            </div>
          </div>
          <span className={styles.amount}>{item.quantity}</span>
        </div>
      ))}
    </div>
  );
}

function HistoryTab({ pkg }: { pkg: PackageRecord }) {
  return (
    <dl className={styles.details}>
      <Fact label="Packed">{longDate(pkg.packed_at ?? pkg.created_at)}</Fact>
      {pkg.voided_at && <Fact label="Voided">{longDate(pkg.voided_at)}</Fact>}
      {pkg.void_reason && (
        <Fact label="Void reason" wide>
          {pkg.void_reason}
        </Fact>
      )}
    </dl>
  );
}
