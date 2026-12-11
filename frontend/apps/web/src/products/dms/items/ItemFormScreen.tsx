/**
 * DMS -> Items -> NEW ITEM / EDIT ITEM, ON ITS OWN PAGE (the owner,
 * 2026-11-27): the big-form format (`formPageStyles`). The form itself is
 * `ItemForm`, shared with the quote line's New Item dialog (2026-12-02).
 *
 *   items/new?back=…
 *   items/<itemId>/edit?back=…
 */

import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { useItems } from "./hooks/useItems";
import { ItemForm } from "./ItemForm";
import { itemBack } from "./itemFormPath";

export function ItemFormScreen({
  basePath: customBasePath,
}: {
  basePath?: string;
} = {}) {
  const { membership } = useShellContext();
  const { itemId } = useParams<{ itemId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const list = customBasePath ?? `/${membership.org_slug}/dms/items`;
  const rawBack = search.get("back");
  const back = customBasePath
    ? rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : list
    : itemBack(rawBack, membership.org_slug);
  const { data: items, isPending } = useItems();
  const existing = itemId
    ? items?.find((item) => item.id === itemId)
    : undefined;

  if (itemId && isPending)
    return <p className={listStyles.missing}>Loading the item…</p>;
  if (itemId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That item does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <ItemForm
      key={itemId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      // A new item opens beside the list; an edit goes back where it came from.
      onSaved={(saved) =>
        void navigate(existing ? back : `${list}/${saved.id}`)
      }
    />
  );
}
