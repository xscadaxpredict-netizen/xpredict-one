/**
 * PICK SEVERAL, ZOHO'S WAY (the owner, 2026-12-03; first for an appointment's
 * services): one box holding the picked items as chips, each with ×, and a
 * search typed into the same box. Focusing it opens the list underneath, which
 * STAYS OPEN while you pick: a picked item shows ✓ and picking it again takes
 * it off; an item that cannot be picked is greyed and says why (`unavailable`).
 *
 * Keys: ↑ / ↓ move, Enter picks or unpicks, Backspace in an empty search takes
 * the last chip off, Escape closes the list (not the dialog around it).
 */

import { useId, useMemo, useRef, useState } from "react";
import type { PickerItem } from "./SearchPicker";
import styles from "./MultiPicker.module.css";

interface MultiPickerProps<T extends PickerItem> {
  items: T[] | undefined;
  /** The ids picked, in the order they were picked. */
  selectedIds: string[];
  onChange: (ids: string[]) => void;
  /** The grey line under each option's name. */
  meta?: (item: T) => string;
  /** Why an item cannot be picked ("On SA/…"); undefined when it can. */
  unavailable?: (item: T) => string | undefined;
  /** "service" / "services". */
  noun: { one: string; many: string };
  inputId: string;
  disabled?: boolean;
  /** The line under the box when nothing is picked. */
  emptyHint?: string;
  invalid?: boolean;
  describedBy?: string;
}

const norm = (s: string) => s.trim().toLowerCase();

export function MultiPicker<T extends PickerItem>({
  items,
  selectedIds,
  onChange,
  meta,
  unavailable,
  noun,
  inputId,
  disabled = false,
  emptyHint,
  invalid,
  describedBy,
}: MultiPickerProps<T>) {
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  const all = items ?? [];
  const byId = new Map(all.map((item) => [item.id, item]));
  const picked = selectedIds.map((id) => byId.get(id)).filter((item): item is T => Boolean(item));
  const matches = useMemo(
    () => (query ? all.filter((item) => norm(item.name).includes(norm(query))) : all),
    [all, query],
  );

  const toggle = (item: T) => {
    if (unavailable?.(item)) return;
    onChange(
      selectedIds.includes(item.id)
        ? selectedIds.filter((id) => id !== item.id)
        : [...selectedIds, item.id],
    );
    setQuery("");
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((i) => (matches.length ? (i + 1) % matches.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (matches.length ? (i - 1 + matches.length) % matches.length : 0));
    } else if (e.key === "Enter" && open && matches[active]) {
      e.preventDefault(); // don't submit the form while picking
      toggle(matches[active]);
    } else if (e.key === "Backspace" && !query && selectedIds.length) {
      onChange(selectedIds.slice(0, -1));
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      e.stopPropagation(); // close the list, not the whole dialog
      setOpen(false);
    }
  };

  return (
    <div className={styles.wrap}>
      <div
        className={styles.box}
        data-disabled={disabled || undefined}
        data-invalid={invalid || undefined}
        // A click anywhere in the box goes to the search.
        onMouseDown={(e) => {
          if (disabled || e.target === inputRef.current) return;
          e.preventDefault();
          inputRef.current?.focus();
          setOpen(true);
        }}
      >
        {picked.map((item) => (
          <span key={item.id} className={styles.chip}>
            {item.name}
            {!disabled && (
              <button
                type="button"
                className={styles.chipRemove}
                aria-label={`Remove ${item.name}`}
                onMouseDown={(e) => e.stopPropagation()}
                onClick={() => onChange(selectedIds.filter((id) => id !== item.id))}
              >
                ×
              </button>
            )}
          </span>
        ))}
        <input
          ref={inputRef}
          id={inputId}
          type="text"
          autoComplete="off"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-invalid={invalid || undefined}
          aria-describedby={describedBy}
          className={styles.search}
          placeholder={
            picked.length
              ? ""
              : all.length
                ? `Pick ${noun.many}`
                : `No ${noun.many} to pick`
          }
          value={query}
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onKeyDown={onKeyDown}
        />
        <span className={styles.caret} aria-hidden="true">
          ▾
        </span>
      </div>

      {open && !disabled && (
        <ul id={listId} role="listbox" aria-multiselectable="true" className={styles.list}>
          {matches.map((item, i) => {
            const isPicked = selectedIds.includes(item.id);
            const why = unavailable?.(item);
            return (
              <li
                key={item.id}
                role="option"
                aria-selected={isPicked}
                aria-disabled={why ? true : undefined}
                className={styles.option}
                data-active={i === active || undefined}
                data-unavailable={why ? true : undefined}
                onMouseDown={(e) => {
                  e.preventDefault(); // keep focus so the list stays open
                  toggle(item);
                }}
                onMouseEnter={() => setActive(i)}
              >
                <span className={styles.tick} aria-hidden="true">
                  {isPicked ? "✓" : ""}
                </span>
                <span className={styles.text}>
                  <span className={styles.name}>{item.name}</span>
                  {(why || meta?.(item)) && (
                    <span className={styles.meta}>
                      {[meta?.(item), why].filter(Boolean).join(" · ")}
                    </span>
                  )}
                </span>
              </li>
            );
          })}
          {matches.length === 0 && (
            <li className={styles.empty}>
              {all.length ? `No ${noun.one} matches.` : `No ${noun.many} yet.`}
            </li>
          )}
        </ul>
      )}

      {picked.length === 0 && emptyHint && (
        <div className={styles.hint}>{emptyHint}</div>
      )}
    </div>
  );
}
