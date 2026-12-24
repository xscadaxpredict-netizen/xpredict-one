/**
 * HR -> Home (2026-12-21). Empty on purpose (the owner: "content empty as of
 * now"); it reads the app's own `dashboard/` endpoint so a broken link to the
 * backend shows here first.
 */

import { ModulePlaceholderScreen } from "../../../shell/screens/ModulePlaceholderScreen";
import { useHrDashboard } from "../hooks/useHr";

export function HrHomeScreen() {
  useHrDashboard();
  return (
    <ModulePlaceholderScreen
      title="HR Dashboard"
      description="Employees, attendance, leave and payroll will appear here."
    />
  );
}
