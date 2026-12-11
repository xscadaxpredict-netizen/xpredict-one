import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { ListFilter, listPageStyles as listStyles } from "@xpredict/ui";

import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useTechSupport } from "../api/techSupport";
import { ManualList } from "../components/ManualList";

export function UserManualsScreen() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const { manuals } = useTechSupport(orgSlug!);
  const query = usePageSearch((state) => state.query);
  const [category, setCategory] = useState("all");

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
        <button type="button" className={listStyles.primaryButton}>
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
        <ManualList manuals={shown} />
      )}
    </div>
  );
}
