import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { ConfirmDialog, ListFilter, listPageStyles as listStyles } from "@xpredict/ui";

import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useDmsPermissions } from "../../shared/hooks/useDmsPermissions";
import { useTechSupport } from "../api/techSupport";
import type { MachineVideo } from "../api/types";
import { UploadVideoDialog } from "../components/UploadVideoDialog";
import { VideoList } from "../components/VideoList";

const VIDEO_EXTS = [".mp4", ".webm", ".mov", ".m4v", ".avi", ".mkv"];

export function MachineVideosScreen() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const { videos, uploadVideo, deleteVideo } = useTechSupport(orgSlug!);
  const { canUploadVideo, canDeleteVideo } = useDmsPermissions();
  const query = usePageSearch((state) => state.query);
  const [category, setCategory] = useState("all");
  const [editing, setEditing] = useState<MachineVideo | "new" | null>(null);
  const [form, setForm] = useState<Record<string, unknown>>({});
  const [deleting, setDeleting] = useState<MachineVideo | null>(null);

  const categories = useMemo(() => {
    const uniq = Array.from(new Set(videos.map((v) => v.category).filter(Boolean)));
    return [
      { value: "all", label: "All videos" },
      ...uniq.map((c) => ({ value: c, label: c })),
    ];
  }, [videos]);

  const q = query.trim().toLowerCase();
  const shown = videos.filter((v) => {
    if (category !== "all" && v.category !== category) return false;
    if (!q) return true;
    return [v.title, v.category, v.description, v.file_name].some((p) =>
      p?.toLowerCase().includes(q),
    );
  });

  const openDialog = (item: MachineVideo | "new") => {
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
      const lower = chosen.name.toLowerCase();
      if (!chosen.type.startsWith("video/") && !VIDEO_EXTS.some((ext) => lower.endsWith(ext))) {
        window.alert("Only video files (MP4, WebM, MOV, etc.) are allowed for Machine Videos.");
        return;
      }
      data.append("file", chosen);
    } else if (editing === "new") {
      window.alert("Please select a video file to upload.");
      return;
    }
    uploadVideo(data);
    setEditing(null);
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Machine Videos</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="videos-filter"
          value={category}
          options={categories}
          onChange={setCategory}
        />
        <span className={listStyles.count} aria-live="polite">
          {shown.length === 1 ? "1 video" : `${String(shown.length)} videos`}
        </span>
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canUploadVideo ? undefined : "true"}
          title={canUploadVideo ? undefined : "You do not have permission to upload videos"}
          onClick={() => canUploadVideo && openDialog("new")}
        >
          <PlusIcon size={15} />
          Upload Video
        </button>
      </div>

      {shown.length === 0 ? (
        <div className={listStyles.empty}>
          <h2>{query ? "No matching videos" : "No machine videos yet"}</h2>
          <p>
            {query
              ? `Nothing matched "${query}".`
              : "Video guides for servicing, troubleshooting, and installation will appear here."}
          </p>
        </div>
      ) : (
        <VideoList
          videos={shown}
          onEdit={canUploadVideo ? (video) => openDialog(video) : undefined}
          onDelete={
            canDeleteVideo
              ? (id) => {
                  const match = videos.find((v) => v.id === id) ?? null;
                  setDeleting(match);
                }
              : undefined
          }
        />
      )}

      <UploadVideoDialog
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
        title="Delete video"
        message={`Delete “${deleting?.title ?? ""}”? It will no longer be available in Help.`}
        intent="danger"
        confirmLabel="Delete"
        onConfirm={() => {
          if (deleting) deleteVideo(deleting.id);
          setDeleting(null);
        }}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
