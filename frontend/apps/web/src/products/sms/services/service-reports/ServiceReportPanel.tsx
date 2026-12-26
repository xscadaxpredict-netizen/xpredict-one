/**
 * A service report, opened beside Services -> Service Reports (2026-12-08). The
 * shared side panel: header with the number, the work order's summary and the
 * row's own ⋮, tabs (those that do not fit go into a ⋮):
 *
 *   Details     the visit it records (appointment, work order, customer, assets,
 *               address, technician, when) and where the signatures stand
 *   Services & parts   what was done and used -- the report's own lines
 *   Findings    findings and remarks
 *   Photos      fetched through the checked download (`PrivateImage`)
 *   Signatures  the technician's and the customer's, and how the customer signed
 *   History     made, changed, signed, reopened: when, who, why
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { formatDate, formatDateTime } from "../../../../shared/format/date";
import { formatAddress } from "../../../dms/sales/components/salesWords";
import { OverflowTabs, type TabSpec } from "../../../../shared/components/OverflowTabs";
import { appointmentsPath } from "../appointments/appointmentWords";
import { LinkIfSeen } from "../components/LinkIfSeen";
import { workOrdersPath } from "../work-orders/workOrderWords";
import type { ServiceReport } from "./api/serviceReports";
import { PrivateImage } from "./PrivateImage";
import { REPORT_STATUS_LABEL, signatureStep } from "./serviceReportWords";
import reportStyles from "./ServiceReports.module.css";
import styles from "../requests/Requests.module.css";

type Tab = "details" | "lines" | "findings" | "photos" | "signatures" | "history";

interface ServiceReportPanelProps {
  report: ServiceReport;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function ServiceReportPanel({ report: r, menu, onClose }: ServiceReportPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const tabs: TabSpec<Tab>[] = [
    { id: "details", label: "Details" },
    { id: "lines", label: `Services & parts (${String(r.items.length)})` },
    { id: "findings", label: "Findings" },
    { id: "photos", label: `Photos (${String(r.photos.length)})` },
    { id: "signatures", label: "Signatures" },
    { id: "history", label: `History (${String(r.history.length)})` },
  ];

  return (
    <DetailPanel
      label={r.sr_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{r.sr_no}</h2>
            <p className={panel.description}>{r.work_order.summary}</p>
          </div>
          {menu}
        </>
      }
    >
      <OverflowTabs tabs={tabs} current={tab} onSelect={setTab} label={`${r.sr_no} details`} idPrefix="sr" />
      <div role="tabpanel" id={`sr-panel-${tab}`} aria-labelledby={`sr-tab-${tab}`} className={panel.panel}>
        <div className={panel.scroll}>
          {tab === "details" ? (
            <DetailsTab r={r} />
          ) : tab === "lines" ? (
            <LinesTab r={r} />
          ) : tab === "findings" ? (
            <dl className={styles.details}>
              <Fact label="Findings" wide>
                {r.findings}
              </Fact>
              <Fact label="Remarks" wide>
                {r.remarks}
              </Fact>
            </dl>
          ) : tab === "photos" ? (
            <PhotosTab r={r} />
          ) : tab === "signatures" ? (
            <SignaturesTab r={r} />
          ) : (
            <HistoryTab r={r} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function DetailsTab({ r }: { r: ServiceReport }) {
  const { membership } = useShellContext();
  const seesWorkOrders = useAccess().canSee("work_order");
  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <span className={styles.status} data-status={r.status === "SIGNED" ? "COMPLETED" : "NEW"}>
          {REPORT_STATUS_LABEL[r.status]}
        </span>
      </Fact>
      <Fact label="Signatures">{signatureStep(r)}</Fact>
      <Fact label="Owner">{r.owner?.name}</Fact>
      <Fact label="Appointment">
        <Link to={`${appointmentsPath(membership.org_slug)}/${r.appointment.id}`}>
          {r.appointment.sa_no}
        </Link>
      </Fact>
      <Fact label="Work order">
        <LinkIfSeen
          seen={r.work_order.in_sight && seesWorkOrders}
          to={`${workOrdersPath(membership.org_slug)}/${r.work_order.id}`}
        >
          {r.work_order.wo_no}
        </LinkIfSeen>
      </Fact>
      <Fact label="Visit">
        {[
          formatDate(r.appointment.scheduled_date),
          r.appointment.start_time && r.appointment.end_time
            ? `${r.appointment.start_time}–${r.appointment.end_time}`
            : "",
        ]
          .filter(Boolean)
          .join(", ")}
      </Fact>
      <Fact label="Technician">{r.technician?.name ?? null}</Fact>
      <Fact label="Customer">{r.customer.name}</Fact>
      <Fact label="Assets" wide>
        {r.assets.length
          ? r.assets.map((a) => [a.name, a.serial_number].filter(Boolean).join(" · ")).join("\n")
          : null}
      </Fact>
      <Fact label="Address" wide>
        {formatAddress(r.address)}
      </Fact>
      <Fact label="Written by">
        {[r.created_by_name, formatDateTime(r.created_at)].filter(Boolean).join(", ")}
      </Fact>
    </dl>
  );
}

function LinesTab({ r }: { r: ServiceReport }) {
  if (r.items.length === 0) {
    return <p className={styles.historyMeta}>No services or parts yet.</p>;
  }
  return (
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>What this visit did and used</caption>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col">Type</th>
          <th scope="col">Qty</th>
        </tr>
      </thead>
      <tbody>
        {r.items.map((line) => (
          <tr key={line.id}>
            <td>
              {line.item_name}
              {line.description && <span className={styles.historyMeta}>{line.description}</span>}
            </td>
            <td>{line.line_type === "PART" ? "Part" : "Service"}</td>
            <td>{line.quantity}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PhotosTab({ r }: { r: ServiceReport }) {
  if (r.photos.length === 0) return <p className={styles.historyMeta}>No photos.</p>;
  return (
    <ul className={reportStyles.photoGrid} aria-label="Photos">
      {r.photos.map((photo) => (
        <li key={photo.id}>
          <PrivateImage src={photo.url} alt={photo.caption || "Photo"} className={reportStyles.photo} />
          {photo.caption && <span className={styles.historyMeta}>{photo.caption}</span>}
        </li>
      ))}
    </ul>
  );
}

function SignaturesTab({ r }: { r: ServiceReport }) {
  return (
    <dl className={styles.details}>
      <Fact label="Technician" wide>
        {r.technician_signature ? (
          <>
            <PrivateImage
              src={r.technician_signature.url}
              alt="The technician's signature"
              className={reportStyles.signature}
            />
            <span className={styles.historyMeta}>
              {[r.technician_signature.signed_by_name, formatDateTime(r.technician_signature.signed_at)]
                .filter(Boolean)
                .join(", ")}
            </span>
          </>
        ) : (
          "Not signed yet"
        )}
      </Fact>
      <Fact label="Customer" wide>
        {r.customer_signature ? (
          <>
            <PrivateImage
              src={r.customer_signature.url}
              alt="The customer's signature"
              className={reportStyles.signature}
            />
            <span className={styles.historyMeta}>
              {[
                r.customer_name,
                r.customer_signed_via === "LINK" ? "by sign link" : "on the device",
                formatDateTime(r.customer_signature.signed_at),
              ]
                .filter(Boolean)
                .join(", ")}
            </span>
          </>
        ) : (
          "Not signed yet"
        )}
      </Fact>
    </dl>
  );
}

function HistoryTab({ r }: { r: ServiceReport }) {
  const entries = [...r.history].reverse();
  return (
    <ol className={styles.history} aria-label="History, newest first">
      {entries.map((entry, index) => (
        <li key={`${entry.at}-${String(index)}`}>
          {!entry.from
            ? entry.to === "DRAFT" && index === entries.length - 1
              ? "Written"
              : "Changed"
            : entry.to === "SIGNED"
              ? "Signed"
              : "Reopened"}
          {entry.reason && `: ${entry.reason}`}
          <span className={styles.historyMeta}>
            {[entry.by_name, formatDateTime(entry.at)].filter(Boolean).join(", ")}
          </span>
        </li>
      ))}
    </ol>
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
