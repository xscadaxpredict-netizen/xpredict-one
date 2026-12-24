/**
 * ADD A DOCUMENT to an AMC type (2026-12-07), a small white dialog: the file,
 * and a title (the file's name unless given). NOTE (Q48, open): an uploaded
 * file can be opened by anybody who has its address.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { AmcTypeRecord } from "./amcTypes";
import { useUploadAmcTypeDocument } from "./useAmcTypes";

interface UploadAmcTypeDocumentDialogProps {
  /** The type to add a document to; null keeps the dialog closed. */
  target: AmcTypeRecord | null;
  onClose: () => void;
}

export function UploadAmcTypeDocumentDialog({ target, onClose }: UploadAmcTypeDocumentDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const upload = useUploadAmcTypeDocument();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (target && !dialog.open) dialog.showModal();
    if (!target && dialog.open) dialog.close();
  }, [target]);

  useEffect(() => {
    setFile(null);
    setTitle("");
    setError("");
  }, [target?.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!target) return;
    if (!file) {
      setError("Choose the file to upload.");
      return;
    }
    setError("");
    upload.mutate(
      { typeId: target.id, file, title },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The document was not uploaded.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="amc-doc-title">
      <div className={styles.header}>
        <h2 id="amc-doc-title" className={styles.title}>
          Add a document to {target?.name}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            Shown on every AMC plan of this type -- e.g. the terms, a brochure, a rate card.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="amc-doc-file">
              File <span aria-hidden="true">*</span>
            </label>
            <input
              id="amc-doc-file"
              type="file"
              className={styles.input}
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          </div>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="amc-doc-name">
              Title
            </label>
            <input
              id="amc-doc-name"
              className={styles.input}
              value={title}
              placeholder="The file's name unless given"
              onChange={(event) => setTitle(event.target.value)}
            />
          </div>
          {error && (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button
            type="button"
            className={styles.btnSecondary}
            onClick={onClose}
            disabled={upload.isPending}
          >
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={upload.isPending}>
            {upload.isPending ? "Uploading…" : "Upload"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
