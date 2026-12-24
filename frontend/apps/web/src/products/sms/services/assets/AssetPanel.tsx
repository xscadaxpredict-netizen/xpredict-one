/**
 * An asset, opened beside Services -> Assets (the owner, 2026-12-01). The
 * shared side panel: header with the name, serial number and the row's own ⋮,
 * a fixed tab row, the tab scrolling.
 *
 *   Details   the machine (item, serial number, status, installed, warranty),
 *             whose it is (customer, contact), where it stands (address), notes
 *
 * Visits, AMC plans and service history join as their own tabs when they are
 * built.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  DetailPanel,
  listPageStyles as listStyles,
  recordPanelStyles as panel,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useServiceAccess } from "../../../../shared/appContext";
import { formatDate } from "../../../../shared/format/date";
import { formatAddress } from "../../../dms/sales/components/salesWords";
import { useAssetRequests } from "../requests/hooks/useRequests";
import { REQUEST_STATUS_LABEL } from "../requests/requestWords";
import { requestsPath } from "../requests/requestFormPath";
import type { Asset } from "./api/assets";
import { ASSET_STATUS_LABEL, warrantyWord } from "./assetWords";
import { amcPlansPath, coversWord } from "../amc-plans/amcPlanWords";
import { ScheduleSummaryList } from "../maintenance/ScheduleSummaryList";
import styles from "./Assets.module.css";

type Tab = "details" | "requests";

interface AssetPanelProps {
  asset: Asset;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function AssetPanel({ asset, menu, onClose }: AssetPanelProps) {
  const warranty = warrantyWord(asset);
  const [tab, setTab] = useState<Tab>("details");
  // THE MACHINE'S REQUESTS (the owner, 2026-12-01): read through the Requests
  // list, so somebody without `dms.request.view` is told, not shown an error.
  const canSeeRequests = useServiceAccess().canSee("request");
  const requests = useAssetRequests(asset.id, canSeeRequests);
  const tabs: { id: Tab; label: string }[] = [
    { id: "details", label: "Details" },
    {
      id: "requests",
      label: requests.data
        ? `Requests (${String(requests.data.length)})`
        : "Requests",
    },
  ];
  return (
    <DetailPanel
      label={asset.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{asset.name}</h2>
            <p className={panel.description}>
              {[asset.item.name, asset.serial_number]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {menu}
        </>
      }
    >
      <div
        className={panel.tabs}
        role="tablist"
        aria-label={`${asset.name} details`}
      >
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`asset-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`asset-panel-${t.id}`}
            className={panel.tab}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`asset-panel-${tab}`}
        aria-labelledby={`asset-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "requests" ? (
            <RequestsTab
              asset={asset}
              allowed={canSeeRequests}
              requests={requests}
            />
          ) : (
            <>
              <dl className={styles.details}>
                <Fact label="Item">
                  {asset.item.item_code
                    ? `${asset.item.name} (${asset.item.item_code})`
                    : asset.item.name}
                </Fact>
                <Fact label="Serial number">{asset.serial_number}</Fact>
                <Fact label="Owner">{asset.owner?.name}</Fact>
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
                      <span
                        className={styles.warranty}
                        data-in={String(asset.in_warranty)}
                      >
                        ({warranty})
                      </span>
                    </>
                  ) : null}
                </Fact>
              </dl>

              <AmcSection asset={asset} />

              <section
                aria-labelledby="asset-owner-heading"
                className={styles.panelSection}
              >
                <h3 id="asset-owner-heading" className={styles.panelHeading}>
                  Customer
                </h3>
                <dl className={styles.details}>
                  <Fact label="Company">{asset.customer?.name}</Fact>
                  <Fact label="Contact">{asset.contact?.name}</Fact>
                  <Fact label="Address" wide>
                    {formatAddress(asset.address)}
                  </Fact>
                </dl>
              </section>

              <section
                aria-labelledby="asset-notes-heading"
                className={styles.panelSection}
              >
                <h3 id="asset-notes-heading" className={styles.panelHeading}>
                  Notes
                </h3>
                <dl className={styles.details}>
                  <Fact label="Notes" wide>
                    {asset.notes}
                  </Fact>
                </dl>
              </section>
            </>
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

/** Every request that names this machine, newest first: its service history so far. */
function RequestsTab({
  asset,
  allowed,
  requests,
}: {
  asset: Asset;
  allowed: boolean;
  requests: ReturnType<typeof useAssetRequests>;
}) {
  const { membership } = useShellContext();
  if (!allowed) {
    return (
      <p className={styles.nothing}>
        You do not have access to service requests.
      </p>
    );
  }
  if (requests.isError) {
    return <p className={styles.nothing}>The requests could not be loaded.</p>;
  }
  if (!requests.data)
    return <p className={styles.nothing}>Loading requests…</p>;
  if (requests.data.length === 0) {
    return <p className={styles.nothing}>No requests for this asset yet.</p>;
  }
  const base = requestsPath(membership.org_slug);
  return (
    <table className={styles.miniTable}>
      <caption className={listStyles.visuallyHidden}>
        Requests for {asset.name}
      </caption>
      <thead>
        <tr>
          <th scope="col">Request</th>
          <th scope="col">Status</th>
          <th scope="col">Raised</th>
        </tr>
      </thead>
      <tbody>
        {requests.data.map((req) => (
          <tr key={req.id}>
            <td>
              <Link to={`${base}/${req.id}`} className={styles.nowrap}>
                {req.request_no}
              </Link>
              <span className={styles.miniSub}>{req.summary}</span>
            </td>
            <td>{REQUEST_STATUS_LABEL[req.status]}</td>
            <td className={styles.nowrap}>{formatDate(req.created_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}


/**
 * THE OWNER'S QUESTIONS (2026-12-04): is it under AMC, of which type, for what
 * period -- and the plan when the person may open it. How often it is serviced
 * and its next visit come back with Scheduled Maintenance (the split,
 * 2026-12-07).
 */
function AmcSection({ asset }: { asset: Asset }) {
  const { membership } = useShellContext();
  const amc = asset.amc;
  return (
    <section aria-labelledby="asset-amc-heading" className={styles.panelSection}>
      <h3 id="asset-amc-heading" className={styles.panelHeading}>
        AMC
      </h3>
      {amc ? (
        <dl className={styles.details}>
          <Fact label="Under AMC">
            {amc.state === "ACTIVE" ? "Yes" : `From ${formatDate(amc.start_date)}`}
          </Fact>
          <Fact label="AMC type">
            {`${amc.plan_type.name} (${coversWord(amc.plan_type.covers_parts).toLowerCase()})`}
          </Fact>
          <Fact label="Period">
            {`${formatDate(amc.start_date)} – ${formatDate(amc.end_date)}`}
          </Fact>
          {amc.plan && (
            <Fact label="AMC plan">
              <Link to={`${amcPlansPath(membership.org_slug)}/${amc.plan.id}`}>
                {amc.plan.amc_no}
              </Link>
            </Fact>
          )}
        </dl>
      ) : (
        <p className={styles.nothing}>Not under AMC.</p>
      )}
      {/* How often it is serviced, and the next visit (Scheduled Maintenance, 2026-12-07). */}
      {amc && (
        <ScheduleSummaryList
          assetId={asset.id}
          empty="No scheduled maintenance for this asset yet."
        />
      )}
    </section>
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
