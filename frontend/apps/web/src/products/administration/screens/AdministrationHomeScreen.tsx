/**
 * Administration -> Home (2026-12-21). Empty on purpose (the owner: "content empty as of
 * now"); it reads the app's own `dashboard/` endpoint so a broken link to the
 * backend shows here first.
 */

import { ModulePlaceholderScreen } from "../../../shell/screens/ModulePlaceholderScreen";
import { useAdministrationDashboard } from "../hooks/useAdministration";

export function AdministrationHomeScreen() {
  useAdministrationDashboard();
  return (
    <ModulePlaceholderScreen
      title="Administration Dashboard"
      description="Help desk, reception, visitors and the office's day-to-day work will appear here."
    />
  );
}
