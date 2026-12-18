/**
 * Upload / Edit a techno-commercial document -- a SMALL form, so the white
 * dialog of the shared format (`formDialogStyles`, the owner, 2026-11-26):
 * the file, a title, which site or customer it is for, a quote reference and
 * notes. Only the drop zone is styled here.
 *
 * The fields and what is sent are the old dialog's, unchanged.
 */

import { useEffect, useRef, useState } from "react";
import { UploadCloudIcon, FileTextIcon, XIcon } from "lucide-react";
import { formDialogStyles as form } from "@xpredict/ui";

import type { TechnoCommercialDocument } from "../api/technoCommercial";
import { useConfirmedSites } from "../hooks/useTechnoCommercial";
import styles from "./TechnoCommercialDialog.module.css";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";

interface TechnoCommercialDialogProps {
  open: boolean;
  onClose: () => void;
  onSubmit: (formData: FormData) => void;
  isPending: boolean;
  initialData?: TechnoCommercialDocument | null;
  /** Why the server refused the last save; shown inside the dialog. */
  serverError?: string | null;
}

const ACCEPT = ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.jpg,.jpeg,.png,.zip";

/** "techno_commercial-v2.pdf" -> "techno commercial v2", as a starting title. */
function titleFromFile(file: File): string {
  return file.name.replace(/\.[^/.]+$/, "").replace(/[-_]/g, " ");
}

export function TechnoCommercialDialog({
  open,
  onClose,
  onSubmit,
  isPending,
  initialData,
  serverError,
}: TechnoCommercialDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // The org-scoped hook (the raw useQuery let the cache key forget the organisation).
  const { data: sites = [] } = useConfirmedSites();

  // The document's owner (2026-12-09): the uploader unless changed here.
  const owner = useOwnerPick("sales", initialData?.owner, initialData?.territory_id);
  const resetOwner = owner.setValue;

  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [selectedSiteId, setSelectedSiteId] = useState<string>("");
  const [siteName, setSiteName] = useState<string>("");
  const [isCustomSite, setIsCustomSite] = useState<boolean>(false);
  const [quoteNumber, setQuoteNumber] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  // Each under its own field, so it is seen where the problem is (the body scrolls).
  const [fieldErrors, setFieldErrors] = useState<{ file?: string; title?: string }>({});

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    setTitle(initialData?.title || "");
    setNotes(initialData?.notes || "");
    setSelectedSiteId(initialData?.site || "");
    setSiteName(initialData?.site_name || "");
    setQuoteNumber(initialData?.quote_number || "");
    setIsCustomSite(Boolean(initialData && !initialData.site && initialData.site_name));
    setSelectedFile(null);
    setFieldErrors({});
    resetOwner("");
  }, [open, initialData, resetOwner]);

  const chooseFile = (file: File | undefined) => {
    if (!file) return;
    setSelectedFile(file);
    if (!title) setTitle(titleFromFile(file));
    // A file chosen answers "choose a file", and gives a title if there was none.
    setFieldErrors({});
  };

  const handleSiteSelect = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const val = e.target.value;
    if (val === "__custom__") {
      setIsCustomSite(true);
      setSelectedSiteId("");
    } else if (val) {
      setIsCustomSite(false);
      setSelectedSiteId(val);
      const matched = sites.find((s) => s.id === val);
      if (matched) {
        setSiteName(matched.site_name || matched.customer_name || "");
        if (matched.quotes && matched.quotes.length > 0 && !quoteNumber) {
          setQuoteNumber(matched.quotes[0]?.quote_no || "");
        }
      }
    } else {
      setIsCustomSite(false);
      setSelectedSiteId("");
      setSiteName("");
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const errors = {
      file: !initialData && !selectedFile ? "Please choose a file to upload." : undefined,
      title: !title.trim() ? "Document title is required." : undefined,
    };
    setFieldErrors(errors);
    if (errors.file || errors.title) return;

    const formData = new FormData();
    formData.append("title", title.trim());
    formData.append("notes", notes.trim());
    if (selectedSiteId) formData.append("site", selectedSiteId);
    if (siteName.trim()) formData.append("site_name", siteName.trim());
    if (quoteNumber.trim()) formData.append("quote_number", quoteNumber.trim());
    if (selectedFile) formData.append("file", selectedFile);
    if (owner.value) formData.append("owner_user_id", owner.value);

    onSubmit(formData);
  };

  return (
    <dialog
      ref={dialogRef}
      className={form.dialog}
      onClose={onClose}
      aria-labelledby="tc-dialog-title"
    >
      <div className={form.header}>
        <div>
          <h2 id="tc-dialog-title" className={form.title}>
            {initialData ? "Edit Document" : "Upload Document"}
          </h2>
          <p className={form.description}>
            A techno-commercial document, for a site or general.
          </p>
        </div>
        <button type="button" className={form.closeBtn} onClick={onClose} aria-label="Close">
          <XIcon size={20} aria-hidden="true" />
        </button>
      </div>

      <form className={form.form} onSubmit={handleSubmit} noValidate>
        <div className={form.body}>
          {/* Why the server refused the save: at the top, where it is seen. */}
          {serverError && (
            <p className={form.error} role="alert">
              {serverError}
            </p>
          )}

          {/* The file */}
          <div className={form.field}>
            <span className={form.label} id="tc-file-label">
              Document file{!initialData && <span className={form.required}>*</span>}
            </span>
            <input
              ref={fileInputRef}
              type="file"
              hidden
              aria-labelledby="tc-file-label"
              accept={ACCEPT}
              onChange={(e) => chooseFile(e.target.files?.[0])}
            />

            {selectedFile ? (
              <div className={styles.filePreview}>
                <div className={styles.fileInfo}>
                  <FileTextIcon size={24} className={styles.dropzoneIcon} aria-hidden="true" />
                  <div>
                    <div className={styles.fileName}>{selectedFile.name}</div>
                    <div className={styles.fileMeta}>
                      {initialData ? "Replaces the current file" : "Ready to upload"}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  className={styles.fileAction}
                  onClick={() => setSelectedFile(null)}
                >
                  Remove
                </button>
              </div>
            ) : initialData?.file_name ? (
              <div className={styles.filePreview}>
                <div className={styles.fileInfo}>
                  <FileTextIcon size={24} className={styles.dropzoneIcon} aria-hidden="true" />
                  <div>
                    <div className={styles.fileName}>{initialData.file_name}</div>
                    <div className={styles.fileMeta}>Current file</div>
                  </div>
                </div>
                <button
                  type="button"
                  className={styles.fileAction}
                  onClick={() => fileInputRef.current?.click()}
                >
                  Replace
                </button>
              </div>
            ) : (
              <button
                type="button"
                className={`${styles.dropzone} ${isDragging ? styles.dropzoneDragging : ""}`}
                aria-describedby="tc-file-hint"
                onClick={() => fileInputRef.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  chooseFile(e.dataTransfer.files[0]);
                }}
              >
                <UploadCloudIcon size={32} className={styles.dropzoneIcon} aria-hidden="true" />
                <span className={styles.dropzoneText}>
                  Drag and drop a file here, or <span className={styles.browse}>browse</span>
                </span>
                <span id="tc-file-hint" className={styles.dropzoneSubtext}>
                  PDF, Word, Excel, PowerPoint, images or ZIP, up to 25 MB
                </span>
              </button>
            )}
            {fieldErrors.file && (
              <p className={form.error} role="alert">
                {fieldErrors.file}
              </p>
            )}
          </div>

          <div className={form.field}>
            <label className={form.label} htmlFor="tc-title">
              Title<span className={form.required}>*</span>
            </label>
            <input
              id="tc-title"
              className={form.input}
              type="text"
              placeholder="e.g. Techno-Commercial Proposal"
              value={title}
              aria-invalid={fieldErrors.title ? true : undefined}
              aria-describedby={fieldErrors.title ? "tc-title-error" : undefined}
              onChange={(e) => {
                setTitle(e.target.value);
                setFieldErrors((current) => ({ ...current, title: undefined }));
              }}
            />
            {fieldErrors.title && (
              <p id="tc-title-error" className={form.error} role="alert">
                {fieldErrors.title}
              </p>
            )}
          </div>

          <div className={form.field}>
            <label className={form.label} htmlFor="tc-site">
              Site / Customer
            </label>
            <select
              id="tc-site"
              className={form.select}
              value={isCustomSite ? "__custom__" : selectedSiteId}
              onChange={handleSiteSelect}
            >
              <option value="">General (no site)</option>
              {sites.map((site) => (
                <option key={site.id} value={site.id}>
                  {site.site_name || "Site"} · {site.customer_name}
                  {site.oc_number ? ` (${site.oc_number})` : ""}
                </option>
              ))}
              <option value="__custom__">Another site or prospective customer…</option>
            </select>
          </div>

          {(isCustomSite || (!selectedSiteId && siteName)) && (
            <div className={form.field}>
              <label className={form.label} htmlFor="tc-custom-site">
                Site or customer name
              </label>
              <input
                id="tc-custom-site"
                type="text"
                className={form.input}
                placeholder="e.g. Phoenix Mall"
                value={siteName}
                onChange={(e) => setSiteName(e.target.value)}
              />
            </div>
          )}

          <div className={form.field}>
            <label className={form.label} htmlFor="tc-quote">
              Quote reference
            </label>
            <input
              id="tc-quote"
              type="text"
              className={form.input}
              placeholder="e.g. QT/HO/26-27/0001"
              value={quoteNumber}
              onChange={(e) => setQuoteNumber(e.target.value)}
            />
          </div>

          <OwnerField
            module="sales"
            id="tc-owner"
            value={owner.value}
            onChange={owner.setValue}
            current={initialData?.owner}
            territoryId={initialData?.territory_id}
            classes={{ field: form.field, label: form.label, select: form.select }}
          />

          <div className={form.field}>
            <label className={form.label} htmlFor="tc-notes">
              Notes
            </label>
            <textarea
              id="tc-notes"
              className={form.textarea}
              rows={3}
              placeholder="Any remarks or description"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>

        </div>

        <div className={form.footer}>
          <button type="button" className={form.btnSecondary} onClick={onClose} disabled={isPending}>
            Cancel
          </button>
          <button type="submit" className={form.btnPrimary} disabled={isPending}>
            {isPending ? "Saving…" : initialData ? "Save" : "Upload"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
