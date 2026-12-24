/**
 * PROOF OF PAYMENT (the owner, 2026-12-15): a UTR receipt, a cheque scan, a
 * bill photo -- PDFs and images, up to 10 MB each. Chosen on the form, listed
 * on the record's panel, and added later there (Upload proof) until it is void.
 */

import { useRef, useState } from "react";

import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { ProofFile } from "../api/types";

export const PROOF_ACCEPT = "application/pdf,image/*";
const MAX_BYTES = 10 * 1024 * 1024;

/** The files a person picked, or why one of them cannot go. */
export function checkProofs(files: File[]): string {
  for (const file of files) {
    if (file.size > MAX_BYTES) return `${file.name} is larger than 10 MB.`;
    if (!(file.type === "application/pdf" || file.type.startsWith("image/"))) {
      return `${file.name}: attach a PDF or an image.`;
    }
  }
  return "";
}

/** The form's file field: the files chosen, each removable. */
export function ProofPicker({
  id,
  files,
  onChange,
  inputClassName,
  labelClassName,
  fieldClassName,
}: {
  id: string;
  files: File[];
  onChange: (files: File[]) => void;
  inputClassName?: string;
  labelClassName?: string;
  fieldClassName?: string;
}) {
  return (
    <div className={fieldClassName}>
      <label className={labelClassName} htmlFor={id}>
        Proof of payment (UTR receipt, cheque, bill)
      </label>
      <input
        id={id}
        type="file"
        multiple
        accept={PROOF_ACCEPT}
        className={inputClassName}
        onChange={(e) => {
          onChange([...files, ...Array.from(e.target.files ?? [])]);
          e.target.value = "";
        }}
      />
      {files.length > 0 && (
        <ul style={{ margin: "var(--space-1) 0 0", paddingLeft: 16, fontSize: "var(--text-sm)" }}>
          {files.map((file, index) => (
            <li key={`${file.name}-${String(index)}`}>
              {file.name}{" "}
              <button
                type="button"
                aria-label={`Remove ${file.name}`}
                onClick={() => onChange(files.filter((_, i) => i !== index))}
                style={{ border: 0, background: "none", color: "var(--color-danger-700)", cursor: "pointer" }}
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

/** The panel's list of proof files, with Upload proof while it may take more. */
export function ProofList({
  files,
  canAdd,
  onAdd,
  pending,
}: {
  files: ProofFile[] | undefined;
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
            accept={PROOF_ACCEPT}
            aria-label="Upload proof"
            onChange={(e) => {
              const chosen = Array.from(e.target.files ?? []);
              e.target.value = "";
              if (chosen.length === 0) return;
              const problem = checkProofs(chosen);
              setError(problem);
              if (!problem) {
                onAdd(chosen, {
                  onError: (err) => setError(apiErrorMessage(err, "The proof was not attached.")),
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
              borderRadius: "var(--radius-sm)",
              padding: "2px var(--space-2)",
              cursor: "pointer",
              fontSize: "var(--text-sm)",
            }}
          >
            {pending ? "Uploading…" : "Upload proof"}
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
