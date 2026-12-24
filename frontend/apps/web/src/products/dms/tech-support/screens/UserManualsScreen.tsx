import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { ConfirmDialog, ListFilter, listPageStyles as listStyles } from "@xpredict/ui";

import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useDmsPermissions } from "../../shared/hooks/useDmsPermissions";
import { useTechSupport } from "../api/techSupport";
import type { UserManual } from "../api/types";
import { ManualList } from "../components/ManualList";
import { UploadManualDialog } from "../components/UploadManualDialog";

export function UserManualsScreen() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const { manuals, uploadManual, deleteManual } = useTechSupport(orgSlug!);
  const { canUploadManual, canDeleteManual } = useDmsPermissions();
  const query = usePageSearch((state) => state.query);
  const [category, setCategory] = useState("all");
  const [editing, setEditing] = useState<UserManual | "new" | null>(null);
  const [form, setForm] = useState<Record<string, unknown>>({});
  const [deleting, setDeleting] = useState<UserManual | null>(null);

  const categories = useMemo(() => {
    const uniq = Array.from(new Set(manuals.map((m) => m.category).filter(Boolean)));
    return [
      { value: "all", label: "All manuals" },
      ...uniq.map((c) => ({ value: c, label: c })),
    ];
  }, [manuals]);

  const q = query.trim().toLowerCase();
  const shown = manuals.filter((m) => {
    if (category !== "all" && m.category !== category) return false;
    if (!q) return true;
    return [m.title, m.category, m.description, m.file_name].some((p) =>
      p?.toLowerCase().includes(q),
    );
  });

  const openDialog = (item: UserManual | "new") => {
    setForm(item === "new" ? {} : { ...item });
    setEditing(item);
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const data = new FormData();
    for (const [key, value] of Object.entries(form)) {
      if (
        key !== "file" &&
        (typeof value === "string" || typeof value === "number" || typeof value === "boolean")
      ) {
        data.append(key, String(value));
      }
    }
    const files = form.file as FileList | string | undefined;
    const chosen = files && typeof files !== "string" ? files[0] : undefined;
    if (chosen) {
      data.append("file", chosen);
    } else if (editing === "new") {
      window.alert("Please select a file to upload.");
      return;
    }
    uploadManual(data);
    setEditing(null);
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>User Manuals</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="manuals-filter"
          value={category}
          options={categories}
          onChange={setCategory}
        />
        <span className={listStyles.count} aria-live="polite">
          {shown.length === 1 ? "1 manual" : `${String(shown.length)} manuals`}
        </span>
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canUploadManual ? undefined : "true"}
          title={canUploadManual ? undefined : "You do not have permission to upload manuals"}
          onClick={() => canUploadManual && openDialog("new")}
        >
          <PlusIcon size={15} />
          Upload Manual
        </button>
      </div>

      {shown.length === 0 ? (
        <div className={listStyles.empty}>
          <h2>{query ? "No matching manuals" : "No user manuals yet"}</h2>
          <p>
            {query
              ? `Nothing matched "${query}".`
              : "Technical documents, installation guides, and service manuals will appear here."}
          </p>
        </div>
      ) : (
        <ManualList
          manuals={shown}
          onEdit={canUploadManual ? (manual) => openDialog(manual) : undefined}
          onDelete={
            canDeleteManual
              ? (id) => {
                  const match = manuals.find((m) => m.id === id) ?? null;
                  setDeleting(match);
                }
              : undefined
          }
        />
      )}

      <UploadManualDialog
        isOpen={editing !== null}
        isEditing={editing !== null && editing !== "new"}
        form={form}
        onFormChange={(updates: Record<string, unknown>) =>
          setForm((prev) => ({ ...prev, ...updates }))
        }
        onSubmit={handleSubmit}
        onClose={() => setEditing(null)}
      />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete manual"
        message={`Delete “${deleting?.title ?? ""}”? It will no longer be available in Help.`}
        intent="danger"
        confirmLabel="Delete"
        onConfirm={() => {
          if (deleting) deleteManual(deleting.id);
          setDeleting(null);
        }}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
