/**
 * An AMC type opened beside Masters -> AMC Types (2026-12-07):
 *
 *   Details     territory, what it covers, status, how many plans are on it
 *   Clauses     in order -- copied onto each NEW plan of this type
 *   Documents   the terms, brochure, rate card: Add document, open, remove
 */

import { useState, type ReactNode } from "react";
import { ConfirmDialog, DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { formatDateTime } from "../../../../shared/format/date";
import { OverflowTabs, type TabSpec } from "../../../../shared/components/OverflowTabs";
import clauseStyles from "../../../../shared/components/Clauses.module.css";
import styles from "../../services/requests/Requests.module.css";
import type { AmcTypeDocument, AmcTypeRecord } from "./amcTypes";
import { coversPartsWord, offeredAt, SHARED_NOTE } from "./amcTypeWords";
import { UploadAmcTypeDocumentDialog } from "./UploadAmcTypeDocumentDialog";
import { useDeleteAmcTypeDocument } from "./useAmcTypes";

type Tab = "details" | "clauses" | "documents";

interface AmcTypePanelProps {
  type: AmcTypeRecord;
  menu: ReactNode;
  /**
   * May change it (documents included): SMS (no permissions yet), and the type
   * is filed where this person works (not shared with them).
   */
  canUpdate: boolean;
  onClose: () => void;
}

export function AmcTypePanel({ type, menu, canUpdate, onClose }: AmcTypePanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const tabs: TabSpec<Tab>[] = [
    { id: "details", label: "Details" },
    { id: "clauses", label: `Clauses (${String(type.clauses.length)})` },
    { id: "documents", label: `Documents (${String(type.documents.length)})` },
  ];

  return (
    <DetailPanel
      label={type.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{type.name}</h2>
            <p className={panel.description}>{type.description || "AMC type"}</p>
          </div>
          {menu}
        </>
      }
    >
      <OverflowTabs tabs={tabs} current={tab} onSelect={setTab} label={`${type.name} details`} idPrefix="amct" />
      <div role="tabpanel" id={`amct-panel-${tab}`} aria-labelledby={`amct-tab-${tab}`} className={panel.panel}>
        <div className={panel.scroll}>
          {tab === "details" ? (
            <dl className={styles.details}>
              <Fact label="Status">
                <span className={styles.status} data-status={type.is_active ? "ACTIVE" : "EXPIRED"}>
                  {type.is_active ? "Active" : "Inactive"}
                </span>
              </Fact>
              <Fact label="Territory">{type.territory_name}</Fact>
              <Fact label="Covers">{coversPartsWord(type.covers_parts)}</Fact>
              <Fact label="AMC plans on it">{String(type.plan_count)}</Fact>
              <Fact label="Quotes and orders on it">{String(type.sales_count)}</Fact>
              <Fact label="Last changed">{formatDateTime(type.updated_at)}</Fact>
              <Fact label="Offered on" wide>
                {offeredAt(type)}
              </Fact>
              <Fact label="Description" wide>
                {type.description}
              </Fact>
            </dl>
          ) : tab === "clauses" ? (
            type.clauses.length === 0 ? (
              <p className={styles.historyMeta}>No clauses yet. Edit the type to add them.</p>
            ) : (
              <>
                <p className={styles.historyMeta}>
                  Copied onto each new AMC plan of this type. Plans already made keep their own.
                </p>
                <ol className={clauseStyles.readList} aria-label="Clauses">
                  {type.clauses.map((clause) => (
                    <li key={clause.id}>{clause.text}</li>
                  ))}
                </ol>
              </>
            )
          ) : (
            <DocumentsTab type={type} canUpdate={canUpdate} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function DocumentsTab({ type, canUpdate }: { type: AmcTypeRecord; canUpdate: boolean }) {
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<AmcTypeDocument | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const remove = useDeleteAmcTypeDocument();

  return (
    <>
      <p className={styles.historyMeta}>
        Shown on every AMC plan of this type. Anybody with a document's link can open it.
      </p>
      {type.documents.length === 0 ? (
        <p className={styles.historyMeta}>No documents yet.</p>
      ) : (
        <table className={styles.lines}>
          <caption className={styles.visuallyHidden}>Documents</caption>
          <thead>
            <tr>
              <th scope="col">Document</th>
              <th scope="col">Added</th>
              <th scope="col">
                <span className={styles.visuallyHidden}>Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {type.documents.map((doc) => (
              <tr key={doc.id}>
                <td>
                  <a href={doc.url} target="_blank" rel="noreferrer">
                    {doc.title}
                  </a>
                </td>
                <td className={styles.nowrap}>{formatDateTime(doc.created_at)}</td>
                <td>
                  <button
                    type="button"
                    className={styles.linkButton}
                    disabled={!canUpdate}
                    onClick={() => setRemoving(doc)}
                    aria-label={`Remove ${doc.title}`}
                  >
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p>
        <button
          type="button"
          className={styles.linkButton}
          disabled={!canUpdate}
          title={
            canUpdate
              ? undefined
              : type.editable
                ? "You can view AMC types but not change them."
                : SHARED_NOTE
          }
          onClick={() => setAdding(true)}
        >
          + Add document
        </button>
      </p>

      <UploadAmcTypeDocumentDialog target={adding ? type : null} onClose={() => setAdding(false)} />
      <ConfirmDialog
        open={removing !== null}
        title="Remove document?"
        message={removing ? `${removing.title} will be removed from ${type.name}, with its file.` : ""}
        confirmLabel={remove.isPending ? "Removing…" : "Remove"}
        intent="danger"
        onConfirm={() => {
          if (!removing) return;
          remove.mutate(
            { typeId: type.id, documentId: removing.id },
            {
              onSuccess: () => setRemoving(null),
              onError: (err) => {
                setRemoving(null);
                setFailure(apiErrorMessage(err, "The document was not removed."));
              },
            },
          );
        }}
        onCancel={() => setRemoving(null)}
      />
      <ConfirmDialog
        open={failure !== null}
        title="Document not removed"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </>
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
