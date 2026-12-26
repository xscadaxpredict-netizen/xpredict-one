/**
 * DMS SETTINGS (C78, C82), behind the gear in the topbar: `/<org>/dms/settings`.
 * Users & Roles and who gets in are every app's (`AppSettingsRoutes`); the
 * pages here are DMS's own.
 *
 * MASTERS is here (the owner, 2026-11-25): what was DMS's "Load Master Data"
 * page, one sub-module per old tab. Its old address, `/<org>/dms/master-data`,
 * redirects here.
 */

import type { ReactElement } from "react";
import { Navigate, Route } from "react-router-dom";

import { AppSettingsRoutes } from "../../../shared/app-settings/AppSettingsRoutes";
import { useShellContext } from "../../../shell/context";
import { BankAccountsPage } from "../settings/BankAccountsPage";
import { AmcTypeFormScreen } from "../settings/amc-types/AmcTypeFormScreen";
import { AmcTypesPage } from "../settings/amc-types/AmcTypesPage";
import { CalculatorConstantsPage } from "../settings/CalculatorConstantsPage";
import { TerritoriesMovedScreen } from "./TerritoriesMovedScreen";

const BUILT: Record<string, ReactElement> = {
  // Territory Management moved to the Admin panel (T2b, 2026-12-14): a pointer there.
  territories: <TerritoriesMovedScreen />,
  // Masters (2026-11-25): Load Master Data's old tabs, one page each, in the
  // shared list format.
  "bank-accounts": <BankAccountsPage />,
  // The organisation's own AMC types (2026-12-07); DMS's own views again 2026-12-17.
  "amc-types": <AmcTypesPage />,
  "calculator-constants": <CalculatorConstantsPage />,
};

function ToItems() {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/items`} replace />;
}

export default function DmsSettingsRoutes() {
  return (
    <AppSettingsRoutes
      built={BUILT}
      deeper={(has) => (
        <>
          {/* AMC Types (2026-12-07): New and Edit are their own page; a type opens
              beside the list. `new` is a fixed segment, so it wins over `:typeId`. */}
          {has("amc-types") && <Route path="amc-types/new" element={<AmcTypeFormScreen />} />}
          {has("amc-types") && (
            <Route path="amc-types/:typeId/edit" element={<AmcTypeFormScreen />} />
          )}
          {has("amc-types") && <Route path="amc-types/:typeId" element={<AmcTypesPage />} />}
          {/* Product Catalog became DMS -> Items (2026-11-27): old links land there. */}
          <Route path="product-catalog/*" element={<ToItems />} />
        </>
      )}
    />
  );
}
