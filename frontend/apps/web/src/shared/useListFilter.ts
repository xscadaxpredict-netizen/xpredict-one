import { useState } from "react";
import { useSearchParams } from "react-router-dom";

/**
 * A list page's filter, which `?status=` may choose when the page opens (2026-12-24) --
 * how a Dashboard tile opens the records it counted. A word the page does not know is
 * ignored.
 */
export function useListFilter<T extends string>(
  options: readonly { value: T; label: string }[],
  fallback: T,
) {
  const [search] = useSearchParams();
  const asked = search.get("status");
  return useState<T>(() => options.find((o) => o.value === asked)?.value ?? fallback);
}
