import { AppSettingsRoutes } from "../../../shared/app-settings/AppSettingsRoutes";
import { AdjustmentReasonsScreen } from "./AdjustmentReasonsScreen";

/**
 * INVENTORY SETTINGS, behind the gear (2026-12-22): Stock -> Adjustment reasons.
 * No Users & Roles until Inventory has permissions of its own (the owner,
 * 2026-12-24): the pages that stood here were DMS's.
 */
export default function InventorySettingsRoutes() {
  return <AppSettingsRoutes built={{ "adjustment-reasons": <AdjustmentReasonsScreen /> }} />;
}
