/**
 * AN APP'S SETTINGS (C78, C82), behind the gear in the topbar:
 * `/<org>/<app>/settings`. DMS's, SMS's and Inventory's.
 *
 * The pages come from the app's `settings` modules in the catalogue, so the
 * sidebar and the routes cannot disagree about what exists. USERS & ROLES are
 * the same screens for every app that lists them, on that app's own people and
 * roles; an app hands over the rest of its pages (`built`) and their deeper
 * addresses (`deeper`).
 *
 * WHO GETS IN is `canOpenAppSettings()` -- the owner, and anybody whose role in
 * the app opens at least one settings page (TC2, the owner 2026-12-16).
 * Anybody else gets not-found, the same as for a module they lack. Each page
 * is gated by its own permission (the catalogue's items); one they lack is not
 * found, and its deeper addresses with it.
 */

import type { ReactElement, ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { allows, useAccess } from "../../shell/access";
import { useShellContext } from "../../shell/context";
import { canOpenAppSettings } from "../../shell/navigation";
import { NotFoundScreen } from "../../shell/screens/NotFoundScreen";
import { SettingsPlaceholderScreen } from "../../shell/screens/SettingsPlaceholderScreen";
import { AppRoleFormScreen } from "./AppRoleFormScreen";
import { AppRolesScreen } from "./AppRolesScreen";
import { AppUsersScreen } from "./AppUsersScreen";

const USERS_AND_ROLES: Record<string, ReactElement> = {
  users: <AppUsersScreen />,
  roles: <AppRolesScreen />,
};

interface AppSettingsRoutesProps {
  /**
   * The app's own pages, by their path in the catalogue. A page listed there
   * and not here is "being built".
   */
  built: Record<string, ReactElement>;
  /** `<Route>`s under those pages (New, Edit, one record), each behind `has(page)`. */
  deeper?: (has: (page: string) => boolean) => ReactNode;
}

export function AppSettingsRoutes({ built, deeper }: AppSettingsRoutesProps) {
  const { membership, app } = useShellContext();
  const access = useAccess();

  if (!app?.settings || !canOpenAppSettings(membership, app, access)) {
    return <NotFoundScreen />;
  }

  // Only the pages this person's role opens (TC2): any other is not found.
  const pages = app.settings.flatMap((group) => group.items).filter((page) => allows(access, page));
  const first = pages[0];
  const screens = { ...USERS_AND_ROLES, ...built };
  const has = (path: string) => pages.some((page) => page.path === path);

  return (
    <Routes>
      <Route index element={first ? <Navigate to={first.path} replace /> : <NotFoundScreen />} />
      {pages.map((page) => (
        <Route
          key={page.path}
          path={page.path}
          element={screens[page.path] ?? <SettingsPlaceholderScreen title={page.label} />}
        />
      ))}
      {/* One person opened beside the list (the Admin panel's Users does the same). */}
      {has("users") && <Route path="users/:userId" element={<AppUsersScreen />} />}
      {/* Roles (2026-11-28): New and Edit are their own page; a role opens
          beside the list. `new` is a fixed segment, so it wins over `:roleCode`. */}
      {has("roles") && <Route path="roles/new" element={<AppRoleFormScreen mode="new" />} />}
      {has("roles") && (
        <Route path="roles/:roleCode/edit" element={<AppRoleFormScreen mode="edit" />} />
      )}
      {has("roles") && <Route path="roles/:roleCode" element={<AppRolesScreen />} />}
      {deeper?.(has)}
      <Route path="*" element={<NotFoundScreen />} />
    </Routes>
  );
}
