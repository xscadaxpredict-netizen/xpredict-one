/**
 * NEW CUSTOMER AS A DIALOG (the owner, 2026-12-02): "+ Add new customer" in a
 * picker -- the enquiry form's, the quote form's -- opens the New Customer form
 * over the page instead of leaving it, so nothing typed there is lost (Q111).
 * The same form as the Customers list's own page (`CustomerForm`), in the
 * dialog frame. Saving hands the new customer back to the caller, which picks it.
 */

import { useEffect, useRef } from "react";
import { formDialogStyles as dialogStyles } from "@xpredict/ui";

import type { CustomerRecord } from "../api/customers";
import { CustomerForm } from "./CustomerForm";
import styles from "../screens/CustomerForm.module.css";

interface CustomerFormDialogProps {
  /** Open with this display name filled in (what was typed in the picker); null: closed. */
  initialName: string | null;
  onClose: () => void;
  onSaved: (saved: CustomerRecord) => void;
}

export function CustomerFormDialog({ initialName, onClose, onSaved }: CustomerFormDialogProps) {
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
      aria-label="New Customer"
      onClose={onClose}
    >
      {/* A fresh form each opening, never one carried over. */}
      {open && (
        <CustomerForm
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
