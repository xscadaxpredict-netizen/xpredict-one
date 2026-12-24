/**
 * A SEARCHABLE PICKER (the owner, 2026-12-01: "the company name is not
 * searchable", "items should be searchable"): type to filter, arrow keys or the
 * mouse to pick. The look and keyboard of the enquiry's CustomerPicker, made
 * general -- the invoice's customer, and the item on a quote's or invoice's line.
 *
 * Controlled text: `value` is what the box shows, `onType` gets every
 * keystroke, `onPick` the option chosen. Whether typed text that matches
 * nothing is allowed (a new customer) is the caller's to say, via `hint`.
 */

import { useId, useMemo, useState } from "react";
import styles from "./CustomerPicker.module.css";

export interface SearchOption {
  id: string;
  label: string;
  /** A second, quieter line: a code, a phone, "Contact of Acme". */
  meta?: string;
  /** Extra words that match a search but are not shown (e.g. an item code). */
  keywords?: string;
}

interface SearchSelectProps {
  id?: string;
  "aria-label"?: string;
  options: SearchOption[];
  value: string;
  onType: (text: string) => void;
  onPick: (option: SearchOption) => void;
  placeholder?: string;
  /** Shown under the box (e.g. "New customer: linked to nothing"). */
  hint?: React.ReactNode;
  emptyText?: string;
  disabled?: boolean;
  /** Leaving the box (e.g. put the picked item's name back). */
  onLeave?: () => void;
  /**
   * "+ Add new …" at the foot of the list, for the text typed (the owner,
   * 2026-12-01: "when searching give add new item, open the New Item dialog").
   */
  addNew?: { label: (text: string) => string; onAdd: (text: string) => void };
}

const MAX_SHOWN = 30;
const norm = (s: string) => s.trim().toLowerCase();

export function SearchSelect({
  id,
  "aria-label": ariaLabel,
  options,
  value,
  onType,
  onPick,
  placeholder = "Search…",
  hint,
  emptyText = "No match.",
  disabled = false,
  onLeave,
  addNew,
}: SearchSelectProps) {
  const listId = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  // Until the person types, the whole list shows (the box may hold a picked name).
  const [searching, setSearching] = useState(false);

  const query = searching ? norm(value) : "";
  const matches = useMemo(
    () =>
      (query
        ? options.filter((o) =>
            norm(`${o.label} ${o.meta ?? ""} ${o.keywords ?? ""}`).includes(query),
          )
        : options
      ).slice(0, MAX_SHOWN),
    [options, query],
  );

  // "+ Add new" is offered for anything typed that is not exactly an option.
  const typed = searching ? value.trim() : "";
  const showNew =
    Boolean(addNew) && typed !== "" && !options.some((o) => norm(o.label) === norm(typed));
  const count = matches.length + (showNew ? 1 : 0);

  const choose = (index: number) => {
    const picked = matches[index];
    if (picked) onPick(picked);
    else if (showNew && index === matches.length) addNew?.onAdd(typed);
    setOpen(false);
    setSearching(false);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((i) => (count ? (i + 1) % count : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (count ? (i - 1 + count) % count : 0));
    } else if (e.key === "Enter" && open && count > 0) {
      e.preventDefault(); // choosing, not submitting the form
      choose(active);
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      e.stopPropagation();
      setOpen(false);
    }
  };

  return (
    <div className={styles.wrap}>
      <div className={styles.inputRow}>
        <input
          id={id}
          aria-label={ariaLabel}
          type="text"
          autoComplete="off"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          className={styles.input}
          placeholder={placeholder}
          value={value}
          disabled={disabled}
          onFocus={() => setOpen(!disabled)}
          onBlur={() => {
            setOpen(false);
            setSearching(false);
            onLeave?.();
          }}
          onChange={(e) => {
            onType(e.target.value);
            setSearching(true);
            setActive(0);
            setOpen(true);
          }}
          onKeyDown={onKeyDown}
        />
        <button
          type="button"
          tabIndex={-1}
          aria-label={`Show ${ariaLabel ?? "options"}`}
          className={styles.toggle}
          disabled={disabled}
          onMouseDown={(e) => {
            e.preventDefault();
            setOpen((o) => !o);
          }}
        >
          ▾
        </button>
      </div>

      {open && (
        <ul id={listId} role="listbox" className={styles.list}>
          {matches.map((option, i) => (
            <li
              key={option.id}
              role="option"
              aria-selected={i === active}
              className={`${styles.option} ${i === active ? styles.active : ""}`}
              onMouseDown={(e) => {
                e.preventDefault(); // keep focus, so blur doesn't close it first
                choose(i);
              }}
              onMouseEnter={() => setActive(i)}
            >
              <span className={styles.name}>{option.label}</span>
              {option.meta && <span className={styles.meta}>{option.meta}</span>}
            </li>
          ))}
          {showNew && addNew && (
            <li
              role="option"
              aria-selected={active === matches.length}
              className={`${styles.option} ${styles.addNew} ${active === matches.length ? styles.active : ""}`}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(matches.length);
              }}
              onMouseEnter={() => setActive(matches.length)}
            >
              {addNew.label(typed)}
            </li>
          )}
          {count === 0 && <li className={styles.empty}>{emptyText}</li>}
        </ul>
      )}

      {hint}
    </div>
  );
}

/**
 * THE ITEM ON A LINE, searchable (quote and invoice): by code or name. The box
 * shows the picked item; typing searches; picking hands the item's id back.
 * With `onAddNew`, a name that is no item's is offered as "+ Add new item",
 * which the caller answers with the New Item dialog (2026-12-01).
 */
export function ItemSearch({
  items,
  selectedId,
  onPick,
  onAddNew,
  "aria-label": ariaLabel,
}: {
  items: { id: string; name: string; item_code?: string | null }[] | undefined;
  selectedId: string | null | undefined;
  onPick: (id: string) => void;
  onAddNew?: (name: string) => void;
  "aria-label"?: string;
}) {
  const picked = items?.find((p) => p.id === selectedId);
  const label = (p: { name: string; item_code?: string | null }) =>
    p.item_code ? `${p.item_code} · ${p.name}` : p.name;
  const [text, setText] = useState<string | null>(null);
  const options = useMemo(
    () => (items ?? []).map((p) => ({ id: p.id, label: label(p) })),
    [items],
  );
  return (
    <SearchSelect
      aria-label={ariaLabel}
      options={options}
      value={text ?? (picked ? label(picked) : "")}
      onType={setText}
      onPick={(option) => {
        setText(null);
        onPick(option.id);
      }}
      onLeave={() => setText(null)}
      addNew={
        onAddNew
          ? {
              label: (name) => `+ Add new item “${name}”`,
              onAdd: (name) => {
                setText(null);
                onAddNew(name);
              },
            }
          : undefined
      }
      placeholder="Search items by code or name…"
      emptyText={items?.length ? "No item matches." : "No items yet."}
    />
  );
}
