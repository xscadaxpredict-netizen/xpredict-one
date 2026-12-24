/**
 * FILES KEPT ON A RECORD (the owner, 2026-12-18): the PO hard copy on a purchase
 * order, the vendor's bill on a bill. PDFs and images, up to 10 MB each. Picked
 * on the form (sent with the save, one request), listed on the record's panel,
 * and added later there with "Attach file".
 */

import { useRef, useState } from "react";

import { apiErrorMessage } from "../api/errorMessage";

/** A file the backend keeps on a record. */
export interface AttachedFile {
  id: string;
  file_name: string;
  file_size: number;
  mime_type: string;
  url: string;
  created_at: string;
}

export const ATTACH_ACCEPT = "application/pdf,image/*";
const MAX_BYTES = 10 * 1024 * 1024;

/** The files a person picked, or why one of them cannot go. */
export function checkAttachments(files: File[]): string {
  for (const file of files) {
    if (file.size > MAX_BYTES) return `${file.name} is larger than 10 MB.`;
    if (!(file.type === "application/pdf" || file.type.startsWith("image/"))) {
      return `${file.name}: attach a PDF or an image.`;
    }
  }
  return "";
}

/**
 * A save's body: JSON when no file goes with it; otherwise a form whose
 * `payload` is that same JSON and whose `attachments` are the files.
 */
export function bodyWithFiles(payload: object, files: File[] | undefined): BodyInit {
  if (!files || files.length === 0) return JSON.stringify(payload);
  const form = new FormData();
  form.append("payload", JSON.stringify(payload));
  for (const file of files) form.append("attachments", file);
  return form;
}

/** Just files, for a record's "Attach file". */
export function filesForm(files: File[]): FormData {
  const form = new FormData();
  for (const file of files) form.append("attachments", file);
  return form;
}

const smallButton = {
  border: 0,
  background: "none",
  color: "var(--color-danger-700)",
  cursor: "pointer",
} as const;

/**
 * The form's file field: the files already kept (removable when `onRemoveKept`
 * is given) and the new ones chosen, each removable before saving.
 */
export function AttachmentPicker({
  id,
  label,
  files,
  onChange,
  kept = [],
  onRemoveKept,
  inputClassName,
  labelClassName,
  fieldClassName,
}: {
  id: string;
  label: string;
  files: File[];
  onChange: (files: File[]) => void;
  kept?: AttachedFile[];
  onRemoveKept?: (id: string) => void;
  inputClassName?: string;
  labelClassName?: string;
  fieldClassName?: string;
}) {
  return (
    <div className={fieldClassName}>
      <label className={labelClassName} htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type="file"
        multiple
        accept={ATTACH_ACCEPT}
        className={inputClassName}
        onChange={(e) => {
          onChange([...files, ...Array.from(e.target.files ?? [])]);
          e.target.value = "";
        }}
      />
      {(kept.length > 0 || files.length > 0) && (
        <ul style={{ margin: "var(--space-1) 0 0", paddingLeft: 16, fontSize: "var(--text-sm)" }}>
          {kept.map((att) => (
            <li key={att.id}>
              <a href={att.url} target="_blank" rel="noreferrer">
                {att.file_name || "Attachment"}
              </a>
              {onRemoveKept && (
                <>
                  {" "}
                  <button
                    type="button"
                    aria-label={`Remove ${att.file_name || "attachment"}`}
                    onClick={() => onRemoveKept(att.id)}
                    style={smallButton}
                  >
                    ×
                  </button>
                </>
              )}
            </li>
          ))}
          {files.map((file, index) => (
            <li key={`${file.name}-${String(index)}`}>
              {file.name}{" "}
              <button
                type="button"
                aria-label={`Remove ${file.name}`}
                onClick={() => onChange(files.filter((_, i) => i !== index))}
                style={smallButton}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <p style={{ margin: "var(--space-1) 0 0", fontSize: "var(--text-xs)", color: "var(--color-text-3)" }}>
        PDF or image, up to 10 MB each.
      </p>
    </div>
  );
}

/** The panel's list of kept files, with "Attach file" while it may take more. */
export function AttachmentList({
  files,
  canAdd,
  onAdd,
  pending,
}: {
  files: AttachedFile[] | undefined;
  canAdd: boolean;
  onAdd: (files: File[], done: { onError: (err: unknown) => void }) => void;
  pending: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState("");
  const list = files ?? [];
  return (
    <div>
      {list.length === 0 ? (
        <span>—</span>
      ) : (
        <ul style={{ margin: 0, paddingLeft: 16 }}>
          {list.map((att) => (
            <li key={att.id}>
              <a href={att.url} target="_blank" rel="noreferrer">
                {att.file_name || "Attachment"}
              </a>
            </li>
          ))}
        </ul>
      )}
      {canAdd && (
        <>
          <input
            ref={input}
            type="file"
            multiple
            hidden
            accept={ATTACH_ACCEPT}
            aria-label="Attach file"
            onChange={(e) => {
              const chosen = Array.from(e.target.files ?? []);
              e.target.value = "";
              if (chosen.length === 0) return;
              const problem = checkAttachments(chosen);
              setError(problem);
              if (!problem) {
                onAdd(chosen, {
                  onError: (err) => setError(apiErrorMessage(err, "The file was not attached.")),
                });
              }
            }}
          />
          <button
            type="button"
            onClick={() => input.current?.click()}
            disabled={pending}
            style={{
              marginTop: "var(--space-2)",
              border: "1px solid var(--color-border)",
              background: "var(--color-surface)",
              color: "inherit",
              borderRadius: "var(--radius-sm)",
              padding: "2px var(--space-2)",
              cursor: "pointer",
              fontSize: "var(--text-sm)",
            }}
          >
            {pending ? "Uploading…" : "Attach file"}
          </button>
        </>
      )}
      {error && (
        <p role="alert" style={{ margin: "var(--space-1) 0 0", color: "var(--color-danger-700)" }}>
          {error}
        </p>
      )}
    </div>
  );
}
