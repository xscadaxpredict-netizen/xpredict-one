/**
 * A search-and-pick field (the owner, 2026-11-27; made generic 2026-11-30 for
 * the enquiry's Company AND Contact). Typing only searches; the list opens on
 * focus; a name nobody has is offered as "+ Add new <noun> “…”", which hands the
 * typed name to `onAddNew` (the page opens New Customer with it).
 * Without `onAddNew` -- the person may not add one -- nothing is offered.
 *
 * Replaces a native <datalist>, which showed no arrow, appeared only while
 * typing, and gave no sign whether the name was new or existing. The line under
 * the field says which it is.
 */

import { useId, useMemo, useState } from "react";
import styles from "./CustomerPicker.module.css";

export interface PickerItem {
  id: string;
  name: string;
}

interface SearchPickerProps<T extends PickerItem> {
  items: T[] | undefined;
  value: string;
  selectedId: string | null;
  onType: (text: string) => void;
  onPick: (item: T) => void;
  /** "+ Add new …": called with the typed name. Leave out to offer nothing. */
  onAddNew?: (name: string) => void;
  /** The grey line under each option's name. */
  meta: (item: T) => string;
  /** What else typing searches besides the name (a phone, a company). */
  searchText?: (item: T) => string;
  /** "company" / "companies", "contact" / "contacts". */
  noun: { one: string; many: string };
  inputId: string;
  /** The line under an empty field (nothing typed, nothing picked). */
  emptyHint?: string;
  /** Read only (a won enquiry keeps its company). */
  disabled?: boolean;
  /** The field's name when no visible label points at it (a quote line's item). */
  ariaLabel?: string;
}

const MAX_SHOWN = 8;
const norm = (s: string) => s.trim().toLowerCase();

export function SearchPicker<T extends PickerItem>({
  items,
  value,
  selectedId,
  onType,
  onPick,
  onAddNew,
  meta,
  searchText,
  noun,
  inputId,
  emptyHint,
  disabled = false,
  ariaLabel,
}: SearchPickerProps<T>) {
  const listId = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);

  const all = items ?? [];
  const query = norm(value);
  const matches = useMemo(
    () =>
      (query
        ? all.filter((item) => norm(`${item.name} ${searchText?.(item) ?? ""}`).includes(query))
        : all
      ).slice(0, MAX_SHOWN),
    [all, query, searchText],
  );
  const exact = all.some((item) => norm(item.name) === query);
  const showNew = Boolean(onAddNew) && query.length > 0 && !exact;
  // Options in display order: existing matches, then "add new".
  const count = matches.length + (showNew ? 1 : 0);

  const choose = (index: number) => {
    const picked = matches[index];
    if (picked) onPick(picked);
    else if (showNew && index === matches.length) onAddNew?.(value.trim());
    setOpen(false);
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
      e.preventDefault(); // don't submit the form while choosing
      choose(active);
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      e.stopPropagation(); // close the list, not the whole dialog
      setOpen(false);
    }
  };

  const capital = noun.one.charAt(0).toUpperCase() + noun.one.slice(1);
  // "an item", "a company" (the asset form's item picker, 2026-12-01).
  const article = /^[aeiou]/i.test(noun.one) ? "an" : "a";

  return (
    <div className={styles.wrap}>
      <div className={styles.inputRow}>
        <input
          id={inputId}
          type="text"
          autoComplete="off"
          aria-label={ariaLabel}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          className={styles.input}
          placeholder={
            all.length
              ? `Search and pick ${article} ${noun.one}`
              : onAddNew
                ? `No ${noun.many} yet: type a name to add one`
                : `No ${noun.many} to pick`
          }
          value={value}
          disabled={disabled}
          onFocus={() => setOpen(!disabled)}
          onBlur={() => setOpen(false)}
          onChange={(e) => {
            onType(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onKeyDown={onKeyDown}
        />
        <button
          type="button"
          tabIndex={-1}
          aria-label={`Show ${noun.many}`}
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
          {matches.map((item, i) => (
            <li
              key={item.id}
              role="option"
              aria-selected={i === active}
              className={`${styles.option} ${i === active ? styles.active : ""}`}
              onMouseDown={(e) => {
                e.preventDefault(); // keep focus so blur doesn't close first
                choose(i);
              }}
              onMouseEnter={() => setActive(i)}
            >
              <span className={styles.name}>{item.name}</span>
              <span className={styles.meta}>{meta(item)}</span>
            </li>
          ))}
          {showNew && (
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
              + Add new {noun.one} “{value.trim()}”
            </li>
          )}
          {count === 0 && (
            <li className={styles.empty}>
              {all.length
                ? `No ${noun.one} matches.`
                : onAddNew
                  ? `No ${noun.many} yet. Type a name to add the first one.`
                  : `No ${noun.many} yet.`}
            </li>
          )}
        </ul>
      )}

      {!disabled &&
        (query.length > 0 ? (
          selectedId ? (
            <div className={styles.existing}>✓ {capital} picked</div>
          ) : (
            <div className={styles.isNew}>
              {onAddNew
                ? `Pick ${article} ${noun.one} from the list, or add a new one.`
                : `Pick ${article} ${noun.one} from the list.`}
            </div>
          )
        ) : (
          emptyHint && <div className={styles.isNew}>{emptyHint}</div>
        ))}
    </div>
  );
}
