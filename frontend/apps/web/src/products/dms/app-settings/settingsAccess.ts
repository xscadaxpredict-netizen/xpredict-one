import { accessFor, useAccess } from "../../../shell/access";
import { useShellContext } from "../../../shell/context";

/**
 * Access check for shared Users & Roles settings screens: uses the active app's
 * access in DMS, and falls back to DMS permissions when mounted inside other
 * product apps (`crm`, `ecommerce`, `accounts`, `inventory`, `procurement`, `sms`).
 */
export function useSettingsAccess() {
  const { membership, app } = useShellContext();
  const activeAccess = useAccess();
  if (!app || app.key === "dms") return activeAccess;
  return accessFor(membership, "dms");
}
