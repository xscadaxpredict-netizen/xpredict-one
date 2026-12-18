/**
 * AN ORDERED LIST OF CLAUSES, edited (2026-12-07): one text box per clause,
 * numbered, with Move up / Move down / Remove, and "+ Add clause". Used by New
 * / Edit AMC Type and by the AMC plan form (the plan's own copy of its type's
 * clauses). Blank clauses are dropped by the server.
 */

import { formPageStyles as page } from "@xpredict/ui";

import styles from "./Clauses.module.css";

interface ClausesEditorProps {
  clauses: string[];
  onChange: (clauses: string[]) => void;
  /** Prefix for the boxes' ids. */
  idPrefix: string;
  /** The line under an empty list. */
  emptyHint: string;
  disabled?: boolean;
}

export function ClausesEditor({
  clauses,
  onChange,
  idPrefix,
  emptyHint,
  disabled = false,
}: ClausesEditorProps) {
  const move = (from: number, to: number) => {
    const next = [...clauses];
    const [taken] = next.splice(from, 1);
    next.splice(to, 0, taken ?? "");
    onChange(next);
  };

  return (
    <div className={styles.editor}>
      {clauses.length === 0 && <p className={page.hint}>{emptyHint}</p>}
      <ol className={styles.list}>
        {clauses.map((text, index) => (
          <li key={`${idPrefix}-${String(index)}`} className={styles.row}>
            <span className={styles.number} aria-hidden="true">
              {index + 1}.
            </span>
            <textarea
              id={`${idPrefix}-${String(index)}`}
              className={page.textarea}
              rows={2}
              value={text}
              disabled={disabled}
              aria-label={`Clause ${String(index + 1)}`}
              onChange={(event) =>
                onChange(clauses.map((c, i) => (i === index ? event.target.value : c)))
              }
            />
            <div className={styles.actions}>
              <button
                type="button"
                className={styles.iconButton}
                aria-label={`Move clause ${String(index + 1)} up`}
                disabled={disabled || index === 0}
                onClick={() => move(index, index - 1)}
              >
                ↑
              </button>
              <button
                type="button"
                className={styles.iconButton}
                aria-label={`Move clause ${String(index + 1)} down`}
                disabled={disabled || index === clauses.length - 1}
                onClick={() => move(index, index + 1)}
              >
                ↓
              </button>
              <button
                type="button"
                className={styles.iconButton}
                aria-label={`Remove clause ${String(index + 1)}`}
                disabled={disabled}
                onClick={() => onChange(clauses.filter((_, i) => i !== index))}
              >
                ✕
              </button>
            </div>
          </li>
        ))}
      </ol>
      <button
        type="button"
        className={styles.add}
        disabled={disabled}
        onClick={() => onChange([...clauses, ""])}
      >
        + Add clause
      </button>
    </div>
  );
}
