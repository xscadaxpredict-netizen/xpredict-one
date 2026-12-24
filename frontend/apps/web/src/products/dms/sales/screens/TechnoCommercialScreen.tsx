/**
 * Sales -> TECHNO-COMMERCIAL, in the shared list format (the owner, 2026-11-26:
 * Sales like the Admin panel and DMS settings): every techno-commercial
 * document, a filter on the left (all / on a quotation / on a customer / general) and Upload
 * Document on the right, a ⋮ per row, and a document opening beside the list at
 * its own address (`sales/techno-commercial/<id>`, `TechnoCommercialPanel`).
 *
 * Was a table of expanding rows with icon buttons and its own search box; the
 * topbar's search finds a title, customer, quote or file now. Upload, edit, view,
 * download and delete are the old calls, unchanged.
 */

import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useAccess } from "../../../../shell/access";
import { useShellContext } from "../../../../shell/context";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import {
  useTechnoCommercialDocuments,
  useUploadTechnoCommercialDocument,
  useUpdateTechnoCommercialDocument,
  useDeleteTechnoCommercialDocument,
} from "../hooks/useTechnoCommercial";
import type { TechnoCommercialDocument } from "../api/technoCommercial";
import { TechnoCommercialDialog } from "../components/TechnoCommercialDialog";
import {
  TechnoCommercialPanel,
  downloadDocument,
} from "../components/TechnoCommercialPanel";
import { DocumentViewerDialog } from "../components/DocumentViewerDialog";
import { formatDate } from "../../../../shared/format/date";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import styles from "./Sales.module.css";

type Filter = "all" | "quotation" | "customer" | "general";

const FILTERS = [
  { value: "all", label: "All documents" },
  { value: "quotation", label: "On a quotation" },
  { value: "customer", label: "On a customer only" },
  { value: "general", label: "General" },
] as const;

/** Who a document is for (2026-12-24); a number or name typed in older ones counts too. */
function kindOf(doc: TechnoCommercialDocument): Exclude<Filter, "all"> {
  if (doc.quotation || doc.quote_number) return "quotation";
  return doc.customer || doc.customer_name ? "customer" : "general";
}

const NONE: Record<Filter, string> = {
  all: "No documents",
  quotation: "No documents on a quotation",
  customer: "No documents on a customer only",
  general: "No general documents",
};

export function TechnoCommercialScreen() {
  const { membership } = useShellContext();
  // Every action checks its own permission (`permissions/0029`), as the server does.
  const access = useAccess();
  const canUpload = access.can("dms.techno_commercial.create");
  // Everything, searched here: the topbar's box ("Search documents", `NavItem.search`).
  const {
    data: documents,
    isPending,
    isError,
    error,
    refetch,
  } = useTechnoCommercialDocuments();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");

  const { documentId } = useParams<{ documentId: string }>();
  const navigate = useNavigate();
  const basePath = `/${membership.org_slug}/dms/sales/techno-commercial`;

  const uploadMutation = useUploadTechnoCommercialDocument();
  const updateMutation = useUpdateTechnoCommercialDocument();
  const deleteMutation = useDeleteTechnoCommercialDocument();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingDoc, setEditingDoc] = useState<TechnoCommercialDocument | null>(
    null,
  );
  const [viewingDoc, setViewingDoc] = useState<TechnoCommercialDocument | null>(
    null,
  );
  const [deleting, setDeleting] = useState<TechnoCommercialDocument | null>(
    null,
  );
  const [failure, setFailure] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  /*
   * `shown` is the LIST's view (filter, search); `selected` is what the URL
   * says is OPEN, looked up in the FULL list -- a search is no reason to close
   * the document somebody is reading.
   */
  const shown = documents?.filter(
    (doc) =>
      (filter === "all" || filter === kindOf(doc)) &&
      matches(doc, query),
  );
  const selected = documentId
    ? documents?.find((doc) => doc.id === documentId)
    : undefined;

  const openUpload = () => {
    setEditingDoc(null);
    setFormError(null);
    setDialogOpen(true);
  };

  const openEdit = (doc: TechnoCommercialDocument) => {
    setEditingDoc(doc);
    setFormError(null);
    setDialogOpen(true);
  };

  const closeDialog = () => {
    setDialogOpen(false);
    setEditingDoc(null);
  };

  const handleSubmit = async (formData: FormData) => {
    setFormError(null);
    try {
      if (editingDoc) {
        await updateMutation.mutateAsync({
          documentId: editingDoc.id,
          formData,
        });
      } else {
        const created = await uploadMutation.mutateAsync(formData);
        // The new document opens beside the list.
        void navigate(`${basePath}/${created.id}`);
      }
      closeDialog();
    } catch (err) {
      // Said inside the dialog, which stays open with what was typed.
      setFormError(
        apiErrorMessage(err, "The document was not saved. Please try again."),
      );
    }
  };

  const handleDelete = () => {
    if (!deleting) return;
    const doc = deleting;
    deleteMutation.mutate(doc.id, {
      onSuccess: () => {
        if (doc.id === selected?.id) void navigate(basePath);
      },
      onError: (err) =>
        setFailure(apiErrorMessage(err, "Failed to delete the document.")),
    });
  };

  /** The ⋮ of a row, and of the open document's panel. */
  const menu = (doc: TechnoCommercialDocument) => (
    <RowMenu
      label={`More actions for ${doc.title}`}
      items={[
        ...(doc.file_url
          ? [
              { label: "View", onSelect: () => setViewingDoc(doc) },
              {
                label: "Download",
                disabled: !access.can("dms.techno_commercial.download"),
                onSelect: () => downloadDocument(doc),
              },
            ]
          : []),
        {
          label: "Edit",
          disabled: !access.can("dms.techno_commercial.update"),
          onSelect: () => openEdit(doc),
        },
        {
          label: "Delete",
          danger: true,
          disabled: !access.can("dms.techno_commercial.delete"),
          onSelect: () => setDeleting(doc),
        },
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Techno-Commercial</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="techno-filter"
          value={filter}
          options={FILTERS}
          onChange={setFilter}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1
              ? "1 document"
              : `${String(shown.length)} documents`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canUpload ? undefined : true}
          title={canUpload ? undefined : "You can view documents but not upload them."}
          onClick={() => {
            if (canUpload) openUpload();
          }}
        >
          <PlusIcon />
          Upload Document
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton
              label="techno-commercial documents"
              columns={[260, 200, 160, 110, 56]}
              rows={5}
            />
          )}

          {isError && (
            <ErrorState
              title="Could not load techno-commercial documents"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Techno-commercial documents. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Document</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Quotation</th>
                    <th scope="col">Uploaded</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((doc) => (
                    <DocumentRow
                      key={doc.id}
                      doc={doc}
                      basePath={basePath}
                      isOpen={doc.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${doc.id}`)}
                      menu={menu(doc)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {documents && documents.length === 0
                    ? "No techno-commercial documents yet. Upload one to view, edit or download it any time."
                    : query.trim()
                      ? `${NONE[filter]} match “${query.trim()}”.`
                      : `${NONE[filter]}.`}
                </p>
              )}
            </div>
          )}

          {/* An address naming a document not in the list: a stale link, or one
              deleted since. Said, not silently dropped. */}
          {documentId && documents && !selected && (
            <p className={listStyles.missing} role="status">
              That document no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all documents
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <TechnoCommercialPanel
              key={selected.id}
              doc={selected}
              menu={menu(selected)}
              onView={() => setViewingDoc(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      {/* Mounted only while open: it loads the customers and quotations, and
          two copies would share field ids. */}
      {dialogOpen && (
        <TechnoCommercialDialog
          open={dialogOpen}
          onClose={closeDialog}
          onSubmit={(formData) => void handleSubmit(formData)}
          isPending={uploadMutation.isPending || updateMutation.isPending}
          initialData={editingDoc}
          serverError={formError}
        />
      )}

      {viewingDoc && (
        <DocumentViewerDialog
          title={viewingDoc.title}
          fileName={viewingDoc.file_name}
          fileUrl={viewingDoc.file_url}
          onClose={() => setViewingDoc(null)}
        />
      )}

      <ConfirmDialog
        open={deleting !== null}
        title="Delete document"
        message={`Delete “${deleting?.title ?? ""}”? The file is removed too.`}
        confirmLabel="Delete"
        intent="danger"
        onConfirm={() => {
          handleDelete();
          setDeleting(null);
        }}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="Document not deleted"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </div>
  );
}

// ---- Row -------------------------------------------------------------------

function DocumentRow({
  doc,
  basePath,
  isOpen,
  onSelect,
  menu,
}: {
  doc: TechnoCommercialDocument;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  return (
    <tr
      className={listStyles.row}
      data-open={isOpen || undefined}
      onClick={onSelect}
    >
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${doc.id}`}
            className={listStyles.primary}
            aria-current={isOpen ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {doc.title}
          </Link>
          {doc.file_name && (
            <span className={listStyles.sub}>{doc.file_name}</span>
          )}
        </div>
      </th>
      <td>
        {doc.customer_name || <span className={listStyles.sub}>General</span>}
      </td>
      <td className={styles.nowrap}>{doc.quote_number || "—"}</td>
      <td className={styles.nowrap}>{formatDate(doc.created_at)}</td>
      {/* Stops clicks from the ⋮ and its dialogs (portals, which React still
          bubbles) reaching the row and opening it. */}
      <td
        className={listStyles.actions}
        onClick={(event) => event.stopPropagation()}
      >
        {menu}
      </td>
    </tr>
  );
}

// ---- Helpers ----------------------------------------------------------------

/** Case-insensitive, across what somebody would type: title, customer, site, quote, file, notes. */
function matches(doc: TechnoCommercialDocument, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [doc.title, doc.customer_name, doc.site_name, doc.quote_number, doc.file_name, doc.notes]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

function PlusIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 16 16"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M8 3v10M3 8h10"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
    </svg>
  );
}
