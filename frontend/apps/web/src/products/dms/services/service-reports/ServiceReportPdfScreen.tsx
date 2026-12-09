/**
 * ⋮ VIEW PDF (the owner, 2026-12-09): the service report exactly as Download
 * PDF gives it -- the server's PDF, built on this request and never saved --
 * page by page, with a Download button at the top. Behind the same checks as
 * the report: somebody who may not see it gets "not found".
 */

import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";
import { asProblem } from "@xpredict/api-client";

import { useShellContext } from "../../../../shell/context";
import { fetchServiceReportPdf } from "./api/serviceReports";
import { useServiceReports } from "./hooks/useServiceReports";
import { renderPdfPages, saveBlob } from "./reportPdf";
import { reportPdfName, serviceReportBack } from "./serviceReportWords";
import styles from "./ServiceReports.module.css";

type State =
  | { kind: "loading" }
  | { kind: "ready"; blob: Blob; pages: string[] }
  | { kind: "failed"; message: string };

export function ServiceReportPdfScreen() {
  const { membership } = useShellContext();
  const orgSlug = membership.org_slug;
  const { reportId = "" } = useParams<{ reportId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = serviceReportBack(search.get("back"), orgSlug, reportId);
  const { data: reports } = useServiceReports();
  const report = reports?.find((r) => r.id === reportId);
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    setState({ kind: "loading" });
    fetchServiceReportPdf(orgSlug, reportId)
      .then(async (blob) => {
        const pages = await renderPdfPages(blob);
        if (!cancelled) setState({ kind: "ready", blob, pages });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setState({
          kind: "failed",
          message:
            asProblem(error).status === 404
              ? "This service report does not exist, or you cannot see it."
              : "The PDF could not be made. Please try again.",
        });
      });
    return () => {
      cancelled = true;
    };
  }, [orgSlug, reportId]);

  const title = report ? `${report.sr_no} · PDF` : "Service report PDF";

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button
            type="button"
            className={page.back}
            onClick={() => void navigate(back)}
            aria-label="Back"
          >
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{title}</h1>
            <p className={page.subtitle}>What Download PDF gives, page by page.</p>
          </div>
          <button
            type="button"
            className={`${page.btnPrimary} ${styles.pdfDownload}`}
            disabled={state.kind !== "ready"}
            onClick={() => {
              if (state.kind === "ready") {
                saveBlob(state.blob, reportPdfName(report?.sr_no ?? "service-report"));
              }
            }}
          >
            Download
          </button>
        </div>
      </header>

      <div className={`${page.body} ${styles.pdfPages}`}>
        {state.kind === "loading" && (
          <p className={page.notice} role="status">
            Making the PDF…
          </p>
        )}
        {state.kind === "failed" && (
          <p className={page.banner} role="alert">
            {state.message}
          </p>
        )}
        {state.kind === "ready" &&
          state.pages.map((src, index) => (
            <img
              key={src.slice(-32) + String(index)}
              src={src}
              className={styles.pdfPage}
              alt={`Page ${String(index + 1)} of ${String(state.pages.length)}`}
            />
          ))}
      </div>
    </div>
  );
}
