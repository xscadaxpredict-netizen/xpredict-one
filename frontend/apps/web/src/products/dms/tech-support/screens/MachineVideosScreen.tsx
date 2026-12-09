import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { ListFilter, listPageStyles as listStyles } from "@xpredict/ui";

import { usePageSearch } from "../../../../stores/pageSearchStore";
import { useTechSupport } from "../api/techSupport";
import { VideoList } from "../components/VideoList";

export function MachineVideosScreen() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const { videos } = useTechSupport(orgSlug!);
  const query = usePageSearch((state) => state.query);
  const [category, setCategory] = useState("all");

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
        <button type="button" className={listStyles.primaryButton}>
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
        <VideoList videos={shown} />
      )}
    </div>
  );
}
