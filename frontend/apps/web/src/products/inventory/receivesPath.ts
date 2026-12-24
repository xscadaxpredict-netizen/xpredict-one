import type { Membership } from "../../shell/api/auth";
import { visibleApps } from "../../shell/navigation";

/** Where goods are received -- for somebody who can open Inventory; undefined otherwise. */
export function receivesPath(membership: Membership): string | undefined {
  const open = visibleApps(membership).some((a) => a.definition.key === "inventory" && a.enabled);
  return open ? `/${membership.org_slug}/inventory/inbound/receives` : undefined;
}
