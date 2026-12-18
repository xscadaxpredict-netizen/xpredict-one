/**
 * The ⋮ on a territory's panel (the owner, 2026-11-24): Edit, and Close or
 * Reopen.
 *
 *   Edit    -- its own page, the New Territory form filled in (Q78: a page)
 *                                                      (`admin.territory.update`)
 *   Close   -- asks first; its people whose every place is closed lose DMS,
 *              what is under it stays open             (`admin.territory.set_status`)
 *   Reopen  -- no question: it gives back exactly what was there
 *
 * GREYED, NOT HIDDEN: the organisation itself (the root) is changed by
 * nothing here, nor a territory admin's OWN territory (TB1: it defines what
 * they may do, so somebody above changes it), and anything this person may
 * not do. The server refuses all of it too; this is the screen agreeing.
 */

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  asProblem,
  useSetTerritoryStatus,
  type Tree,
  type TreeNode,
} from "@xpredict/api-client";

import { useAccess } from "../../../access";
import { useShellContext } from "../../../context";
import { RowMenu } from "@xpredict/ui";
import { CloseTerritoryDialog } from "./CloseTerritoryDialog";
import { RootCodeDialog } from "./RootCodeDialog";
import { DeleteTerritoryDialog } from "./DeleteTerritoryDialog";

interface TerritoryActionsProps {
  node: TreeNode;
  /** The whole tree, for Delete's Transfer to. */
  tree: Tree;
  /** Where a refused Reopen is said (null clears it). */
  onStatusError: (message: string | null) => void;
}

export function TerritoryActions({ node, tree, onStatusError }: TerritoryActionsProps) {
  const { territory } = node;
  const { membership } = useShellContext();
  const navigate = useNavigate();
  const [opened, setOpened] = useState<"close" | "delete" | "code" | null>(null);
  const { mutate: setStatus, isPending } = useSetTerritoryStatus();
  const access = useAccess();
  const canEdit = access.can("admin.territory.update");
  const canSetStatus = access.can("admin.territory.set_status");
  const canDelete = access.can("admin.territory.delete");
  const hasChildren = node.children.length > 0;

  const isClosed = territory.status === "disabled";
  const isRoot = territory.is_root;
  const isOwn = membership.territory_admin && membership.territory?.id === territory.id;

  return (
    <>
      <RowMenu
        label={`More actions for ${territory.name}`}
        items={[
          // The organisation's box: its code alone (2026-11-26) -- its name is the
          // organisation's and it never moves.
          isRoot
            ? { label: "Edit code", disabled: !canEdit, onSelect: () => setOpened("code") }
            : {
                label: "Edit",
                disabled: !canEdit || isOwn,
                onSelect: () =>
                  void navigate(
                    `/${membership.org_slug}/admin/territories/${territory.id}/edit`,
                  ),
              },
          isClosed
            ? {
                label: "Reopen",
                disabled: !canSetStatus || isPending || isOwn,
                onSelect: () =>
                  setStatus(
                    { territoryId: territory.id, action: "reopen" },
                    {
                      onSuccess: () => onStatusError(null),
                      onError: (error) => onStatusError(asProblem(error).detail),
                    },
                  ),
              }
            : {
                label: "Close",
                danger: true,
                disabled: !canSetStatus || isRoot || isOwn,
                onSelect: () => setOpened("close"),
              },
          {
            label: "Delete",
            danger: true,
            // Refused while territories sit under it (the owner, 2026-11-24).
            disabled: !canDelete || isRoot || hasChildren || isOwn,
            onSelect: () => setOpened("delete"),
          },
        ]}
        note={
          isOwn
            ? "Your own territory is changed by somebody above you."
            : isRoot
            ? "This is the organisation itself: its name is the organisation's. Only its code, used in numbers filed here, changes here."
            : hasChildren && canDelete
              ? "To delete it, first move or delete the territories under it (Edit → Parent territory)."
              : !canEdit && !canSetStatus
                ? "Your role lets you see territories, not change them."
                : undefined
        }
      />

      {opened === "code" && <RootCodeDialog territory={territory} onClose={() => setOpened(null)} />}
      {opened === "close" && (
        <CloseTerritoryDialog
          territory={territory}
          open
          onOpenChange={(open) => !open && setOpened(null)}
        />
      )}
      {opened === "delete" && (
        <DeleteTerritoryDialog
          territory={territory}
          tree={tree}
          open
          onOpenChange={(open) => !open && setOpened(null)}
          onDeleted={() => void navigate(`/${membership.org_slug}/admin/territories`)}
        />
      )}
    </>
  );
}
