import { useMemo, useState } from "react";
import {
  ChevronDownIcon,
  ChevronUpIcon,
  FileTextIcon,
  ImageIcon,
  PlayCircleIcon,
  PlusIcon,
  VideoIcon,
} from "lucide-react";
import { ConfirmDialog, RowMenu, listPageStyles as listStyles } from "@xpredict/ui";

import { usePageSearch } from "../../../../stores/pageSearchStore";
import { PreviewModal } from "../../../../shared/components/PreviewModal";
import { useDmsPermissions } from "../../shared/hooks/useDmsPermissions";
import { UploadMaterialDialog, isValidMaterialFile } from "../components/UploadMaterialDialog";
import { useMarketingKit } from "../hooks/useMarketingKit";
import type { MaterialType } from "../api/types";
import styles from "./MarketingKitScreen.module.css";

interface MaterialItem {
  id: string;
  rawId: string;
  materialType: MaterialType;
  title: string;
  meta: string;
  file?: string;
  fileName?: string;
  fileSize?: string;
  description?: string;
}

const SECTIONS: {
  type: MaterialType;
  title: string;
  emptyText: string;
}[] = [
  {
    type: "brochure",
    title: "Product Brochures & Catalogs",
    emptyText: "No brochures or catalogs uploaded yet.",
  },
  {
    type: "video",
    title: "Machine Demo Videos",
    emptyText: "No demo videos uploaded yet.",
  },
  {
    type: "ad",
    title: "Promotional Banners & Ads",
    emptyText: "No promotional banners or ads uploaded yet.",
  },
];

export function MarketingKitScreen() {
  const { brochures, videos, ads, addMaterial, deleteMaterial, isUploading } = useMarketingKit();
  const { canManageMarketing } = useDmsPermissions();
  const query = usePageSearch((state) => state.query);
  const [openSections, setOpenSections] = useState<Record<MaterialType, boolean>>({
    brochure: true,
    video: false,
    ad: false,
  });
  const [previewItem, setPreviewItem] = useState<MaterialItem | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadType, setUploadType] = useState<MaterialType>("brochure");
  const [form, setForm] = useState<Record<string, unknown>>({});
  const [deleting, setDeleting] = useState<MaterialItem | null>(null);

  const allItems: MaterialItem[] = useMemo(
    () => [
      ...brochures.map((b: any) => ({
        id: `brochure-${b.id}`,
        rawId: b.id,
        materialType: "brochure" as const,
        title: b.title,
        meta: b.category || "Product Brochure",
        file: b.file,
        fileName: b.fileName || b.file_name,
        fileSize: b.fileSize || b.file_size,
        description: b.description,
      })),
      ...videos.map((v: any) => ({
        id: `video-${v.id}`,
        rawId: v.id,
        materialType: "video" as const,
        title: v.title,
        meta: [v.duration, v.resolution].filter(Boolean).join(" · ") || "Demo Video",
        file: v.file,
        fileName: v.fileName || v.file_name,
        fileSize: v.fileSize || v.file_size,
        description: v.description,
      })),
      ...ads.map((a: any) => ({
        id: `ad-${a.id}`,
        rawId: a.id,
        materialType: "ad" as const,
        title: a.title,
        meta: a.format || "Ad Creative",
        file: a.file,
        fileName: a.fileName || a.file_name,
        fileSize: a.fileSize || a.file_size,
        description: a.description,
      })),
    ],
    [brochures, videos, ads],
  );

  const startUpload = () => {
    setUploadType("brochure");
    setForm({});
    setUploadError(null);
    setUploading(true);
  };

  const handleUploadSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setUploadError(null);
    const data = new FormData();
    for (const [key, value] of Object.entries(form)) {
      if (key !== "file" && (typeof value === "string" || typeof value === "number" || typeof value === "boolean")) {
        data.append(key, String(value));
      }
    }
    data.append("material_type", uploadType.toUpperCase());
    const chosen = (form.file as FileList | undefined)?.[0];
    if (!chosen) {
      setUploadError("Please select a file to upload.");
      return;
    }
    if (!isValidMaterialFile(uploadType, chosen)) {
      setUploadError("Only video files (MP4, WebM, MOV, etc.) are allowed for Demo Videos.");
      return;
    }
    data.append("file", chosen);
    try {
      await addMaterial(uploadType, data);
      setOpenSections((prev) => ({ ...prev, [uploadType]: true }));
      setUploading(false);
    } catch (err: any) {
      setUploadError(err?.problem?.detail || err?.message || "Failed to upload marketing material.");
    }
  };

  const q = query.trim().toLowerCase();
  const shown = q
    ? allItems.filter((item) =>
        [item.title, item.meta, item.description, item.fileName].some((p) =>
          p?.toLowerCase().includes(q),
        ),
      )
    : allItems;

  const toggleSection = (type: MaterialType) => {
    setOpenSections((prev) => ({ ...prev, [type]: !prev[type] }));
  };

  const downloadItem = (item: MaterialItem) => {
    if (!item.file) return;
    const a = document.createElement("a");
    a.href = item.file;
    a.download = item.fileName || item.title;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  const getFileType = (url?: string): "video" | "pdf" | "image" | "unknown" => {
    if (!url) return "unknown";
    const lower = url.toLowerCase();
    if (lower.endsWith(".mp4") || lower.endsWith(".webm") || lower.endsWith(".m4v")) return "video";
    if (lower.endsWith(".pdf")) return "pdf";
    if (
      lower.endsWith(".jpg") ||
      lower.endsWith(".jpeg") ||
      lower.endsWith(".png") ||
      lower.endsWith(".gif") ||
      lower.endsWith(".webp")
    ) {
      return "image";
    }
    return "unknown";
  };

  const sectionIcon = (type: MaterialType) => {
    if (type === "brochure") return <FileTextIcon size={18} style={{ color: "var(--color-primary)" }} />;
    if (type === "video") return <VideoIcon size={18} style={{ color: "var(--color-primary)" }} />;
    return <ImageIcon size={18} style={{ color: "var(--color-primary)" }} />;
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Marketing Kit</h1>
      </div>

      <div className={listStyles.toolbar}>
        <span className={listStyles.count} aria-live="polite">
          {shown.length === 1 ? "1 material" : `${String(shown.length)} materials`}
        </span>
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canManageMarketing ? undefined : "true"}
          title={canManageMarketing ? undefined : "You do not have permission to upload marketing material"}
          onClick={() => canManageMarketing && startUpload()}
        >
          <PlusIcon size={15} />
          Upload Material
        </button>
      </div>

      <div className={styles.accordionGroup}>
        {SECTIONS.map((section) => {
          const items = shown.filter((item) => item.materialType === section.type);
          const isOpen = openSections[section.type];

          return (
            <div key={section.type} className={styles.accordionItem}>
              <div
                className={styles.accordionHeader}
                role="button"
                tabIndex={0}
                aria-expanded={isOpen}
                onClick={() => toggleSection(section.type)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    toggleSection(section.type);
                  }
                }}
              >
                <div className={styles.accordionTitle}>
                  {sectionIcon(section.type)}
                  <span>{section.title}</span>
                  <span className={styles.accordionCount}>{items.length}</span>
                </div>
                <div className={styles.accordionRight}>
                  {isOpen ? <ChevronUpIcon size={18} /> : <ChevronDownIcon size={18} />}
                </div>
              </div>

              {isOpen && (
                <div className={styles.accordionBody}>
                  {items.length === 0 ? (
                    <div
                      style={{
                        textAlign: "center",
                        padding: "2rem",
                        color: "var(--color-text-3)",
                        fontSize: "0.9rem",
                      }}
                    >
                      {query ? `No matching items in ${section.title}.` : section.emptyText}
                    </div>
                  ) : (
                    <div className={styles.grid}>
                      {items.map((item) => {
                        const fileType = getFileType(item.file);
                        const metaText = [item.meta, item.fileSize].filter(Boolean).join(" • ");

                        return (
                          <div key={item.id} className={styles.card}>
                            <div className={styles.cardActions} onClick={(e) => e.stopPropagation()}>
                              <RowMenu
                                label={`More actions for ${item.title}`}
                                items={[
                                  { label: "Edit", disabled: true },
                                  {
                                    label: "Download",
                                    disabled: !item.file,
                                    onSelect: () => downloadItem(item),
                                  },
                                  {
                                    label: "Delete",
                                    danger: true,
                                    disabled: !canManageMarketing,
                                    onSelect: () => setDeleting(item),
                                  },
                                ]}
                              />
                            </div>

                            <div
                              onClick={() => item.file && setPreviewItem(item)}
                              style={{
                                cursor: item.file ? "pointer" : "default",
                                display: "flex",
                                justifyContent: "center",
                                alignItems: "center",
                                background: "var(--color-surface-hover)",
                                borderRadius: "var(--radius-md)",
                                marginBottom: "1rem",
                                color: "var(--color-primary)",
                                position: "relative",
                                height: "150px",
                                overflow: "hidden",
                              }}
                            >
                              {item.materialType === "video" && item.file ? (
                                <>
                                  <video
                                    src={`${item.file}#t=0.1`}
                                    preload="metadata"
                                    style={{
                                      width: "100%",
                                      height: "100%",
                                      objectFit: "cover",
                                      position: "absolute",
                                      top: 0,
                                      left: 0,
                                    }}
                                  />
                                  <div
                                    style={{
                                      zIndex: 1,
                                      background: "rgba(0,0,0,0.5)",
                                      color: "white",
                                      borderRadius: "50%",
                                      display: "flex",
                                      padding: "4px",
                                    }}
                                  >
                                    <PlayCircleIcon size={32} />
                                  </div>
                                </>
                              ) : item.materialType === "ad" && fileType === "image" && item.file ? (
                                <img
                                  src={item.file}
                                  alt={item.title}
                                  style={{ width: "100%", height: "100%", objectFit: "cover" }}
                                />
                              ) : item.materialType === "ad" ? (
                                <ImageIcon size={48} />
                              ) : item.materialType === "video" ? (
                                <VideoIcon size={48} />
                              ) : (
                                <FileTextIcon size={48} />
                              )}
                            </div>

                            <div
                              className={styles.cardTitle}
                              onClick={() => item.file && setPreviewItem(item)}
                              style={{
                                cursor: item.file ? "pointer" : "default",
                                color: "var(--color-primary)",
                                paddingRight: "32px",
                              }}
                            >
                              {item.title}
                            </div>

                            {metaText && (
                              <div
                                style={{
                                  fontSize: "0.8rem",
                                  fontWeight: 600,
                                  color: "var(--color-primary)",
                                  marginBottom: "var(--space-2)",
                                }}
                              >
                                {metaText}
                              </div>
                            )}

                            {item.description && (
                              <div className={styles.cardDesc}>{item.description}</div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {previewItem && (
        <PreviewModal
          isOpen={true}
          onClose={() => setPreviewItem(null)}
          title={previewItem.title}
          url={previewItem.file || null}
          type={getFileType(previewItem.file)}
        />
      )}

      <UploadMaterialDialog
        isOpen={uploading}
        isEditing={false}
        isSubmitting={isUploading}
        error={uploadError}
        type={uploadType}
        form={form}
        onFormChange={(updates: Record<string, unknown>) => setForm((prev) => ({ ...prev, ...updates }))}
        onTypeChange={(nextType) => {
          setUploadType(nextType);
          setUploadError(null);
        }}
        onSubmit={handleUploadSubmit}
        onClose={() => {
          if (!isUploading) setUploading(false);
        }}
      />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete material"
        message={`Delete “${deleting?.title ?? ""}”? Dealers will no longer find it in Tools.`}
        intent="danger"
        confirmLabel="Delete"
        onConfirm={() => {
          if (deleting) void deleteMaterial(deleting.materialType, deleting.rawId);
          setDeleting(null);
        }}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
}
