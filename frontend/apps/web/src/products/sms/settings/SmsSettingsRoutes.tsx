import { Route } from "react-router-dom";

import { AppSettingsRoutes } from "../../../shared/app-settings/AppSettingsRoutes";
import { AmcTypeFormScreen } from "./amc-types/AmcTypeFormScreen";
import { AmcTypesPage } from "./amc-types/AmcTypesPage";

/**
 * SMS SETTINGS, behind the gear: SMS's own Users & Roles (the owner, 2026-12-24;
 * it showed DMS's before) and Masters -> AMC Types (moved from DMS settings on
 * 2026-12-16: the AMC plans that use them are SMS's).
 */
export default function SmsSettingsRoutes() {
  return (
    <AppSettingsRoutes
      built={{ "amc-types": <AmcTypesPage /> }}
      deeper={(has) =>
        has("amc-types") && (
          // New and Edit are their own page; a type opens beside the list.
          // `new` is a fixed segment, so it wins over `:typeId`.
          <>
            <Route path="amc-types/new" element={<AmcTypeFormScreen />} />
            <Route path="amc-types/:typeId/edit" element={<AmcTypeFormScreen />} />
            <Route path="amc-types/:typeId" element={<AmcTypesPage />} />
          </>
        )
      }
    />
  );
}
