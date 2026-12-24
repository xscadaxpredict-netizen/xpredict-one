/**
 * SERVICES -> SERVICE REPORTS (the owner, 2026-12-08; after Zoho FSM): every
 * report you may see -- seen like its appointment -- newest first, in the
 * shared list format: a filter (Drafts by default -- the reports still to be
 * finished), the topbar's search, a ⋮ per row, and a report opening beside the
 * list at its own address (`service-reports/<id>`, `ServiceReportPanel`).
 *
 * THERE IS NO "NEW" BUTTON HERE: a report is written FROM ITS APPOINTMENT while
 * the visit is in progress ("Write service report" on the appointment). The
 * form is its own page; signing, the sign link and reopening are small dialogs.
 */

import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useServiceAccess } from "../../../../shared/appContext";
import { useListFilter } from "../../../../shared/useListFilter";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { formatDate } from "../../../../shared/format/date";
import { fetchServiceReportPdf, type ServiceReport } from "./api/serviceReports";
import { useServiceReports } from "./hooks/useServiceReports";
import { ReopenReportDialog } from "./ReopenReportDialog";
import { saveBlob } from "./reportPdf";
import { ServiceReportPanel } from "./ServiceReportPanel";
import { SignLinkDialog } from "./SignLinkDialog";
import { SignReportDialog, type SignTarget } from "./SignReportDialog";
import {
  REPORT_STATUS_LABEL,
  reportPdfName,
  serviceReportFormPath,
  serviceReportPdfPath,
  serviceReportsPath,
  signatureStep,
} from "./serviceReportWords";
import styles from "../requests/Requests.module.css";

type Filter = "DRAFT" | "SIGNED" | "all";

const FILTERS = [
  { value: "DRAFT", label: "Drafts" },
  { value: "SIGNED", label: "Signed" },
  { value: "all", label: "All service reports" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  DRAFT: "draft service reports",
  SIGNED: "signed service reports",
  all: "service reports",
};

/**
 * WHY THE SIGNING ITEMS ARE GREY for somebody holding `sign` (2026-12-09):
 * only the visit's own technician signs, and hands the device over.
 */
function notTheTechnician(r: ServiceReport): string {
  const who = r.technician?.name ?? "its technician";
  return r.you.send_sign_link
    ? `Only ${who}, the technician on ${r.appointment.sa_no}, signs. You may send the sign link${
        r.technician_signature ? "" : " once they have"
      }.`
    : `Only ${who}, the technician on ${r.appointment.sa_no}, signs or sends the sign link.`;
}

export function ServiceReportsScreen() {
  const { membership } = useShellContext();
  const access = useServiceAccess();
  const can = {
    update: access.can("dms.service_report.update"),
    sign: access.can("dms.service_report.sign"),
    reopen: access.can("dms.service_report.reopen"),
  };

  const { data: reports, isPending, isError, error, refetch } = useServiceReports();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useListFilter<Filter>(FILTERS, "DRAFT");
  const [signing, setSigning] = useState<SignTarget | null>(null);
  const [linking, setLinking] = useState<ServiceReport | null>(null);
  const [reopening, setReopening] = useState<ServiceReport | null>(null);
  // Download PDF (2026-12-09): the server builds it on this request; a moment.
  const [downloading, setDownloading] = useState<{ text: string; failed: boolean } | null>(null);

  const downloadPdf = (r: ServiceReport) => {
    setDownloading({ text: `Making ${r.sr_no}'s PDF…`, failed: false });
    fetchServiceReportPdf(membership.org_slug, r.id)
      .then((blob) => {
        saveBlob(blob, reportPdfName(r.sr_no));
        setDownloading(null);
      })
      .catch(() =>
        setDownloading({ text: `${r.sr_no}'s PDF could not be made. Please try again.`, failed: true }),
      );
  };

  const { reportId } = useParams<{ reportId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = serviceReportsPath(membership.org_slug);

  const shown = reports?.filter(
    (r) => (filter === "all" || r.status === filter) && matches(r, query),
  );
  const selected = reportId ? reports?.find((r) => r.id === reportId) : undefined;

  const menu = (r: ServiceReport) => {
    const draft = r.status === "DRAFT";
    const techSigned = r.technician_signature !== null;
    return (
      <RowMenu
        label={`More actions for ${r.sr_no}`}
        items={[
          {
            label: "Edit",
            disabled: !can.update || !draft,
            onSelect: () =>
              void navigate(
                serviceReportFormPath({ orgSlug: membership.org_slug, reportId: r.id, back: pathname }),
              ),
          },
          {
            label: "View PDF",
            onSelect: () =>
              void navigate(
                serviceReportPdfPath({ orgSlug: membership.org_slug, reportId: r.id, back: pathname }),
              ),
          },
          { label: "Download PDF", onSelect: () => downloadPdf(r) },
          {
            label: techSigned ? "Sign again as technician" : "Sign as technician",
            disabled: !can.sign || !r.you.sign || !draft || r.items.length === 0,
            onSelect: () => setSigning({ report: r, signer: "technician" }),
          },
          {
            label: "Customer signs here",
            disabled: !can.sign || !r.you.sign || !draft || !techSigned,
            onSelect: () => setSigning({ report: r, signer: "customer" }),
          },
          {
            label: "Send sign link",
            disabled: !can.sign || !r.you.send_sign_link || !draft || !techSigned,
            onSelect: () => setLinking(r),
          },
          {
            label: "Reopen",
            disabled: !can.reopen || draft,
            onSelect: () => setReopening(r),
          },
        ]}
        note={
          !can.update && !can.sign && !can.reopen
            ? "You can view service reports but not change them."
            : draft && can.sign && !r.you.sign
              ? notTheTechnician(r)
              : draft && !techSigned
              ? "The technician signs first; then the customer, here or by link."
              : undefined
        }
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Service Reports</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="service-reports-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 service report" : `${String(shown.length)} service reports`}
          </span>
        )}
        {downloading && (
          <span role={downloading.failed ? "alert" : "status"} className={listStyles.count}>
            {downloading.text}
          </span>
        )}
        <span className={listStyles.spacer} />
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="service reports" columns={[240, 200, 150, 160, 180, 100, 56]} rows={6} />
          )}

          {isError && (
            <ErrorState
              title="Could not load service reports"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Service reports. Select one to see it.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Service report</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Visit</th>
                    <th scope="col">Technician</th>
                    <th scope="col">Signatures</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => (
                    <ReportRow
                      key={r.id}
                      report={r}
                      basePath={basePath}
                      isOpen={r.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${r.id}`)}
                      menu={menu(r)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {reports && reports.length === 0
                    ? "No service reports yet. Write one from an appointment in progress."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {reportId && reports && !selected && (
            <p className={listStyles.missing} role="status">
              That service report does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all service reports
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <ServiceReportPanel
              key={selected.id}
              report={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <SignReportDialog target={signing} onClose={() => setSigning(null)} />
      <SignLinkDialog target={linking} onClose={() => setLinking(null)} />
      <ReopenReportDialog target={reopening} onClose={() => setReopening(null)} />
    </div>
  );
}

function ReportRow({
  report: r,
  basePath,
  isOpen: open,
  onSelect,
  menu,
}: {
  report: ServiceReport;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  return (
    <tr className={listStyles.row} data-open={open || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${r.id}`}
            className={listStyles.primary}
            aria-current={open ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {r.sr_no}
          </Link>
          <span className={listStyles.sub}>
            {r.appointment.sa_no} · {r.work_order.summary}
          </span>
        </div>
      </th>
      <td>
        <div className={listStyles.stack}>
          <span>{r.customer.name}</span>
          {r.address.city && <span className={listStyles.sub}>{r.address.city}</span>}
        </div>
      </td>
      <td className={styles.nowrap}>{formatDate(r.appointment.scheduled_date)}</td>
      <td>{r.technician ? r.technician.name : "—"}</td>
      <td>{signatureStep(r)}</td>
      <td>
        <span className={styles.status} data-status={r.status === "SIGNED" ? "COMPLETED" : "NEW"}>
          {REPORT_STATUS_LABEL[r.status]}
        </span>
      </td>
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

/** Case-insensitive, across the numbers, the customer, the technician and the lines. */
function matches(r: ServiceReport, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    r.sr_no,
    r.appointment.sa_no,
    r.work_order.wo_no,
    r.work_order.summary,
    r.customer.name,
    r.technician?.name,
    r.address.city,
    ...r.items.map((line) => line.item_name),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}
