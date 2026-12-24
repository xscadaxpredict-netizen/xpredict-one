import { Navigate, Route, Routes } from "react-router-dom";

import { useAccess } from "../../../shell/access";
import { useShellContext } from "../../../shell/context";
import { canOpenAppSettings } from "../../../shell/navigation";
import { NotFoundScreen } from "../../../shell/screens/NotFoundScreen";
import { DmsRoleFormScreen } from "./DmsRoleFormScreen";
import { DmsRolesScreen } from "./DmsRolesScreen";
import { DmsUsersScreen } from "./DmsUsersScreen";

/**
 * Shared app-settings router for non-DMS products (`crm`, `ecommerce`,
 * `accounts`, `inventory`, `procurement`, `sms`), exposing Users & Roles.
 */
export default function ProductSettingsRoutes() {
  const { membership, app } = useShellContext();
  const access = useAccess();

  if (!app?.settings || !canOpenAppSettings(membership, app, access)) {
    return <NotFoundScreen />;
  }

  return (
    <Routes>
      <Route index element={<Navigate to="users" replace />} />
      <Route path="users" element={<DmsUsersScreen />} />
      <Route path="users/:userId" element={<DmsUsersScreen />} />
      <Route path="roles" element={<DmsRolesScreen />} />
      <Route path="roles/new" element={<DmsRoleFormScreen mode="new" />} />
      <Route path="roles/:roleCode/edit" element={<DmsRoleFormScreen mode="edit" />} />
      <Route path="roles/:roleCode" element={<DmsRolesScreen />} />
    </Routes>
  );
}
