import { Route, Routes } from "react-router-dom";

import { useAccess } from "../../../shell/access";
import { useShellContext } from "../../../shell/context";
import { canOpenAppSettings } from "../../../shell/navigation";
import { NotFoundScreen } from "../../../shell/screens/NotFoundScreen";
import ProductSettingsRoutes from "../../dms/app-settings/ProductSettingsRoutes";
import { AmcTypeFormScreen } from "./amc-types/AmcTypeFormScreen";
import { AmcTypesPage } from "./amc-types/AmcTypesPage";

/**
 * SMS SETTINGS, behind the gear. SMS's own page is Masters -> AMC Types (moved
 * from DMS settings on 2026-12-16: the AMC plans that use them are SMS's).
 * Users & Roles are the shared settings every app has, handed to the shared
 * router.
 */
export default function SmsSettingsRoutes() {
  const { membership, app } = useShellContext();
  const access = useAccess();

  if (!app?.settings || !canOpenAppSettings(membership, app, access)) {
    return <NotFoundScreen />;
  }

  return (
    <Routes>
      {/* New and Edit are their own page; a type opens beside the list.
          `new` is a fixed segment, so it wins over `:typeId`. A page somebody
          may not see is not there, as everywhere. */}
      {access.canSee("amc_type") && (
        <>
          <Route path="amc-types" element={<AmcTypesPage />} />
          <Route path="amc-types/new" element={<AmcTypeFormScreen />} />
          <Route path="amc-types/:typeId/edit" element={<AmcTypeFormScreen />} />
          <Route path="amc-types/:typeId" element={<AmcTypesPage />} />
        </>
      )}
      <Route path="*" element={<ProductSettingsRoutes />} />
    </Routes>
  );
}
