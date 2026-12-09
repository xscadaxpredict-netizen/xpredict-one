import { useEffect, useRef } from "react";
import { formDialogStyles as dialogStyles } from "@xpredict/ui";

import type { Vendor } from "../api/types";
import { VendorForm } from "./VendorForm";
import styles from "../../sales/screens/CustomerForm.module.css";

interface VendorFormDialogProps {
  initialName: string | null;
  onClose: () => void;
  onSaved: (saved: Vendor) => void;
}

export function VendorFormDialog({ initialName, onClose, onSaved }: VendorFormDialogProps) {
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
      aria-label="New Vendor"
      onClose={onClose}
    >
      {open && (
        <VendorForm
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
