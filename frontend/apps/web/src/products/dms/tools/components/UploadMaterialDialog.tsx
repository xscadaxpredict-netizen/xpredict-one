import { XIcon } from "lucide-react";
import type { MaterialType } from "../api/types";
import styles from "./UploadMaterialDialog.module.css";

const VIDEO_EXTS = [".mp4", ".webm", ".mov", ".m4v", ".avi", ".mkv"];

export function isValidMaterialFile(type: MaterialType, file: File): boolean {
  if (type === "video") {
    const name = file.name.toLowerCase();
    return file.type.startsWith("video/") || VIDEO_EXTS.some((ext) => name.endsWith(ext));
  }
  return true;
}

const FILE_CONFIG: Record<MaterialType, { label: string; accept: string; hint: string }> = {
  brochure: {
    label: "Upload Document",
    accept: ".pdf,.doc,.docx,application/pdf",
    hint: "Supports PDF or Word documents up to 25MB",
  },
  video: {
    label: "Upload Video File",
    accept: "video/mp4,video/x-m4v,video/*,.mp4,.webm,.mov,.m4v,.mkv",
    hint: "Supports video files only (MP4, WebM, MOV)",
  },
  ad: {
    label: "Upload Ad Creative",
    accept: "image/*,.pdf",
    hint: "Supports images (PNG, JPG, WebP) or PDF up to 25MB",
  },
};

interface Props {
  isOpen: boolean;
  isEditing: boolean;
  isSubmitting?: boolean;
  error?: string | null;
  type: MaterialType;
  form: any;
  onFormChange: (updates: any) => void;
  onTypeChange?: (type: MaterialType) => void;
  onSubmit: (e: React.FormEvent) => void;
  onClose: () => void;
}

export function UploadMaterialDialog({ isOpen, isEditing, isSubmitting = false, error, type, form, onFormChange, onTypeChange, onSubmit, onClose }: Props) {
  if (!isOpen) return null;

  const typeName = type === "brochure" ? "Brochure" : type === "video" ? "Video" : "Ad Banner";
  const fileConfig = FILE_CONFIG[type];

  const handleTypeSwitch = (nextType: MaterialType) => {
    onFormChange({ file: undefined });
    onTypeChange?.(nextType);
  };

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modalContent} onClick={e => e.stopPropagation()}>
        <div className={styles.modalHeader}>
          <h3 className={styles.modalTitle}>{isEditing ? `Edit ${typeName}` : `Upload ${typeName}`}</h3>
          <button className={styles.modalClose} onClick={onClose}><XIcon size={20} /></button>
        </div>
        <form onSubmit={onSubmit} style={{ display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          <div className={styles.modalBody}>
            <div className={styles.formStack}>
              {!isEditing && onTypeChange && (
                <div style={{ marginBottom: "1rem" }}>
                  <label className={styles.label}>Select Material Type *</label>
                  <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.5rem" }}>
                    <button type="button" className={type === "brochure" ? styles.btnPrimary : styles.btnSecondary} onClick={() => handleTypeSwitch("brochure")} style={{ flex: 1, padding: "8px", justifyContent: "center" }}>Brochure</button>
                    <button type="button" className={type === "video" ? styles.btnPrimary : styles.btnSecondary} onClick={() => handleTypeSwitch("video")} style={{ flex: 1, padding: "8px", justifyContent: "center" }}>Video</button>
                    <button type="button" className={type === "ad" ? styles.btnPrimary : styles.btnSecondary} onClick={() => handleTypeSwitch("ad")} style={{ flex: 1, padding: "8px", justifyContent: "center" }}>Ad Banner</button>
                  </div>
                </div>
              )}
              <label className={styles.label}>
                              Title <span style={{ color: "red" }}>*</span>
                          </label>
              <input required className={styles.input} value={form.title || ""} onChange={e => onFormChange({ title: e.target.value })} />
              
              {type === "brochure" && (
                <>
                  <label className={styles.label}>
                                      Category  <span style={{ color: "red" }}>*</span>
                                  </label>
                  <select required className={styles.input} value={form.category || ""} onChange={e => onFormChange({ category: e.target.value })}>
                    <option value="" disabled>Select a category...</option>
                    <option value="Product Brochure">Product Brochure</option>
                    <option value="Technical Specs">Technical Specs</option>
                    <option value="Case Study">Case Study</option>
                    <option value="Whitepaper">Whitepaper</option>
                  </select>
                </>
              )}
              {type === "video" && (
                <>
                  
                </>
              )}
              {type === "ad" && (
                <>
                  <label className={styles.label}>
                                      Format <span style={{ color: "red" }}>*</span>
                                  </label>
                  <input required className={styles.input} value={form.format || ""} onChange={e => onFormChange({ format: e.target.value })} />
                </>
              )}

              <label className={styles.label}>Description</label>
              <textarea className={styles.input} rows={3} value={form.description || ""} onChange={e => onFormChange({ description: e.target.value })} />

              <label className={styles.label} style={{ marginTop: '0.25rem' }}>
                              {fileConfig.label}  <span style={{ color: "red" }}>*</span>
                          </label>
              <div style={{ border: '1px dashed var(--color-border-strong)', padding: '1.5rem', borderRadius: 'var(--radius-md)', textAlign: 'center', color: 'var(--color-text-2)' }}>
                <input
                  key={type}
                  type="file"
                  accept={fileConfig.accept}
                  required={!isEditing}
                  onChange={e => onFormChange({ file: e.target.files })}
                  style={{ display: 'block', margin: '0 auto' }}
                />
                <div style={{ fontSize: '0.75rem', marginTop: '0.5rem', color: 'var(--color-text-3)' }}>{fileConfig.hint}</div>
              </div>
              {error && (
                <div style={{ marginTop: '0.75rem', padding: '0.625rem 0.75rem', borderRadius: 'var(--radius-md)', background: '#FEF2F2', border: '1px solid #FECACA', color: '#B91C1C', fontSize: '0.85rem' }}>
                  {error}
                </div>
              )}
            </div>
          </div>
          <div className={styles.modalFooter}>
            <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={isSubmitting}>Cancel</button>
            <button type="submit" className={styles.btnPrimary} disabled={isSubmitting}>
              {isSubmitting ? "Uploading..." : `Save ${typeName}`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
