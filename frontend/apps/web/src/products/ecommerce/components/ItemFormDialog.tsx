import { useEffect, useRef } from "react";

import type { Item } from "../../dms/items/api/items";
import { ItemForm } from "../../dms/items/ItemForm";

interface ItemFormDialogProps {
  existing?: Item;
  onClose: () => void;
  onSaved: (saved: Item) => void;
}

export function ItemFormDialog({ existing, onClose, onSaved }: ItemFormDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-label={existing ? "Edit Item" : "New Item"}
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
      <ItemForm
        existing={existing}
        initialName=""
        variant="dialog"
        onCancel={onClose}
        onSaved={onSaved}
      />
    </dialog>
  );
}
