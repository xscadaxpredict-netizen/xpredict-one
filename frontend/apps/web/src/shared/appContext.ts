import { useLocation } from "react-router-dom";
import { accessFor, type Access } from "../shell/access";
import { useShellContext } from "../shell/context";

/** True when the current URL belongs to the SMS app (`/:orgSlug/sms/...`). */
export function isSmsRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/sms(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the Accounts app (`/:orgSlug/accounts/...`). */
export function isAccountsRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/accounts(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the E-commerce app (`/:orgSlug/ecommerce/...`). */
export function isEcommerceRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/ecommerce(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the Inventory app (`/:orgSlug/inventory/...`). */
export function isInventoryRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/inventory(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the Procurement app (`/:orgSlug/procurement/...`). */
export function isProcurementRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/procurement(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the HR app (`/:orgSlug/hr/...`). */
export function isHrRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/hr(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the Administration app (`/:orgSlug/administration/...`). */
export function isAdministrationRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/administration(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the MIS app (`/:orgSlug/mis/...`). */
export function isMisRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/mis(?:\/|$)/.test(path);
}

/** True when the current URL belongs to the Research & Development app (`/:orgSlug/rnd/...`). */
export function isRndRoute(pathname?: string): boolean {
  const path =
    pathname ?? (typeof window !== "undefined" ? window.location.pathname : "");
  return /^\/[^/]+\/rnd(?:\/|$)/.test(path);
}

/**
 * True when the current URL belongs to an app whose own permissions are not
 * built yet: whoever holds the app may do everything in it. SMS has its own
 * since 2026-12-24, so it is not one of them.
 */
export function isOpenAppRoute(pathname?: string): boolean {
  return (
    isAccountsRoute(pathname) ||
    isEcommerceRoute(pathname) ||
    isInventoryRoute(pathname) ||
    isProcurementRoute(pathname) ||
    isHrRoute(pathname) ||
    isAdministrationRoute(pathname) ||
    isMisRoute(pathname) ||
    isRndRoute(pathname)
  );
}

/**
 * UI route prefix for the Services pages. They live in SMS only since
 * 2026-12-16 (the owner: "remove it in DMS, keep it only in SMS"), so every
 * link -- from SMS, or from a DMS screen that still shows service data --
 * opens SMS.
 */
export function servicesUiPrefix(orgSlug: string): string {
  return `/${orgSlug}/sms`;
}

/**
 * API base for Services: SMS's own endpoints, always (the owner, 2026-12-16).
 * DMS no longer serves Services; a DMS screen that reads service data (Tools'
 * asset picker) reads it from SMS too.
 */
export function servicesApiPrefix(orgSlug: string): string {
  return `/api/v1/orgs/${orgSlug}/sms`;
}

/**
 * ITEMS AND CUSTOMERS ARE SHOWN BY DMS AND BY SMS, one set of screens over the
 * same records, each app on its own permissions (2026-12-24). The screens name
 * DMS's; inside SMS that asks SMS's. WRITTEN OUT, never built from the code's
 * parts: a renamed permission would then fail silently (see `Access.can`).
 */
const IN_SMS: Record<string, string> = {
  "dms.item.create": "sms.item.create",
  "dms.item.update": "sms.item.update",
  "dms.item.deactivate": "sms.item.deactivate",
  "dms.customer.create": "sms.customer.create",
  "dms.customer.update": "sms.customer.update",
};

const everything = (access: Access): Access => ({
  ...access,
  can: () => true,
  canSee: () => true,
  hasModule: () => true,
});

/**
 * Access for a DMS screen that other apps show too. In DMS it is the person's
 * DMS role; in SMS their SMS role; in an app without permissions of its own
 * yet, everything (`isOpenAppRoute`).
 */
export function dmsAccess(
  membership: Parameters<typeof accessFor>[0],
  pathname?: string,
): Access {
  if (isSmsRoute(pathname)) {
    const sms = accessFor(membership, "sms");
    return { ...sms, can: (code) => sms.can(IN_SMS[code] ?? code) };
  }
  const access = accessFor(membership, "dms");
  return isOpenAppRoute(pathname) ? everything(access) : access;
}

/** `dmsAccess()` for the page that is open. */
export function useServiceAccess(): Access {
  const { membership } = useShellContext();
  const { pathname } = useLocation();
  return dmsAccess(membership, pathname);
}
