/**
 * DMS settings -> Security & Controls -> Territory Management, since T2b
 * (the owner, 2026-12-12/14): the organisation has ONE territory tree, used by
 * every app, so it is managed in the Admin panel -> Security & Controls ->
 * Territory Management. This page only says so and links there.
 */

import { Link } from "react-router-dom";
import { EmptyState } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";

export function TerritoriesMovedScreen() {
  const { membership } = useShellContext();
  return (
    <EmptyState
      title="Territories are managed in the Admin panel"
      body="The organisation has one territory tree, used by every app. Add, edit, close and delete territories in the Admin panel, under Security & Controls."
      action={<Link to={`/${membership.org_slug}/admin/territories`}>Open Territory Management</Link>}
    />
  );
}
