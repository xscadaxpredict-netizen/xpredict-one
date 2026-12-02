/**
 * NEW ITEM, IN A DIALOG (the owner, 2026-12-01): from a quote's or an
 * invoice's line -- "+ Add new item" in its search opens the same New Item
 * form as DMS -> Items -> New Item, over the page, so nothing typed there is
 * lost. Saved, the item comes back to the line (`onSaved`) and is in Items.
 */

import { useEffect, useRef } from "react";

import type { Item } from "./api/items";
import { ItemForm } from "./ItemFormScreen";

export function NewItemDialog({
  initialName,
  onClose,
  onSaved,
}: {
  initialName: string;
  onClose: () => void;
  onSaved: (saved: Item) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-label="New Item"
      onClose={onClose}
      style={{
        width: "min(960px, 95vw)",
        maxHeight: "92vh",
        padding: 0,
        border: "none",
        borderRadius: "var(--radius-lg, 12px)",
        overflow: "auto",
      }}
    >
      <ItemForm existing={undefined} initialName={initialName} onCancel={onClose} onSaved={onSaved} />
    </dialog>
  );
}
