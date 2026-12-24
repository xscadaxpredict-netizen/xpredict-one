import { useLocation } from "react-router-dom";
import { accessFor, useAccess, type Access } from "../shell/access";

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

/** True when the current URL belongs to an app that reuses DMS screens without DMS role gates. */
export function isOpenAppRoute(pathname?: string): boolean {
  return (
    isSmsRoute(pathname) ||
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
 * Access helper for Services screens. When mounted under SMS, all actions and
 * visibility checks are enabled without DMS role permissions.
 */
export function useServiceAccess() {
  const { pathname } = useLocation();
  const access = useAccess();
  if (isOpenAppRoute(pathname)) {
    return {
      ...access,
      can: () => true,
      canSee: () => true,
      hasModule: () => true,
    };
  }
  return access;
}

/**
 * DMS's access for a DMS screen reused by another app (the owner, 2026-12-16:
 * "no permissions for this app or other apps apart from DMS, as of now"). On an
 * Accounts / SMS route every check passes; under DMS it is DMS's own grant.
 */
export function dmsAccess(
  membership: Parameters<typeof accessFor>[0],
  pathname?: string): Access {
  const access = accessFor(membership, "dms");
  if (!isOpenAppRoute(pathname)) return access;
  return { ...access, can: () => true, canSee: () => true, hasModule: () => true };
}
