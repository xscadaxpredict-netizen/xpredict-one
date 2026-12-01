/**
 * An asset, opened beside Services -> Assets (the owner, 2026-12-01). The
 * shared side panel: header with the name, serial number and the row's own ⋮,
 * a fixed tab row, the tab scrolling.
 *
 *   Details   the machine (item, serial number, status, installed, warranty),
 *             whose it is (company, contact), where it stands (address), notes
 *
 * Visits, AMC plans and service history join as their own tabs when they are
 * built.
 */

import type { ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { formatDate } from "../../shared/format/date";
import { formatAddress } from "../../sales/components/salesWords";
import type { Asset } from "./api/assets";
import { ASSET_STATUS_LABEL, warrantyWord } from "./assetWords";
import styles from "./Assets.module.css";

interface AssetPanelProps {
  asset: Asset;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function AssetPanel({ asset, menu, onClose }: AssetPanelProps) {
  const warranty = warrantyWord(asset);
  return (
    <DetailPanel
      label={asset.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{asset.name}</h2>
            <p className={panel.description}>
              {[asset.item.name, asset.serial_number].filter(Boolean).join(" · ")}
            </p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${asset.name} details`}>
        <button
          type="button"
          role="tab"
          id="asset-tab-details"
          aria-selected="true"
          aria-controls="asset-panel-details"
          className={panel.tab}
        >
          Details
        </button>
      </div>

      <div
        role="tabpanel"
        id="asset-panel-details"
        aria-labelledby="asset-tab-details"
        className={panel.panel}
      >
        <div className={panel.scroll}>
          <dl className={styles.details}>
            <Fact label="Item">
              {asset.item.item_code
                ? `${asset.item.name} (${asset.item.item_code})`
                : asset.item.name}
            </Fact>
            <Fact label="Serial number">{asset.serial_number}</Fact>
            <Fact label="Status">
              <span className={styles.status} data-status={asset.status}>
                {ASSET_STATUS_LABEL[asset.status]}
              </span>
            </Fact>
            <Fact label="Installed on">
              {asset.installed_on ? formatDate(asset.installed_on) : null}
            </Fact>
            <Fact label="Warranty until">
              {asset.warranty_expires_on ? (
                <>
                  {formatDate(asset.warranty_expires_on)}{" "}
                  <span className={styles.warranty} data-in={String(asset.in_warranty)}>
                    ({warranty})
                  </span>
                </>
              ) : null}
            </Fact>
          </dl>

          <section aria-labelledby="asset-owner-heading" className={styles.panelSection}>
            <h3 id="asset-owner-heading" className={styles.panelHeading}>
              Customer
            </h3>
            <dl className={styles.details}>
              <Fact label="Company">{asset.company?.name}</Fact>
              <Fact label="Contact">{asset.contact?.name}</Fact>
              <Fact label="Address" wide>
                {formatAddress(asset.address)}
              </Fact>
            </dl>
          </section>

          <section aria-labelledby="asset-notes-heading" className={styles.panelSection}>
            <h3 id="asset-notes-heading" className={styles.panelHeading}>
              Notes
            </h3>
            <dl className={styles.details}>
              <Fact label="Notes" wide>
                {asset.notes}
              </Fact>
            </dl>
          </section>
        </div>
      </div>
    </DetailPanel>
  );
}

function Fact({
  label,
  wide,
  children,
}: {
  label: string;
  wide?: boolean;
  children: ReactNode;
}) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}
