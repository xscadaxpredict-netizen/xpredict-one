/**
 * Research & Development -> Home (2026-12-21). Empty on purpose (the owner: "content empty as of
 * now"); it reads the app's own `dashboard/` endpoint so a broken link to the
 * backend shows here first.
 */

import { ModulePlaceholderScreen } from "../../../shell/screens/ModulePlaceholderScreen";
import { useRndDashboard } from "../hooks/useRnd";

export function RndHomeScreen() {
  useRndDashboard();
  return (
    <ModulePlaceholderScreen
      title="Research & Development Dashboard"
      description="Research projects, experiments and product development will appear here."
    />
  );
}
