import { Route, Routes } from "react-router-dom";

import { useAccess } from "../../../shell/access";
import { useShellContext } from "../../../shell/context";
import { canOpenAppSettings } from "../../../shell/navigation";
import { NotFoundScreen } from "../../../shell/screens/NotFoundScreen";
import ProductSettingsRoutes from "../../dms/app-settings/ProductSettingsRoutes";
import { AdjustmentReasonsScreen } from "./AdjustmentReasonsScreen";

/**
 * INVENTORY SETTINGS, behind the gear (2026-12-22). Inventory's own page is
 * Stock -> Adjustment reasons; Users & Roles are the shared settings every app
 * has, handed to the shared router.
 */
export default function InventorySettingsRoutes() {
  const { membership, app } = useShellContext();
  const access = useAccess();

  if (!app?.settings || !canOpenAppSettings(membership, app, access)) {
    return <NotFoundScreen />;
  }

  return (
    <Routes>
      <Route path="adjustment-reasons" element={<AdjustmentReasonsScreen />} />
      <Route path="*" element={<ProductSettingsRoutes />} />
    </Routes>
  );
}
