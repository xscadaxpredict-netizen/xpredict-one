/**
 * MIS -> Home (2026-12-21). Empty on purpose (the owner: "content empty as of
 * now"); it reads the app's own `dashboard/` endpoint so a broken link to the
 * backend shows here first.
 */

import { ModulePlaceholderScreen } from "../../../shell/screens/ModulePlaceholderScreen";
import { useMisDashboard } from "../hooks/useMis";

export function MisHomeScreen() {
  useMisDashboard();
  return (
    <ModulePlaceholderScreen
      title="MIS Dashboard"
      description="Reports and dashboards across your apps will appear here."
    />
  );
}
