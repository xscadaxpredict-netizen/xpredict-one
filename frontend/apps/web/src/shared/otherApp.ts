/**
 * ANOTHER APP, FROM INSIDE ONE (the owner, 2026-12-24): a page's links stay in its own app.
 * A record another app keeps is named, not linked. The one exception is an ACTION that
 * hands the work over (Receive goods, Convert to package), and only for somebody who can
 * open that app: `pathInApp()` is the only way to write such a path, and
 * `appBoundaries.test.tsx` refuses any other.
 */

import type { AppKey, Membership } from "../shell/api/auth";
import { visibleApps } from "../shell/navigation";

/** A page of `app`; undefined -- offer nothing -- when this person cannot open that app. */
export function pathInApp(membership: Membership, app: AppKey, path: string): string | undefined {
  const open = visibleApps(membership).some((a) => a.definition.key === app && a.enabled);
  return open ? `/${membership.org_slug}/${app}/${path}` : undefined;
}

/**
 * Whether the ORGANISATION has `app`, whoever is looking: a stock figure means nothing to
 * a company without Inventory, and something to its accountant who cannot open it.
 */
export function organisationHas(membership: Membership, app: AppKey): boolean {
  return membership.apps.some((a) => a.key === app && a.subscribed);
}
