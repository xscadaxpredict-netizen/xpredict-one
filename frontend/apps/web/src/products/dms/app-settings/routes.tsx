/**
 * DMS SETTINGS (C78, C82), behind the gear in the topbar: `/<org>/dms/settings`.
 *
 * The pages come from the catalogue's `settings` modules, so the sidebar and
 * the routes cannot disagree about what exists. All of them are drawn only
 * for now ("being built"); each becomes a real screen in turn.
 *
 * MASTERS is here too (the owner, 2026-11-25): what was DMS's "Load Master
 * Data" page, one sub-module per old tab. Its old address, `/<org>/dms/master-data`,
 * redirects here.
 *
 * WHO GETS IN is `canOpenAppSettings()` -- the owner, until the app-admin role
 * is designed (Q63). Anybody else gets not-found, the same as for a module
 * they lack: a page you may not open looks like one that does not exist.
 */

import type { ReactElement } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { useShellContext } from "../../../shell/context";
import { canOpenAppSettings } from "../../../shell/navigation";
import { NotFoundScreen } from "../../../shell/screens/NotFoundScreen";
import { SettingsPlaceholderScreen } from "../../../shell/screens/SettingsPlaceholderScreen";
import { AmcTypeFormScreen } from "../settings/amc-types/AmcTypeFormScreen";
import { AmcTypesPage } from "../settings/amc-types/AmcTypesPage";
import { BankAccountsPage } from "../settings/BankAccountsPage";
import { CalculatorConstantsPage } from "../settings/CalculatorConstantsPage";
import { DmsRoleFormScreen } from "./DmsRoleFormScreen";
import { DmsRolesScreen } from "./DmsRolesScreen";
import { DmsUsersScreen } from "./DmsUsersScreen";
import { PositionFormScreen } from "./PositionFormScreen";
import { PositionSharingScreen } from "./PositionSharingScreen";
import { TerritoriesMovedScreen } from "./TerritoriesMovedScreen";

/**
 * The pages that are BUILT, by their path in the catalogue. Every other
 * settings page is still "being built". One entry per screen as each lands.
 */
const BUILT: Record<string, ReactElement> = {
  users: <DmsUsersScreen />,
  // Users & Roles -> Roles (2026-11-28): DMS's own role builder.
  roles: <DmsRolesScreen />,
  // Territory Management moved to the Admin panel (T2b, 2026-12-14): a pointer there.
  territories: <TerritoriesMovedScreen />,
  // Masters (2026-11-25): Load Master Data's old tabs, one page each, in the
  // shared list format.
  "bank-accounts": <BankAccountsPage />,
  // The organisation's own AMC types (2026-12-07).
  "amc-types": <AmcTypesPage />,
  "calculator-constants": <CalculatorConstantsPage />,
  // Position and Sharing (2026-11-25): two tabs, Position here, Sharing below.
  "position-sharing": <PositionSharingScreen tab="position" />,
};

function ToItems() {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/items`} replace />;
}

export default function DmsSettingsRoutes() {
  const { membership, app } = useShellContext();

  if (!app?.settings || !canOpenAppSettings(membership, app)) {
    return <NotFoundScreen />;
  }

  const pages = app.settings.flatMap((group) => group.items);
  const first = pages[0];

  return (
    <Routes>
      <Route index element={first ? <Navigate to={first.path} replace /> : <NotFoundScreen />} />
      {pages.map((page) => (
        <Route
          key={page.path}
          path={page.path}
          element={BUILT[page.path] ?? <SettingsPlaceholderScreen title={page.label} />}
        />
      ))}
      {/* One person opened beside the list (the Admin panel's Users does the same). */}
      <Route path="users/:userId" element={<DmsUsersScreen />} />
      {/* Roles (2026-11-28): New and Edit are their own page; a role opens
          beside the list. `new` is a fixed segment, so it wins over `:roleCode`. */}
      <Route path="roles/new" element={<DmsRoleFormScreen mode="new" />} />
      <Route path="roles/:roleCode/edit" element={<DmsRoleFormScreen mode="edit" />} />
      <Route path="roles/:roleCode" element={<DmsRolesScreen />} />
      {/* AMC Types (2026-12-07): New and Edit are their own page; a type opens
          beside the list. `new` is a fixed segment, so it wins over `:typeId`. */}
      <Route path="amc-types/new" element={<AmcTypeFormScreen />} />
      <Route path="amc-types/:typeId/edit" element={<AmcTypeFormScreen />} />
      <Route path="amc-types/:typeId" element={<AmcTypesPage />} />
      {/* Product Catalog became DMS -> Items (2026-11-27): old links land there. */}
      <Route path="product-catalog/*" element={<ToItems />} />
      <Route path="position-sharing/sharing" element={<PositionSharingScreen tab="sharing" />} />
      {/* The position chart (step 4, 2026-11-27): New and Edit are their own
          page; a position opens beside the chart. `new` wins over `:positionId`. */}
      <Route path="position-sharing/positions/new" element={<PositionFormScreen mode="new" />} />
      <Route
        path="position-sharing/positions/:positionId/edit"
        element={<PositionFormScreen mode="edit" />}
      />
      <Route
        path="position-sharing/positions/:positionId"
        element={<PositionSharingScreen tab="position" />}
      />
      <Route path="*" element={<NotFoundScreen />} />
    </Routes>
  );
}
