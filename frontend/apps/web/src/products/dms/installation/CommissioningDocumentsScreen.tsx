import { useState } from "react";
import { ListFilter, listPageStyles as listStyles } from "@xpredict/ui";

import { usePageSearch } from "../../../stores/pageSearchStore";

type Filter = "all" | "PENDING" | "COMPLETED";

const FILTERS = [
  { value: "all", label: "All documents" },
  { value: "PENDING", label: "Pending" },
  { value: "COMPLETED", label: "Completed" },
] as const;

export function CommissioningDocumentsScreen() {
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Commissioning Documents</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="commissioning-docs-filter"
          value={filter}
          options={FILTERS}
          onChange={setFilter}
        />
        <span className={listStyles.count} aria-live="polite">
          0 documents
        </span>
        <span className={listStyles.spacer} />
      </div>

      <div className={listStyles.split}>
        <div className={listStyles.listArea}>
          <div className={listStyles.empty}>
            <h2>
              {query ? "No matching commissioning documents" : "No commissioning documents yet"}
            </h2>
            <p>
              {query
                ? `Nothing matched "${query}".`
                : "Site handover, installation sign-off, and commissioning certificates will appear here."}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
