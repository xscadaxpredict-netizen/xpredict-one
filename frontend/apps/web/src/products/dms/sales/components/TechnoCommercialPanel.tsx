/**
 * A techno-commercial document, opened beside the list (the owner, 2026-11-26:
 * Sales in the Admin panel / DMS settings list format). The same shape as every
 * side panel: header with the title, file name and the row's own ⋮, a tab row
 * that stays put, and the tab's content scrolling.
 *
 *   Details   what the document is, for which customer and quotation, the file, notes
 *
 * The file itself opens in the viewer (View) or is saved (Download), from the
 * Details tab's buttons or the ⋮.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { TechnoCommercialDocument } from "../api/technoCommercial";
import { formatDate } from "../../../../shared/format/date";
import { useShellContext } from "../../../../shell/context";
import styles from "../screens/Sales.module.css";

type Tab = "details";

interface TechnoCommercialPanelProps {
  doc: TechnoCommercialDocument;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onView: () => void;
  onClose: () => void;
}

/** Saves the file straight to disk (it is served from our own origin, so `download` works). */
export function downloadDocument(doc: TechnoCommercialDocument) {
  const link = document.createElement("a");
  link.href = doc.file_url;
  link.download = doc.file_name || "document";
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export function TechnoCommercialPanel({ doc, menu, onView, onClose }: TechnoCommercialPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const sales = `/${useShellContext().membership.org_slug}/dms/sales`;

  return (
    <DetailPanel
      label={doc.title}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{doc.title}</h2>
            {doc.file_name && <p className={panel.description}>{doc.file_name}</p>}
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${doc.title} details`}>
        <button
          type="button"
          role="tab"
          id="tc-tab-details"
          aria-selected={tab === "details"}
          aria-controls="tc-panel-details"
          className={panel.tab}
          onClick={() => setTab("details")}
        >
          Details
        </button>
      </div>

      <div role="tabpanel" id="tc-panel-details" aria-labelledby="tc-tab-details" className={panel.panel}>
        {/* THE ONLY PART THAT SCROLLS: header and tabs stay where they are. */}
        <div className={panel.scroll}>
          {doc.file_url && (
            <div className={styles.tabToolbar}>
              <button type="button" className={styles.secondaryButton} onClick={onView}>
                View
              </button>
              <button
                type="button"
                className={styles.secondaryButton}
                onClick={() => downloadDocument(doc)}
              >
                Download
              </button>
            </div>
          )}

          <dl className={styles.details}>
            <Fact label="Title" wide>
              {doc.title}
            </Fact>
            <Fact label="Customer">
              {doc.customer ? (
                <Link to={`${sales}/customers/${doc.customer}`}>{doc.customer_name}</Link>
              ) : (
                doc.customer_name || "General"
              )}
            </Fact>
            <Fact label="Quotation">
              {doc.quotation ? (
                <Link to={`${sales}/quotations/${doc.quotation}`}>{doc.quote_number}</Link>
              ) : (
                doc.quote_number || (doc.customer ? "Not on a quotation" : "")
              )}
            </Fact>
            {doc.site && <Fact label="Site">{doc.site_name}</Fact>}
            <Fact label="File" wide>
              {doc.file_name}
            </Fact>
            <Fact label="Owner">{doc.owner?.name}</Fact>
            <Fact label="Uploaded">{formatDate(doc.created_at)}</Fact>
            <Fact label="Last changed">{formatDate(doc.updated_at)}</Fact>
            <Fact label="Notes" wide>
              {doc.notes}
            </Fact>
          </dl>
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
