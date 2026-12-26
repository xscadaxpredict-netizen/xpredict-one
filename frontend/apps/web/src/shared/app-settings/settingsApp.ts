/**
 * WHICH APP'S USERS & ROLES THESE ARE (the owner, 2026-12-24): the open one's.
 * The pages in this folder were DMS's, and SMS's gear opened them on DMS's
 * people and roles. Now each app has its own, on one set of screens: every
 * address, cache key, permission and word here comes from `useSettingsApp()`.
 *
 * An app joins by having its own `<app>.user.*` / `<app>.role.*` permissions, its
 * pages mounted on the server (`app_settings_urls()`), a line in `CODES` and
 * "Users & Roles" in its settings in the catalogue (`navigation.ts`).
 */

import { useAccess } from "../../shell/access";
import { useShellContext } from "../../shell/context";

export type SettingsAppKey = "dms" | "sms";

type Act =
  | "user.view"
  | "user.create"
  | "user.update"
  | "user.deactivate"
  | "user.delete"
  | "role.view"
  | "role.create"
  | "role.update"
  | "role.delete";

/**
 * WRITTEN OUT, never built from the code's parts: a renamed permission would
 * then fail silently (see `Access.can`).
 */
const CODES: Record<SettingsAppKey, Record<Act, string>> = {
  dms: {
    "user.view": "dms.user.view",
    "user.create": "dms.user.create",
    "user.update": "dms.user.update",
    "user.deactivate": "dms.user.deactivate",
    "user.delete": "dms.user.delete",
    "role.view": "dms.role.view",
    "role.create": "dms.role.create",
    "role.update": "dms.role.update",
    "role.delete": "dms.role.delete",
  },
  sms: {
    "user.view": "sms.user.view",
    "user.create": "sms.user.create",
    "user.update": "sms.user.update",
    "user.deactivate": "sms.user.deactivate",
    "user.delete": "sms.user.delete",
    "role.view": "sms.role.view",
    "role.create": "sms.role.create",
    "role.update": "sms.role.update",
    "role.delete": "sms.role.delete",
  },
};

export interface SettingsApp {
  key: SettingsAppKey;
  /** As people say it: "DMS", "SMS". */
  name: string;
  /** `/<org>/<app>/settings` -- where its Users and Roles pages are. */
  path: string;
  /** Whether this person's role IN THIS APP allows it. */
  can: (act: Act) => boolean;
}

function hasUsersAndRoles(key: string | undefined): key is SettingsAppKey {
  return key !== undefined && key in CODES;
}

export function useSettingsApp(): SettingsApp {
  const { membership, app } = useShellContext();
  const access = useAccess();
  const key = app?.key;
  // Loud, never another app's people: this is how SMS showed DMS's.
  if (!app || !hasUsersAndRoles(key)) {
    throw new Error(`${app?.name ?? "This page"} has no Users & Roles of its own.`);
  }
  const codes = CODES[key];
  return {
    key,
    name: app.name,
    path: `/${membership.org_slug}/${key}/settings`,
    can: (act) => access.can(codes[act]),
  };
}
