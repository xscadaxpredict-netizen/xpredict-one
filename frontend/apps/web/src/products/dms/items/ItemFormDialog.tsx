/**
 * NEW ITEM AS A DIALOG (the owner, 2026-12-02): "+ Add new item" on a quote
 * line opens the New Item form over the quote instead of leaving it. The same
 * form as DMS -> Items' own page (`ItemForm`), in the dialog frame. Saving
 * hands the new item back to the caller, which puts it on the line.
 */

import { useEffect, useRef } from "react";
import { formDialogStyles as dialogStyles } from "@xpredict/ui";

import type { Item } from "./api/items";
import { ItemForm } from "./ItemForm";
import styles from "./Items.module.css";

interface ItemFormDialogProps {
  /** Open with this name filled in (what was typed on the line); null: closed. */
  initialName: string | null;
  onClose: () => void;
  onSaved: (saved: Item) => void;
}

export function ItemFormDialog({ initialName, onClose, onSaved }: ItemFormDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const open = initialName !== null;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={`${dialogStyles.dialog} ${styles.dialogFrame}`}
      aria-label="New Item"
      onClose={onClose}
    >
      {/* A fresh form each opening, never one carried over. */}
      {open && (
        <ItemForm
          key={initialName}
          variant="dialog"
          existing={undefined}
          initialName={initialName}
          onCancel={onClose}
          onSaved={onSaved}
        />
      )}
    </dialog>
  );
}
