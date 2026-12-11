import { PlusIcon } from "lucide-react";
import { listPageStyles as listStyles } from "@xpredict/ui";

interface ModulePlaceholderScreenProps {
  title: string;
  description: string;
  actionLabel?: string;
}

export function ModulePlaceholderScreen({
  title,
  description,
  actionLabel,
}: ModulePlaceholderScreenProps) {
  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>{title}</h1>
      </div>

      {actionLabel && (
        <div className={listStyles.toolbar}>
          <span className={listStyles.count} aria-live="polite">
            0 records
          </span>
          <span className={listStyles.spacer} />
          <button type="button" className={listStyles.primaryButton}>
            <PlusIcon size={15} />
            {actionLabel}
          </button>
        </div>
      )}

      <div className={listStyles.empty}>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}
