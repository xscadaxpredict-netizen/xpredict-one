/**
 * Upload / Edit a techno-commercial document -- a SMALL form, so the white
 * dialog of the shared format (`formDialogStyles`, the owner, 2026-11-26):
 * the file, a title, who it is for, and notes. Only the drop zone is styled here.
 *
 * WHO IT IS FOR (the owner, 2026-12-24): a customer, or one of its quotations --
 * the quotation is optional. A customer with one quotation gets it filled in
 * (and it can be cleared); with several nothing is guessed, they are listed to
 * pick from. Picking a quotation first fills in its customer. Neither: general.
 */

import { useEffect, useRef, useState } from "react";
import { UploadCloudIcon, FileTextIcon, XIcon } from "lucide-react";
import { formDialogStyles as form } from "@xpredict/ui";

import type { TechnoCommercialDocument } from "../api/technoCommercial";
import { useTechnoCommercialChoices } from "../hooks/useTechnoCommercial";
import { CustomerFormDialog } from "./CustomerFormDialog";
import { QUOTE_STATUS_LABEL } from "./salesWords";
import styles from "./TechnoCommercialDialog.module.css";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import { formatDate } from "../../../../shared/format/date";
import { useAccess } from "../../../../shell/access";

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

/** What a search box holds: the words in it, and the record picked (null: only typed). */
interface Pick {
  id: string | null;
  text: string;
}
const NOTHING: Pick = { id: null, text: "" };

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

  const { data: choices } = useTechnoCommercialChoices();
  const canAddCustomer = useAccess().can("dms.customer.create");
  const [newCustomerName, setNewCustomerName] = useState<string | null>(null);

  // The document's owner (2026-12-09): the uploader unless changed here.
  const owner = useOwnerPick("sales", initialData?.owner, initialData?.territory_id);
  const resetOwner = owner.setValue;

  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [customer, setCustomer] = useState<Pick>(NOTHING);
  const [quotation, setQuotation] = useState<Pick>(NOTHING);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  // Each under its own field, so it is seen where the problem is (the body scrolls).
  const [fieldErrors, setFieldErrors] = useState<{
    file?: string;
    title?: string;
    customer?: string;
    quotation?: string;
  }>({});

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
    setCustomer(savedCustomer(initialData));
    setQuotation(savedQuotation(initialData));
    setSelectedFile(null);
    setFieldErrors({});
    resetOwner("");
  }, [open, initialData, resetOwner]);

  const chooseFile = (file: File | undefined) => {
    if (!file) return;
    setSelectedFile(file);
    if (!title) setTitle(titleFromFile(file));
    // A file chosen answers "choose a file", and gives a title if there was none.
    setFieldErrors((current) => ({ ...current, file: undefined, title: undefined }));
  };

  // Only the picked customer's quotations; everybody's until one is picked.
  const quotations = (choices?.quotations ?? []).filter(
    (q) => !customer.id || q.customer_id === customer.id,
  );

  const forCustomer = (picked: Pick) => {
    setCustomer(picked);
    setFieldErrors((current) => ({ ...current, customer: undefined, quotation: undefined }));
    if (picked.id && picked.id === customer.id) return;
    // Another customer: the quotation was the old one's. Exactly one of theirs is filled in.
    const theirs = picked.id
      ? (choices?.quotations ?? []).filter((q) => q.customer_id === picked.id)
      : [];
    const only = theirs.length === 1 ? theirs[0] : undefined;
    setQuotation(only ? { id: only.id, text: only.quote_no } : NOTHING);
  };

  const quotationHint = () => {
    if (!customer.id) return "Optional. Picking one fills in its customer.";
    if (!choices) return "Loading this customer's quotations…";
    if (quotations.length === 0)
      return "This customer has no quotation, so the document stays on the customer.";
    const many =
      quotations.length === 1
        ? "1 quotation. Pick it"
        : `${String(quotations.length)} quotations. Pick one (type to search)`;
    return `This customer has ${many}, or leave this empty to keep the document on the customer.`;
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const customerChanged = !same(customer, savedCustomer(initialData));
    const quotationChanged = !same(quotation, savedQuotation(initialData));
    const errors = {
      file: !initialData && !selectedFile ? "Please choose a file to upload." : undefined,
      title: !title.trim() ? "Document title is required." : undefined,
      // Typed but not picked links to nothing -- unless it was saved that way before.
      customer:
        customerChanged && customer.text.trim() && !customer.id
          ? "Pick a customer from the list, or clear this."
          : undefined,
      quotation:
        quotationChanged && quotation.text.trim() && !quotation.id
          ? "Pick a quotation from the list, or clear this."
          : undefined,
    };
    setFieldErrors(errors);
    if (Object.values(errors).some(Boolean)) return;

    const formData = new FormData();
    formData.append("title", title.trim());
    formData.append("notes", notes.trim());
    // Left as it was, it is not sent: the server keeps it. Empty: taken off.
    if (customerChanged) formData.append("customer", customer.id ?? "");
    if (quotationChanged) formData.append("quotation", quotation.id ?? "");
    if (selectedFile) formData.append("file", selectedFile);
    if (owner.value) formData.append("owner_user_id", owner.value);

    onSubmit(formData);
  };

  return (
    <>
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
              For a customer, one of their quotations, or general.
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
              <label className={form.label} htmlFor="tc-customer">
                Customer
              </label>
              <SearchPicker
                inputId="tc-customer"
                items={choices?.customers}
                value={customer.text}
                selectedId={customer.id}
                onType={(text) => forCustomer({ id: null, text })}
                onPick={(c) => forCustomer({ id: c.id, text: c.name })}
                onAddNew={canAddCustomer ? setNewCustomerName : undefined}
                meta={(c) => c.detail}
                noun={{ one: "customer", many: "customers" }}
                emptyHint="Leave empty for a general document."
              />
              {fieldErrors.customer && (
                <p className={form.error} role="alert">
                  {fieldErrors.customer}
                </p>
              )}
            </div>

            <div className={form.field}>
              <label className={form.label} htmlFor="tc-quotation">
                Quotation (optional)
              </label>
              <SearchPicker
                inputId="tc-quotation"
                items={quotations.map((q) => ({ ...q, name: q.quote_no }))}
                value={quotation.text}
                selectedId={quotation.id}
                onType={(text) => {
                  setQuotation({ id: null, text });
                  setFieldErrors((current) => ({ ...current, quotation: undefined }));
                }}
                onPick={(q) => {
                  setQuotation({ id: q.id, text: q.quote_no });
                  setCustomer({ id: q.customer_id, text: q.customer_name });
                  setFieldErrors((current) => ({
                    ...current,
                    customer: undefined,
                    quotation: undefined,
                  }));
                }}
                meta={(q) =>
                  [
                    q.title,
                    customer.id ? "" : q.customer_name,
                    QUOTE_STATUS_LABEL[q.status],
                    formatDate(q.created_at),
                  ]
                    .filter(Boolean)
                    .join(" · ")
                }
                searchText={(q) => `${q.title} ${q.customer_name}`}
                noun={{ one: "quotation", many: "quotations" }}
                emptyHint={quotationHint()}
              />
              {fieldErrors.quotation && (
                <p className={form.error} role="alert">
                  {fieldErrors.quotation}
                </p>
              )}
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
      <CustomerFormDialog
        initialName={newCustomerName}
        onClose={() => setNewCustomerName(null)}
        onSaved={(saved) => {
          setNewCustomerName(null);
          forCustomer({ id: saved.id, text: saved.name });
        }}
      />
    </>
  );
}

function savedCustomer(doc: TechnoCommercialDocument | null | undefined): Pick {
  return { id: doc?.customer ?? null, text: doc?.customer_name ?? "" };
}

function savedQuotation(doc: TechnoCommercialDocument | null | undefined): Pick {
  return { id: doc?.quotation ?? null, text: doc?.quote_number ?? "" };
}

function same(a: Pick, b: Pick): boolean {
  return a.id === b.id && a.text.trim() === b.text.trim();
}
